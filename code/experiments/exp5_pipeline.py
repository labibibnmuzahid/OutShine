"""Experiment 5 - end-to-end OutShine pipeline on multi-file software projects.

Every submission goes through the complete system:

  files -> SHA-256 + RFC 6962 Merkle root -> winnowing fingerprints
        -> inverted-index lookup against all registered files
        -> project-level verdict (exact / coverage rule, decision.py)
        -> t-of-m committee EIP-712 attestation
        -> commit -> reveal on the OutShineRegistry contract (py-evm)
        -> index update; file-level inclusion proofs verified on chain.

Projects are directories of Python source: the genesis registry is the set of
CPython standard-library packages; independent submissions are third-party
packages; attacks are derived from registered packages:
  copy_T1b / copy_T2a / copy_T3d : whole project, every file transformed
  partial40                      : 40 % of a registered project's files inside
                                   an unrelated (unregistered) host project
  fork_declared / fork_undeclared: whole project, 30 % of files heavily edited,
                                   two new files added; parent declared or not
  independent                    : third-party package (expected ORIGINAL)
"""

from __future__ import annotations

import ast
import glob
import hashlib
import json
import os
import random
import secrets
import statistics as st
import sys
import time
import warnings
from collections import defaultdict

warnings.filterwarnings("ignore")

from common import CODE, RESULTS, SEED, env_info, save_json  # noqa: E402

sys.path.insert(0, os.path.join(CODE, "contracts"))
import numpy as np  # noqa: E402

import code_transforms as ct  # noqa: E402
import harness as H  # noqa: E402
from exp1_code import SITE, STDLIB  # noqa: E402
from outshine.fingerprint import CodeFingerprinter, MerkleTree  # noqa: E402
from outshine.fingerprint.index import InvertedIndex  # noqa: E402
from outshine.oracle import Committee, Verdict, cid_v1_raw, decide  # noqa: E402

TAU_FILE = json.load(open(os.path.join(RESULTS, "exp1_code.json")))["results"]["outshine"]["thresholds"]["0.01"]["t"]
TAU_DER, TAU_DUP = 0.10, 0.90
LAM, MAX_DF = 32.0, 0.05
M, T = 7, 5


def _ok(path):
    try:
        src = open(path, encoding="utf-8").read()
        if not 20 <= src.count("\n") <= 5000:
            return None
        ast.parse(src)
        return ct.strip_encoding_cookie(src)
    except (UnicodeDecodeError, SyntaxError, OSError, ValueError):
        return None


def projects_in(base, include=None, min_files=3, max_files=80):
    out = []
    for d in sorted(glob.glob(f"{base}/**/", recursive=True)):
        rel = os.path.relpath(d, base)
        if rel == "." or any(x in rel.lower() for x in ("test", "idlelib", "site-packages", "dist-packages", "vendor", "__pycache__",
                                                         "dist-info", "egg-info", "_distutils", "examples")):
            continue
        if include is not None and rel.split(os.sep)[0] not in include:
            continue
        files = {}
        for f in sorted(glob.glob(f"{d}/*.py")):
            src = _ok(f)
            if src is not None:
                files[os.path.relpath(f, d)] = src
        if min_files <= len(files) <= max_files:
            out.append((rel, files))
    return out


class Oracle:
    """Off-chain verification oracle: file index + project bookkeeping."""

    def __init__(self):
        self.fp = CodeFingerprinter(k=12, w=8)
        self.files = []        # (project_id, fingerprints)
        self.roots = {}
        self.index = None

    def add(self, pid, fps, root):
        self.files.extend((pid, f) for f in fps)
        self.roots[root] = pid
        self.index = InvertedIndex([f for _, f in self.files], max_df=MAX_DF)

    def evaluate(self, files: dict, declared_parent=None):
        t0 = time.perf_counter()
        fps = [self.fp.fingerprint(src) for src in files.values()]
        tree = MerkleTree.from_files((p, s.encode()) for p, s in files.items())
        t1 = time.perf_counter()
        cover = defaultdict(float)
        total = sum(max(1, f.n_tokens) for f in fps)
        if self.index is not None:
            owners = np.array([pid for pid, _ in self.files])
            for f in fps:
                s = self.index.scores(f.fingerprints, LAM)["overlap"]
                j = int(np.argmax(s))
                if s[j] >= TAU_FILE:
                    cover[int(owners[j])] += max(1, f.n_tokens) / total
        t2 = time.perf_counter()
        exact = self.roots.get(tree.root)
        best = max(cover, key=cover.get) if cover else None
        d = decide(exact, cover.get(best, 0.0), best, TAU_DER, TAU_DUP, declared_parent)
        t3 = time.perf_counter()
        return d, tree, [f.fingerprints for f in fps], {"fingerprint_ms": 1e3 * (t1 - t0),
                                                       "lookup_ms": 1e3 * (t2 - t1), "decide_ms": 1e3 * (t3 - t2),
                                                       "files": len(files), "coverage": dict(cover)}


def mutate_project(files, name, rng):
    out = {}
    for p, s in files.items():
        try:
            out[p] = ct.apply(name, s, rng)
        except Exception:
            out[p] = s
    return out


def main():
    t_start = time.time()
    rng = random.Random(SEED + 5)
    genesis = projects_in(STDLIB)
    third = projects_in(SITE, include={"numpy", "matplotlib", "PIL", "web3", "pydantic", "imageio", "aiohttp",
                                       "websockets", "cryptography", "joblib", "urllib3", "packaging", "eth_account",
                                       "tqdm", "requests", "scipy", "sklearn", "skimage", "networkx", "nltk",
                                       "eth", "eth_tester", "eth_utils", "eth_abi", "hexbytes", "rlp",
                                       "fontTools", "pygments", "docutils", "jinja2", "pytest", "_pytest",
                                       "pluggy", "certifi", "idna", "charset_normalizer", "yaml", "attr",
                                       "attrs", "multidict", "yarl", "aiosignal", "frozenlist", "pydantic_core",
                                       "dateutil", "pytz", "kiwisolver", "cycler", "pyparsing", "contourpy",
                                       "threadpoolctl", "lazy_loader", "tifffile", "solcx", "trie", "ckzg",
                                       "eth_keys", "eth_keyfile", "eth_hash", "eth_typing", "cytoolz", "toolz",
                                       "parsimonious", "regex", "bitarray", "sortedcontainers", "py_ecc",
                                       "Crypto", "Cryptodome", "annotated_types", "typing_inspection"})
    rng.shuffle(third)
    print(f"genesis packages {len(genesis)}, third-party packages {len(third)}", flush=True)
    indep_pool, host_pool = third[: len(third) // 2], third[len(third) // 2:]

    env = H.new_env()
    gov = env.accounts[0]
    chain_id = env.w3.eth.chain_id
    probe = Committee.generate(M, chain_id, "0x" + "00" * 20, seed=21)
    reg, _ = H.deploy(env, probe.addresses, T, sender=gov)
    cm = Committee(probe.accounts, chain_id, reg.address)
    oracle = Oracle()
    token_of = {}
    log = []
    pid_counter = [0]

    def process(kind, name, files, expected, declared_parent_pid=None, creator=None):
        creator = creator or env.accounts[1 + rng.randrange(8)]
        d, tree, fps, timing = oracle.evaluate(files, declared_parent_pid)
        rec = {"kind": kind, "name": name, "expected": expected, "verdict": d.verdict.name, "score": d.score,
               "match": d.match, "reason": d.reason, **timing}
        if d.verdict in (Verdict.ORIGINAL, Verdict.DERIVATIVE):
            parent_tok = token_of.get(d.match, 0) if d.verdict == Verdict.DERIVATIVE else 0
            meta = json.dumps({"name": name, "files": sorted(files), "root": tree.root.hex()}).encode()
            t0 = time.perf_counter()
            sketch = hashlib.sha256(np.unique(np.concatenate(fps)).tobytes()).digest()
            salt = secrets.token_bytes(32)
            meta_hash = hashlib.sha256(meta).digest()
            r1 = H.send(env, reg.functions.commit(H.commitment(tree.root, meta_hash, creator, salt)), creator)
            t1 = time.perf_counter()
            dl = env.now() + 3600
            sigs = cm.attest(cm.accounts[:T], root=tree.root, sketch_digest=sketch, meta_hash=meta_hash,
                             creator=creator, verdict=int(d.verdict), parent=parent_tok, tree_size=tree.size,
                             deadline=dl)
            t2 = time.perf_counter()
            args = H.reveal_args(tree.root, sketch, meta_hash, salt, tree.size, int(d.verdict), parent_tok, dl,
                                 "ipfs://" + cid_v1_raw(meta))
            r2 = H.send(env, reg.functions.reveal(args, sigs), creator)
            tok = reg.events.Registered().process_receipt(r2)[0]["args"]["tokenId"]
            pid = pid_counter[0]
            pid_counter[0] += 1
            token_of[pid] = tok
            oracle.add(pid, fps, tree.root)
            # on-chain verification of one random file of the project
            i = rng.randrange(tree.size)
            path = sorted(files)[i]
            dig = hashlib.sha256(files[path].encode()).digest()
            ok = reg.functions.verifyFile(tok, path, dig, i, tree.proof(i)).call()
            bad = reg.functions.verifyFile(tok, path, hashlib.sha256(b"tampered").digest(), i, tree.proof(i)).call()
            rec.update({"registered": True, "token": tok, "pid": pid, "gas_commit": r1["gasUsed"],
                        "gas_reveal": r2["gasUsed"], "sign_ms_total": 1e3 * (t2 - t1),
                        "file_proof_ok": bool(ok), "tampered_rejected": not bad, "tree_size": tree.size})
        else:
            rec.update({"registered": False})
        log.append(rec)
        return rec

    # 1) genesis: standard-library packages, registered in order through the same pipeline
    gen_pid = {}
    for name, files in genesis:
        r = process("genesis", name, files, "ORIGINAL")
        if r["registered"]:
            gen_pid[name] = r["pid"]
    print("genesis registered", len(gen_pid), "of", len(genesis),
          "flagged:", [(x["name"], x["verdict"], round(x["score"], 2)) for x in log if not x["registered"]],
          flush=True)

    # 2) submissions (shuffled stream)
    reg_names = [n for n, _ in genesis if n in gen_pid]
    files_of = dict(genesis)
    subs = []
    srcs = rng.sample(reg_names, min(24, len(reg_names)))
    for i, n in enumerate(srcs):
        f = files_of[n]
        kind = ["copy_T1b", "copy_T2a", "copy_T3d", "partial40", "fork_declared", "fork_undeclared"][i % 6]
        subs.append((kind, n))
    for i, n in enumerate(rng.sample(reg_names, min(24, len(reg_names)))):
        kind = ["copy_T2a", "copy_T3d", "partial40", "fork_declared", "fork_undeclared", "copy_T1b"][i % 6]
        subs.append((kind, n))
    for name, files in indep_pool[:40]:
        subs.append(("independent", name))
    rng.shuffle(subs)
    indep_files = dict(indep_pool)
    hosts = list(host_pool)

    for kind, n in subs:
        if kind == "independent":
            process(kind, n, indep_files[n], "ORIGINAL")
            continue
        src = files_of[n]
        if kind.startswith("copy_"):
            t = {"copy_T1b": "T1b_relayout", "copy_T2a": "T2a_rename", "copy_T3d": "T3d_heavy"}[kind]
            process(kind, n, mutate_project(src, t, rng), "DUPLICATE")
        elif kind == "partial40":
            hname, hfiles = hosts[rng.randrange(len(hosts))]
            keep = rng.sample(sorted(src), max(1, round(0.4 * len(src))))
            files = dict(hfiles)
            for p in keep:
                files["borrowed_" + p] = src[p]
            process(kind, f"{hname}+40%{n}", files, "DUPLICATE")
        else:
            # a genuine derivative: the parent's files (30 % of them extended with new statements)
            # plus new modules taken from an unrelated host project (>= 40 % of the parent's size)
            files = {}
            edited = set(rng.sample(sorted(src), max(1, round(0.3 * len(src)))))
            for p, s_ in src.items():
                files[p] = mutate_project({p: s_}, "T3a_insert", rng)[p] if p in edited else s_
            size = sum(len(s_) for s_ in src.values())
            added = 0
            for hname, hfiles in rng.sample(hosts, len(hosts)):
                for p in sorted(hfiles):
                    files[f"ext_{hname.replace(os.sep, '_')}_{p}"] = hfiles[p]
                    added += len(hfiles[p])
                    if added >= 0.4 * size:
                        break
                if added >= 0.4 * size:
                    break
            if kind == "fork_declared":
                process(kind, n, files, "DERIVATIVE", declared_parent_pid=gen_pid[n])
            else:
                process(kind, n, files, "DUPLICATE")

    # summary
    kinds = sorted({x["kind"] for x in log})
    summary = {}
    for k in kinds:
        xs = [x for x in log if x["kind"] == k]
        verdicts = defaultdict(int)
        for x in xs:
            verdicts[x["verdict"]] += 1
        correct = sum(x["verdict"] == x["expected"] for x in xs)
        summary[k] = {"n": len(xs), "verdicts": dict(verdicts), "correct": correct,
                      "accuracy": correct / len(xs)}
    regd = [x for x in log if x["registered"]]
    perf = {
        "fingerprint_ms_per_project_median": st.median(x["fingerprint_ms"] for x in log),
        "lookup_ms_per_project_median": st.median(x["lookup_ms"] for x in log),
        "files_per_project_median": st.median(x["files"] for x in log),
        "sign_ms_per_attestation_median": st.median(x["sign_ms_total"] for x in regd),
        "gas_commit_mean": st.mean(x["gas_commit"] for x in regd),
        "gas_reveal_mean": st.mean(x["gas_reveal"] for x in regd),
        "file_proofs_ok": all(x["file_proof_ok"] for x in regd),
        "tampered_rejected": all(x["tampered_rejected"] for x in regd),
        "registered_total": len(regd),
        "registry_files": len(oracle.files),
    }
    print(json.dumps(summary, indent=1))
    print(json.dumps(perf, indent=1))
    errors = [(x["kind"], x["name"], x["verdict"], round(x["score"], 3)) for x in log
              if x["kind"] != "genesis" and x["verdict"] != x["expected"]]
    print("errors", errors)
    save_json("exp5_pipeline.json", {"env": env_info(), "config": {
        "tau_file": TAU_FILE, "tau_der": TAU_DER, "tau_dup": TAU_DUP, "lambda": LAM, "max_df": MAX_DF,
        "committee": [M, T], "genesis_packages": len(genesis), "third_party_packages": len(third)},
        "summary": summary, "perf": perf, "errors": errors, "log": log, "runtime_s": time.time() - t_start})


if __name__ == "__main__":
    main()
