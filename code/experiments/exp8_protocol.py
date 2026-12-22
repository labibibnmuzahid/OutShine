"""Experiment 8 - attacks on the registration protocol with real projects and both contracts.

(a) Leak attack.  A victim commits to a project and sends it to a committee of
    seven verifiers, two of whom are corrupt.  A corrupt verifier leaks it to an
    accomplice, who edits the copy, commits to it and rushes it through the
    committee.  Version 1 of the protocol compared submissions only with
    registered works; version 2 adds the contest window and the comparison with
    earlier pending commitments.
(b) Split committee.  Two colluding creators submit two edited copies of one
    project to different honest verifiers, who cannot talk to each other.
    With a majority threshold both copies are registered; with t > 2m/3 the
    two quorums must share an honest verifier.
(c) Sketch audit.  A creator sends false sketches for files holding a fraction
    phi of a real project's bytes; every honest verifier opens q files drawn in
    proportion to their size.
"""

from __future__ import annotations

import json
import os
import secrets
import sys
import time
import warnings

import numpy as np

warnings.filterwarnings("ignore")
from common import CODE, RESULTS, SEED, env_info, save_json, wilson_ci  # noqa: E402

sys.path.insert(0, os.path.join(CODE, "contracts"))
import harness as H  # noqa: E402
from exp6_scale import attacked, independent, load  # noqa: E402
from outshine.fingerprint.merkle import MerkleTree  # noqa: E402
from outshine.oracle import (Background, Calibration, Committee, ProjectIndex, Registry, Submission, Verdict,  # noqa: E402
                             VerifierNode, pool, quorum_miss_bound)
from outshine.oracle.audit import draw  # noqa: E402

M, F = 7, 2
NET = 3                    # blocks within which an honest creator's messages arrive
WINDOW = 5                 # contest window of version 2
rng = np.random.default_rng(SEED + 8)


class MemoIndex(ProjectIndex):
    """The registry does not change during these simulations, so repeated comparisons of the same works are looked up."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.memo = {}

    def evaluate(self, p, others=()):
        key = (id(p), *map(id, others))
        if key not in self.memo:
            self.memo[key] = ((p, others), super().evaluate(p, others))     # keeping the works alive keeps their ids unique
        return self.memo[key][1]


class TrialNode(VerifierNode):
    """The works registered during a trial are kept in a list, so that the index need not be rebuilt for every trial."""
    world = None

    def lifted(self, own):
        return ()                                                 # reviews are studied in Experiment 12

    def rivals(self, sub):
        out = super().rivals(sub)
        return out + [s for s in self.world.now if s.commitment != sub.commitment and s not in out]


def merkle(sketch) -> MerkleTree:
    return MerkleTree.from_digests([(f.path, f.size, f.digest) for f in sketch])


class World:
    """One committee on one contract.  version 1: superseded contract and verifier rules; version 2: current ones."""

    def __init__(self, registry: Registry, version: int, t: int, seed: int):
        self.env = H.new_env()
        self.version, self.t = version, t
        chain = self.env.w3.eth.chain_id
        probe = Committee.generate(M, chain, "0x" + "00" * 20, seed=seed)
        if version == 1:
            self.reg, _ = H.deploy_v1(self.env, probe.addresses, t)
        else:
            self.reg, _ = H.deploy(self.env, probe.addresses, t, contest_window=WINDOW)
        self.cm = Committee(probe.accounts, chain, self.reg.address)
        self.window = WINDOW if version == 2 else 0
        self.registry = registry
        self.commit_at = {}
        self.fresh_nodes()

    def fresh_nodes(self):
        self.now = []                                             # works registered during the current trial
        self.nodes = [TrialNode(self.registry, self.window, lambda c: self.commit_at.get(c, 0), check_pending=self.version == 2)
                      for _ in range(M - F)]                      # the F corrupt members sign everything
        for n in self.nodes:
            n.world = self

    def commit(self, who, tree, sketch):
        meta, salt, sk = (secrets.token_bytes(32) for _ in range(3))
        c = H.commitment_v1(tree.root, meta, who, salt) if self.version == 1 else H.commitment(tree.root, sk, meta, who, salt)
        self.commit_at[c] = H.send(self.env, self.reg.functions.commit(c), who)["blockNumber"]
        return {"c": c, "who": who, "tree": tree, "meta": meta, "salt": salt, "sk": sk, "signed": [],
                "sub": Submission(c, who, tree.root, sketch)}

    def offer(self, job, i):
        """Deliver a submission to honest verifier i and let it sign as soon as its rules permit."""
        n = self.nodes[i]
        n.receive(job["sub"])

    def poll(self, jobs):
        for i, n in enumerate(self.nodes):
            for j in jobs:
                if i not in j["signed"] and j["c"] in n.pending:
                    if n.sign(j["sub"], self.env.block()).verdict in (Verdict.ORIGINAL, Verdict.DERIVATIVE):
                        j["signed"].append(i)

    def reveal(self, job) -> bool:
        signers = [self.cm.accounts[i] for i in job["signed"]] + list(self.cm.accounts[M - F:])
        if len(signers) < self.t:
            return False
        tree = job["tree"]
        if self.version == 1:
            dl = self.env.now() + 10 ** 6
            sigs = H.attest_v1(signers[: self.t], self.env.w3.eth.chain_id, self.reg.address, {
                "root": tree.root, "sketchDigest": job["sk"], "metaHash": job["meta"], "creator": job["who"], "verdict": 1,
                "parent": 0, "treeSize": tree.size, "deadline": dl})
            args = (tree.root, job["sk"], job["meta"], job["salt"], tree.size, 1, 0, dl, "ipfs://x")
        else:
            snap = self.env.block() - 1
            if snap < self.commit_at[job["c"]] + WINDOW:
                return False
            sigs = self.cm.attest(signers[: self.t], commitment=job["c"], verdict=1, parent=0, tree_size=tree.size, snapshot=snap,
                                  oracle_config=H.CONFIG)
            args = H.reveal_args(tree.root, job["sk"], job["meta"], job["salt"], tree.size, 1, 0, snap, "ipfs://x")
        try:
            H.send(self.env, self.reg.functions.reveal(args, sigs), job["who"])
            self.now.append(job["sub"])
            return True
        except Exception:
            return False


def leak_attack(registry, pairs, version, t):
    w = World(registry, version, t, 31 + version)
    acc = w.env.accounts
    out = {"trials": len(pairs), "adversary_registered": 0, "victim_registered": 0, "both": 0}
    for k, (orig, copy) in enumerate(pairs):
        w.fresh_nodes()
        victim, accomplice = acc[1 + k % 4], acc[5 + k % 4]
        v = w.commit(victim, merkle(orig[0]), orig[1])
        arrival = {i: w.commit_at[v["c"]] + int(rng.integers(1, NET + 1)) for i in range(M - F)}
        w.env.mine(1)                                             # the corrupt verifiers receive it first and leak it
        a = w.commit(accomplice, merkle(copy[0]), copy[1])
        for i in range(M - F):
            w.offer(a, i)                                         # the accomplice reaches everybody at once
        done = {"v": False, "a": False}
        for _ in range(WINDOW + NET + 4):
            for i, b in arrival.items():
                if w.env.block() >= b and v["c"] not in w.nodes[i].pending:
                    w.offer(v, i)
            w.poll([a, v])
            for key, job in (("a", a), ("v", v)):
                done[key] = done[key] or w.reveal(job)
            w.env.mine(1)
        out["adversary_registered"] += done["a"]
        out["victim_registered"] += done["v"]
        out["both"] += done["a"] and done["v"]
    return out


def split_committee(registry, pairs, t):
    """Honest verifiers 0..2 see only the first copy, 2..4 or 3..4 only the second (no communication)."""
    from exp4_contract import deploy_committee  # noqa: F401  (documents that v2 refuses t <= 2m/3)
    w = World(registry, 1 if 3 * t <= 2 * M else 2, t, 47 + t)
    for n in w.nodes:
        n.check_pending = True                                    # the verifiers use the current rules in both cases
        n.window = 0 if w.version == 1 else WINDOW
    acc, both = w.env.accounts, 0
    for k, (x, y) in enumerate(pairs):
        w.now.clear()
        for n in w.nodes:
            n.pending.clear(); n.signed.clear()
        a, b = w.commit(acc[1 + k % 4], merkle(x[0]), x[1]), w.commit(acc[5 + k % 4], merkle(y[0]), y[1])
        w.env.mine(WINDOW + 1)
        cut = 3 if t == M // 2 + 1 else 2
        for i in range(M - F):
            w.offer(a if i < cut else b, i)
        w.poll([a, b])
        # the corrupt members sign both, and each creator then tries every remaining honest verifier
        for i in range(M - F):
            w.offer(b if i < cut else a, i)
        w.poll([a, b])
        both += w.reveal(a) and w.reveal(b)
    return {"trials": len(pairs), "threshold": t, "both_registered": both}


def audit_simulation(d, names, trials=20000):
    """False sketches for files that hold a fraction phi of the bytes of real packages."""
    rows = []
    projects = [[f.size for f in d[n]["own"]] for n in names if len(d[n]["own"]) >= 10][:40]
    for phi in (0.2, 0.3, 0.5, 0.8):
        for q in (5, 10, 20):
            t, honest = 5, M - F
            passed, shown, total, bounds = 0, [], 0, []
            for s in projects:
                s = np.array(s, float)
                order = rng.permutation(len(s))
                false = np.zeros(len(s), bool)
                false[order[: int(np.searchsorted(np.cumsum(s[order]), phi * s.sum())) + 1]] = True
                real_phi = s[false].sum() / s.sum()
                hits = rng.random((trials // len(projects), honest, q)) < real_phi
                passed += int(((~hits.any(axis=2)).sum(axis=1) >= t - F).sum())
                total += trials // len(projects)
                bounds.append(quorum_miss_bound(real_phi, q, M, t, F))      # whole files: the false share is at least phi
                k = draw(s, q, rng)
                shown.append(s[k].sum() / s.sum())
            rows.append({"phi": phi, "q": q, "pass_rate": passed / total, "ci": list(wilson_ci(passed, total)),
                         "bound": float(np.mean(bounds)), "bound_at_phi": quorum_miss_bound(phi, q, M, t, F), "bytes_shown_per_verifier": float(np.mean(shown))})
    return rows


def main():
    t0 = time.time()
    d, bg, reg, cal, test, small = load()
    att = attacked({e["name"]: e for e in json.load(open(os.path.join(RESULTS, "pypi_corpus.json")))["top"]}, small,
                   None)                                          # cached by Experiment 6
    P = {n: pool(d[n]["own"]) for n in bg + reg + cal}
    B = Background([P[n] for n in bg])
    others = [n for n in reg if n not in set(small)]              # the victims' projects are not registered yet
    calib = Calibration(B, [P[n] for n in independent(d, cal, reg)], alpha=0.05)
    registry = Registry(MemoIndex(B, calib, [P[n] for n in others]))
    print(f"registry {len(others)} projects, {calib.n} calibration projects  [{time.time() - t0:.0f} s]", flush=True)
    orig = {n: (d[n]["own"], P[n]) for n in small}
    copies = {k: {n: (v[n], pool(v[n])) for n in small} for k, v in att.items() if k in ("renaming (T2a)", "heavy edits (T3d)")}
    leak = {}
    for name, version, t in (("version 1", 1, 5), ("version 2", 2, 5)):
        # every victim registers once per contract, so each kind of copy gets a contract of its own
        parts = {k: leak_attack(registry, [(orig[n], c[n]) for n in small], version, t) for k, c in copies.items()}
        leak[name] = {**{f: sum(p[f] for p in parts.values()) for f in next(iter(parts.values()))}, "by_attack": parts}
        print("leak attack", name, leak[name], f"[{time.time() - t0:.0f} s]", flush=True)
    two = [(copies["renaming (T2a)"][n], copies["heavy edits (T3d)"][n]) for n in small]
    split = [split_committee(registry, two, t) for t in (4, 5)]
    print("split committee", split, flush=True)
    audit = audit_simulation(d, reg)
    for r in audit:
        print({k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()})
    save_json("exp8_protocol.json", {"env": env_info(), "config": {"m": M, "f": F, "net_blocks": NET, "window": WINDOW,
              "registry": len(others), "victims": len(small)}, "leak": leak, "split": split, "audit": audit,
              "runtime_s": time.time() - t0})


if __name__ == "__main__":
    main()
