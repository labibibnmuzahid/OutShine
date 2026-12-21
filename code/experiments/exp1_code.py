"""Experiment 1a - plagiarism detection on source code.

Protocol (per query, as the verification oracle operates):
  Registry R       : eligible CPython 3.13 standard-library modules
                     (80-2500 lines, tests/IDLE excluded, canonical duplicates removed).
  Plagiarised      : 12 mutation operators (code_transforms.py) applied to
  queries            200 registered originals -> 2,400 queries (host files
                     for partial copies are third-party modules that are
                     never registered).
  Independent      : 1,000 modules from third-party libraries (never registered).
  queries
  Query score      : max over R of the similarity to each registered module;
                     the argmax gives the attributed source.
  Threshold        : calibrated on half of the independent queries for a target
                     per-query FPR, evaluated on the other half.
"""

from __future__ import annotations

import ast
import glob
import importlib.metadata as md
import os
import random
import sys
import time

import numpy as np

from common import SEED, env_info, evaluate_queries, save_json
import code_transforms as ct
from outshine.fingerprint import CodeFingerprinter, MinHasher, MinHashLSH, TextFingerprinter
from outshine.fingerprint.index import InvertedIndex as Registry, similarity as sims

STDLIB = os.path.dirname(os.__file__)
SITE = [p for p in sys.path if p.endswith("site-packages")][0]
THIRD_PARTY = ["scipy", "nltk", "sklearn", "networkx", "fontTools", "pandas", "skimage", "eth",
               "numpy", "matplotlib", "PIL", "web3", "pydantic", "imageio", "aiohttp", "websockets",
               "cryptography", "joblib", "urllib3", "packaging", "eth_account", "tqdm", "requests"]
DIST = {"sklearn": "scikit-learn", "skimage": "scikit-image", "PIL": "pillow", "eth": "py-evm",
        "fontTools": "fonttools"}


def _eligible(path: str) -> str | None:
    try:
        src = open(path, encoding="utf-8").read()
    except (UnicodeDecodeError, OSError):
        return None
    if not 80 <= src.count("\n") <= 2500:
        return None
    try:
        ast.parse(src)
    except SyntaxError:
        return None
    return src


def collect_stdlib() -> list[tuple[str, str]]:
    out = []
    for f in sorted(glob.glob(f"{STDLIB}/**/*.py", recursive=True)):
        rel = os.path.relpath(f, STDLIB)
        if any(x in rel for x in ("test", "idlelib", "site-packages", "dist-packages")):
            continue
        src = _eligible(f)
        if src is not None:
            out.append((rel, src))
    return out


def collect_third_party() -> list[tuple[str, str]]:
    out = []
    for pkg in THIRD_PARTY:
        for f in sorted(glob.glob(f"{SITE}/{pkg}/**/*.py", recursive=True)):
            rel = os.path.relpath(f, SITE)
            if "test" in rel or "_vendor" in rel or "vendored" in rel:
                continue
            src = _eligible(f)
            if src is not None:
                out.append((rel, src))
    return out


def build(n_orig: int = 200, n_indep: int = 1000):
    rng = random.Random(SEED)
    fp0 = CodeFingerprinter()
    seen, reg = set(), []
    for rel, src in collect_stdlib():
        d = fp0.fingerprint(src).digest_canonical
        if d not in seen:
            seen.add(d)
            reg.append((rel, src))
    tp = collect_third_party()
    rng.shuffle(tp)
    indep, host_pool = [], []
    for rel, src in tp:
        d = fp0.fingerprint(src).digest_canonical
        if d in seen:
            continue  # identical code also shipped in the stdlib: not independent
        seen.add(d)
        (indep if len(indep) < n_indep else host_pool).append((rel, src))
    idx = list(range(len(reg)))
    rng.shuffle(idx)
    originals = idx[:n_orig]
    queries = []  # (orig_idx, transform, src, host_idx)
    t0 = time.perf_counter()
    for oi in originals:
        for t in ct.TRANSFORMS:
            r = random.Random((SEED * 1_000_003 + oi * 101 + ct.TRANSFORMS.index(t)) & 0xFFFFFFFF)
            host = r.randrange(len(host_pool)) if t in ct.NEEDS_HOST else None
            q = ct.apply(t, reg[oi][1], r, host_pool[host][1] if host is not None else None)
            queries.append((oi, t, q, host))
    gen_s = time.perf_counter() - t0
    valid = sum(1 for _, _, q, _ in queries if _parses(q))
    return reg, indep, queries, gen_s, valid


def _parses(src: str) -> bool:
    try:
        ast.parse(src)
        return True
    except SyntaxError:
        return False



def score(reg, indep, queries, k: int, w: int, lam: float = 32.0, max_df: float | None = 0.05,
          full: bool = True):
    """Score all queries; returns per-method evaluation dictionaries."""
    f = CodeFingerprinter(k=k, w=w)
    t0 = time.perf_counter()
    reg_fp = [f.fingerprint(s) for _, s in reg]
    fp_ms = 1000 * (time.perf_counter() - t0) / len(reg)
    sets = [x.fingerprints for x in reg_fp]
    R_all = Registry(sets)                       # no boilerplate filter
    R_df = Registry(sets, max_df=max_df)         # OutShine default
    raw = {x.digest_raw for x in reg_fp}
    canon = {x.digest_canonical for x in reg_fp}
    tf = TextFingerprinter(k=5)
    Rt = Registry([tf.fingerprint(s).shingles for _, s in reg], max_df=max_df) if full else None

    def q_scores(src: str):
        qf = f.fingerprint(src)
        t1 = time.perf_counter()
        i_df, a_df, b_df = R_df.raw(qf.fingerprints)
        s_df = sims(i_df, a_df, b_df, lam)
        lk = time.perf_counter() - t1
        o = {"raw_sha256": float(qf.digest_raw in raw),
             "canon_sha256": float(qf.digest_canonical in canon),
             "outshine": float(s_df["overlap"].max())}
        arg = {"outshine": int(s_df["overlap"].argmax())}
        if full:
            i0, a0, b0 = R_all.raw(qf.fingerprints)
            s0 = sims(i0, a0, b0, 0.0)
            o["jaccard"] = float(s0["jaccard"].max()); arg["jaccard"] = int(s0["jaccard"].argmax())
            o["overlap_unreg"] = float(s0["overlap"].max()); arg["overlap_unreg"] = int(s0["overlap"].argmax())
            for L in (0.0, 8.0, 16.0, 64.0):
                o[f"overlap_df_l{int(L)}"] = float(sims(i_df, a_df, b_df, L)["overlap"].max())
            it, at, bt = Rt.raw(tf.fingerprint(src).shingles)
            st = sims(it, at, bt, lam)["overlap"]
            o["raw_token_overlap"] = float(st.max()); arg["raw_token_overlap"] = int(st.argmax())
        return o, arg, lk

    pos, att, neg = {}, {}, {}
    looks = []
    for oi, t, src, host in queries:
        o, arg, lk = q_scores(src)
        looks.append(lk)
        for m, v in o.items():
            pos.setdefault(m, {tt: [] for tt in ct.TRANSFORMS})[t].append(v)
            att.setdefault(m, {tt: [] for tt in ct.TRANSFORMS})[t].append(arg.get(m, oi) == oi)
    neg_arg = []
    for _, src in indep:
        o, arg, lk = q_scores(src)
        looks.append(lk)
        neg_arg.append(arg.get("outshine", -1))
        for m, v in o.items():
            neg.setdefault(m, []).append(v)
    if full:  # fused detector: max of the two ECDF-calibrated similarity scores
        def ecdf(ref):
            ref = np.sort(np.asarray(ref))
            return lambda x: np.searchsorted(ref, x, side="left") / len(ref)
        # ECDFs are fitted on the calibration half of the negatives only (the same
        # split evaluate_queries uses), so the test half stays unseen.
        cal_idx = np.random.default_rng(SEED).permutation(len(neg["outshine"]))[: len(neg["outshine"]) // 2]
        fa = ecdf(np.asarray(neg["outshine"])[cal_idx])
        fb = ecdf(np.asarray(neg["raw_token_overlap"])[cal_idx])
        pos["fused"], att["fused"] = {}, {}
        for t in ct.TRANSFORMS:
            a, b = np.array(pos["outshine"][t]), np.array(pos["raw_token_overlap"][t])
            pos["fused"][t] = list(np.maximum(fa(a), fb(b)))
            att["fused"][t] = [x or y for x, y in zip(att["outshine"][t], att["raw_token_overlap"][t])]
        neg["fused"] = list(np.maximum(fa(np.array(neg["outshine"])), fb(np.array(neg["raw_token_overlap"]))))
        # proposed detector: exact-digest cascade first, then fused similarity
        pos["outshine_code"], att["outshine_code"] = {}, {}
        for t in ct.TRANSFORMS:
            ex = np.maximum(np.array(pos["raw_sha256"][t]), np.array(pos["canon_sha256"][t]))
            pos["outshine_code"][t] = list(np.where(ex > 0, 2.0, np.array(pos["fused"][t])))
            att["outshine_code"][t] = [bool(e) or a for e, a in zip(ex, att["fused"][t])]
        exn = np.maximum(np.array(neg["raw_sha256"]), np.array(neg["canon_sha256"]))
        neg["outshine_code"] = list(np.where(exn > 0, 2.0, np.array(neg["fused"])))
    res = {}
    for m in pos:
        res[m] = evaluate_queries({t: np.array(v) for t, v in pos[m].items()}, np.array(neg[m]),
                                  {t: np.array(v) for t, v in att[m].items()})
        if full:
            res[m]["neg_scores_quantiles"] = {str(q): float(np.quantile(neg[m], q)) for q in (0.5, 0.9, 0.99, 1.0)}
            res[m]["pos_scores"] = {t: list(map(float, v)) for t, v in pos[m].items()}
            res[m]["neg_scores"] = list(map(float, neg[m]))
    res["_timing"] = {"fingerprint_ms_per_file": fp_ms, "lookup_ms_per_query": 1000 * float(np.mean(looks)),
                      "stop_fingerprints": int(R_df.stop.size), "registry_fingerprints": int(sum(len(x) for x in sets))}
    if full:
        tops = sorted(((s_, i) for i, s_ in enumerate(neg["outshine"])), reverse=True)[:5]
        res["_top_independent_matches"] = [{"file": indep[i][0], "score": s_,
                                             "attributed_to": reg[neg_arg[i]][0]} for s_, i in tops]
        tops0 = sorted(((s_, i) for i, s_ in enumerate(neg["overlap_unreg"])), reverse=True)[:5]
        res["_top_independent_matches_unreg"] = [{"file": indep[i][0], "score": s_} for s_, i in tops0]
    return res, reg_fp


def run(k: int = 12, w: int = 8, sensitivity: bool = True) -> dict:
    reg, indep, queries, gen_s, valid = build()
    main, reg_fp = score(reg, indep, queries, k, w)

    # MinHash-LSH candidate recall (fixed-size sketches, as published to IPFS)
    f = CodeFingerprinter(k=k, w=w)
    mh = MinHasher(128, seed=SEED)
    reg_sig = [mh.signature(x.fingerprints) for x in reg_fp]
    q_sig = [(oi, t, mh.signature(f.fingerprint(src).fingerprints)) for oi, t, src, _ in queries]
    lsh = {}
    for bands in (16, 32, 64):
        L = MinHashLSH(128, bands=bands)
        for i, s_ in enumerate(reg_sig):
            L.insert(i, s_)
        hit = {t: [] for t in ct.TRANSFORMS}
        cands = []
        for oi, t, sig in q_sig:
            c = L.query(sig)
            hit[t].append(oi in c)
            cands.append(len(c))
        lsh[f"b{bands}_r{128 // bands}"] = {"threshold": L.threshold(),
                                             "recall": {t: float(np.mean(v)) for t, v in hit.items()},
                                             "mean_candidates": float(np.mean(cands)),
                                             "candidate_fraction": float(np.mean(cands)) / len(reg)}
    sens = {}
    if sensitivity:
        for kk in (5, 8, 12, 16, 24):
            for ww in (4, 8, 16):
                r, _ = score(reg, indep, queries, kk, ww, full=False)
                o = r["outshine"]
                sens[f"k{kk}_w{ww}"] = {
                    "k": kk, "w": ww, "auc_all": o["auc_all"],
                    "tpr1": {t: o["per_transform"][t]["tpr@0.01"] for t in ct.TRANSFORMS},
                    "tpr1_mean": float(np.mean([o["per_transform"][t]["tpr@0.01"] for t in ct.TRANSFORMS])),
                    "test_fpr": o["thresholds"]["0.01"]["test_fpr"],
                    "fp_ms": r["_timing"]["fingerprint_ms_per_file"],
                }
        for mdf in (None, 0.02, 0.10):
            r, _ = score(reg, indep, queries, k, w, max_df=mdf, full=False)
            o = r["outshine"]
            sens[f"maxdf_{mdf}"] = {"auc_all": o["auc_all"],
                                    "tpr1_mean": float(np.mean([o["per_transform"][t]["tpr@0.01"] for t in ct.TRANSFORMS])),
                                    "test_fpr": o["thresholds"]["0.01"]["test_fpr"]}
    versions = {}
    for p in THIRD_PARTY:
        try:
            versions[p] = md.version(DIST.get(p, p))
        except md.PackageNotFoundError:
            pass
    out = {"env": env_info(),
           "config": {"k": k, "w": w, "lambda": 32.0, "max_df": 0.05, "n_registry": len(reg), "n_originals": 200,
                      "n_plagiarised_queries": len(queries), "n_independent_queries": len(indep),
                      "valid_python_queries": valid, "query_generation_s": gen_s,
                      "registry_lines_total": int(sum(s_.count("\n") for _, s_ in reg)),
                      "registry_lines_median": float(np.median([s_.count("\n") for _, s_ in reg])),
                      "independent_lines_total": int(sum(s_.count("\n") for _, s_ in indep)),
                      "third_party_versions": versions},
           "results": main, "minhash_lsh": lsh, "sensitivity": sens}
    save_json("exp1_code.json", out)
    return out


if __name__ == "__main__":
    o = run(sensitivity="--no-sens" not in sys.argv)
    r = o["results"]
    print({k_: v for k_, v in o["config"].items() if k_ != "third_party_versions"})
    for m in [x for x in r if not x.startswith("_")]:
        x = r[m]
        pt = x["per_transform"]
        print(f"{m:18s} AUC={x['auc_all']:.4f} thr={x['thresholds']['0.01']['t']:.3f} "
              f"testFPR={x['thresholds']['0.01']['test_fpr']:.3f} ",
              " ".join(f"{t.split('_')[0]}{t.split('_')[1][:3] if t.startswith('P') else ''}={pt[t]['tpr@0.01']:.2f}/{pt[t].get('attrib_tpr@0.01', 0):.2f}" for t in pt))
    print(r["_timing"])
    print("top indep (outshine):", r["_top_independent_matches"])
    print("top indep (unreg):", r["_top_independent_matches_unreg"])
    for kk, v in o["minhash_lsh"].items():
        print(kk, round(v["mean_candidates"], 1), {t: round(x, 2) for t, x in v["recall"].items()})
    for kk, v in o["sensitivity"].items():
        print(kk, round(v["auc_all"], 4), round(v["tpr1_mean"], 3), round(v.get("test_fpr", -1), 4))
