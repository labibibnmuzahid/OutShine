"""Experiment 5 - the complete system on a stream of real multi-file projects.

A registry starts with 100 PyPI packages and then receives a shuffled stream
of attacks, forks and independent packages, four at a time.  Every submission
goes through the whole protocol:

  sketches and Merkle roots -> commit on the EVM -> contest window
  -> verdict of the verifier node (registered works, earlier pending works,
     declared parent) -> 5-of-7 EIP-712 attestation -> reveal and mint
  -> index update and online recalibration -> on-chain check of a random file.

Calibration projects and submissions called independent share no window of 20
identical lines of code with any other project that can be registered.
"""

from __future__ import annotations

import json
import os
import random
import secrets
import statistics as st
import sys
import time
import warnings
from collections import Counter, defaultdict


warnings.filterwarnings("ignore")
from common import CODE, RESULTS, SEED, env_info, save_json, wilson_ci  # noqa: E402

sys.path.insert(0, os.path.join(CODE, "contracts"))
import harness as H  # noqa: E402
from exp6_scale import N_SOURCES, SK, attacked, independent, load, read_package, transform_project  # noqa: E402
from exp8_protocol import merkle  # noqa: E402
from outshine.oracle import (Background, Calibration, Committee, OracleConfig, ProjectIndex, Registry, Submission,  # noqa: E402
                             Verdict, VerifierNode, cid_v1_raw, pool, sketch_tree)

M, T, WINDOW, GENESIS, BATCH, ALPHA = 7, 5, 5, 100, 4, 0.02
PER_ATTACK, N_FORKS, N_SIBLINGS, N_WRONG, N_INDEPENDENT = 15, 15, 8, 8, 100


def fork_of(files: dict[str, str], host, rng) -> list:
    """The parent's files, 30 % of them extended with new statements, plus at least 40 % new code."""
    edit = set(rng.sample(sorted(files), max(1, round(0.3 * len(files)))))
    changed = transform_project({p: files[p] for p in sorted(edit)}, "T3a_insert", rng)    # sorted: sets have no fixed order
    own = SK.project((p, changed.get(p, s)) for p, s in files.items())
    size, extra, added = sum(f.n_tokens for f in own), [], 0
    for f in host:
        extra.append(f)
        added += f.n_tokens
        if added >= 0.4 * size:
            break
    return own + extra


def main():
    t0 = time.time()
    rng = random.Random(SEED + 5)
    d, bg, reg, cal, test, small = load()
    entry_of = {e["name"]: e for e in json.load(open(os.path.join(RESULTS, "pypi_corpus.json")))["top"]}
    genesis = reg[:GENESIS]
    spare = reg[GENESIS:]                                     # hosts for forks; never registered under their own name
    hosts_used = set(independent(d, test, reg)[:N_SOURCES])    # packages in which Experiment 6 hides copies
    indep = [n for n in independent(d, test, genesis + [n for n in test]) if n not in hosts_used][:N_INDEPENDENT]
    cal_i = independent(d, cal, genesis + spare + test)
    B = Background([pool(d[n]["own"]) for n in bg])
    calib = Calibration(B, [pool(d[n]["own"]) for n in cal_i], alpha=ALPHA)
    index = ProjectIndex(B, calib)
    registry = Registry(index)
    cfg = OracleConfig(alpha=ALPHA)
    print(f"{len(cal_i)} calibration projects, {len(indep)} independent submissions  [{time.time() - t0:.0f} s]", flush=True)

    env = H.new_env()
    acc = env.accounts
    probe = Committee.generate(M, env.w3.eth.chain_id, "0x" + "00" * 20, seed=21)
    reg_c, _ = H.deploy(env, probe.addresses, T, contest_window=WINDOW, validity=10 ** 6, config=cfg.digest())
    cm = Committee(probe.accounts, env.w3.eth.chain_id, reg_c.address)
    commit_at: dict[bytes, int] = {}
    node = VerifierNode(registry, WINDOW, lambda c: commit_at.get(c, 0))
    token_of, log, times = {}, [], defaultdict(list)

    def commit(job):
        files, who = job["files"], acc[1 + rng.randrange(8)]
        t1 = time.perf_counter()
        tree, sk = merkle(files), sketch_tree(files).root
        sketch = pool(files)
        times["roots_and_pooling_ms"].append(1e3 * (time.perf_counter() - t1))
        meta = json.dumps({"name": job["name"], "files": len(files), "root": tree.root.hex()}).encode()
        salt, mh = secrets.token_bytes(32), H.hashlib.sha256(meta).digest()
        c = H.commitment(tree.root, sk, mh, who, salt)
        r = H.send(env, reg_c.functions.commit(c), who)
        commit_at[c] = r["blockNumber"]
        job.update(tree=tree, sk=sk, meta=meta, mh=mh, salt=salt, who=who, c=c, gas_commit=r["gasUsed"],
                   sub=Submission(c, who, tree.root, sketch, job.get("parent")))
        node.receive(job["sub"])

    def finish(job):
        h = env.block()
        t1 = time.perf_counter()
        dec = node.sign(job["sub"], h)
        times["verdict_ms"].append(1e3 * (time.perf_counter() - t1))
        reviewed = len(dec.review)
        if dec.reason == "needs a review":                  # no calibration project shares code with a submission (see above),
            node.cleared.add(job["c"])                      # so a reviewer releases the work
            dec = node.sign(job["sub"], h)
        rec = {"kind": job["kind"], "name": job["name"], "expected": job["expected"], "verdict": dec.verdict.name, "reason": dec.reason,
               "match": None if dec.match is None or dec.match.project is None else names[dec.match.project],
               "p_value": None if dec.match is None else dec.match.p_value,
               "source": job.get("source"), "files": len(job["files"]), "review": reviewed}
        if dec.verdict in (Verdict.ORIGINAL, Verdict.DERIVATIVE):
            parent = token_of[job["parent"]] if dec.verdict == Verdict.DERIVATIVE else 0
            t1 = time.perf_counter()
            sigs = cm.attest(cm.accounts[:T], commitment=job["c"], verdict=int(dec.verdict), parent=parent, tree_size=job["tree"].size,
                             snapshot=h, oracle_config=cfg.digest())
            times["five_signatures_ms"].append(1e3 * (time.perf_counter() - t1))
            args = H.reveal_args(job["tree"].root, job["sk"], job["mh"], job["salt"], job["tree"].size, int(dec.verdict), parent, h,
                                 "ipfs://" + cid_v1_raw(job["meta"]))
            env.mine(1)
            r = H.send(env, reg_c.functions.reveal(args, sigs), job["who"])
            tok = reg_c.events.Registered().process_receipt(r)[0]["args"]["tokenId"]
            t1 = time.perf_counter()
            pid = registry.add(job["tree"].root, job["sub"].sketch)
            times["index_and_recalibration_ms"].append(1e3 * (time.perf_counter() - t1))
            token_of[pid] = tok
            names.append(job["name"])
            fs = sorted(job["files"], key=lambda f: f.path)
            i = rng.randrange(len(fs))
            check = lambda dg: reg_c.functions.verifyFile(tok, fs[i].path, fs[i].size, dg, i, job["tree"].proof(i)).call()
            rec.update(registered=True, project=pid, gas_commit=job["gas_commit"], gas_reveal=r["gasUsed"], file_ok=check(fs[i].digest),
                       tampered_rejected=not check(b"\x01" * 32))
            job["pid"] = pid
        else:
            rec["registered"] = False
        node.pending.pop(job["c"], None)
        log.append(rec)

    def run(jobs):
        for k in range(0, len(jobs), BATCH):
            batch = jobs[k:k + BATCH]
            for j in batch:
                commit(j)
            env.mine(WINDOW)
            for j in batch:
                finish(j)

    names: list[str] = []
    gen = [{"kind": "genesis", "name": n, "files": d[n]["own"], "expected": "ORIGINAL"} for n in genesis]
    run(gen)
    pid_of = {j["name"]: j["pid"] for j in gen if "pid" in j}
    print("genesis:", Counter(r["verdict"] for r in log), [(r["name"], r["match"]) for r in log if not r["registered"]], f"[{time.time() - t0:.0f} s]", flush=True)

    src = [n for n in small if n in pid_of]
    att = attacked(entry_of, small, None)
    jobs = []
    for a, (kind, v) in enumerate(att.items()):
        for i in range(PER_ATTACK):
            n = src[(a * 5 + i) % len(src)]
            jobs.append({"kind": kind, "name": f"copy of {n}", "files": v[n], "expected": "DUPLICATE", "source": n})
    hosts = iter(spare)
    for i in range(N_FORKS):
        n = src[i % len(src)]
        for kind, declared in (("fork, parent declared", True), ("fork, parent not declared", False)):
            jobs.append({"kind": kind, "name": f"fork of {n}", "files": fork_of(read_package(entry_of[n])[0], d[next(hosts)]["own"], rng),
                         "expected": "DERIVATIVE" if declared else "DUPLICATE", "source": n, **({"parent": pid_of[n]} if declared else {})})
    for i in range(N_SIBLINGS):
        n = src[-1 - i]
        for s in (1, 2):
            jobs.append({"kind": "sibling forks, parent declared", "name": f"sibling {s} of {n}", "source": n, "parent": pid_of[n],
                         "files": fork_of(read_package(entry_of[n])[0], d[next(hosts)]["own"], rng), "expected": "DERIVATIVE"})
    for i in range(N_WRONG):
        n, other = src[i], src[-1 - i]
        jobs.append({"kind": "copy declaring a false parent", "name": f"copy of {n} as fork of {other}", "source": n, "parent": pid_of[other],
                     "files": att["renaming (T2a)"][n], "expected": "DUPLICATE"})
    jobs += [{"kind": "independent package", "name": n, "files": d[n]["own"], "expected": "ORIGINAL"} for n in indep]
    rng.shuffle(jobs)
    run(jobs)

    summary = {}
    for k in dict.fromkeys(r["kind"] for r in log):
        xs = [r for r in log if r["kind"] == k]
        ok = sum(r["verdict"] == r["expected"] for r in xs)
        summary[k] = {"n": len(xs), "verdicts": dict(Counter(r["verdict"] for r in xs)), "as_expected": ok, "ci": list(wilson_ci(ok, len(xs))),
                      # the closest registered work is the source or one of its registered forks
                      "attributed": sum((r["match"] or "").split(" of ")[-1].split(" as fork")[0] == r["source"]
                                        for r in xs if r["source"] and r["verdict"] == "DUPLICATE")}
        print(f"{k:34s}", summary[k], flush=True)
    done = [r for r in log if r["registered"]]
    stream = [r for r in log if r["kind"] != "genesis"]
    perf = {"registered": len(done), "reviews_genesis": sum(r["review"] > 0 for r in log if r["kind"] == "genesis"),
            "reviews_stream": sum(r["review"] > 0 for r in stream), "stream": len(stream), "gas_commit_mean": st.mean(r["gas_commit"] for r in done), "gas_reveal_mean": st.mean(r["gas_reveal"] for r in done),
            "files_ok": all(r["file_ok"] for r in done), "tampered_rejected": all(r["tampered_rejected"] for r in done),
            **{k: st.median(v) for k, v in times.items()}}
    print(perf)
    for r in log:
        if r["kind"] != "genesis" and r["verdict"] != r["expected"]:
            print("  unexpected:", {k: r[k] for k in ("kind", "name", "verdict", "reason", "match")})
    save_json("exp5_pipeline.json", {"env": env_info(), "config": {"committee": [M, T], "window": WINDOW, "genesis": GENESIS, "alpha": ALPHA,
              "calibration": len(cal_i), "oracle_config": cfg.digest().hex()}, "summary": summary, "perf": perf, "log": log,
              "runtime_s": time.time() - t0})


if __name__ == "__main__":
    main()
