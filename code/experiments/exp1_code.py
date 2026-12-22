"""Experiment 1a - plagiarism detection on source code.

Protocol (per query, as the verification oracle operates):
  Registry R       : eligible CPython 3.13 standard-library modules
                     (80-2500 lines, tests/IDLE excluded, canonical duplicates removed).
  Plagiarised      : 12 mutation operators (code_transforms.py) applied to
  queries            200 registered originals -> 2,400 queries (host files
                     for partial copies are third-party modules that are
                     never registered).
  Independent      : 1,000 modules from third-party libraries (never registered).
  queries            A secondary analysis leaves out those that share 20 consecutive
                     identical lines of code with a registered module.
  Query score      : max over R of the similarity to each registered module;
                     the argmax gives the attributed source.
  Threshold        : calibrated on half of the independent queries for a target
                     per-query FPR, evaluated on the other half.

The proposed oracle (outshine.oracle) treats every module as a project with one
file: exact digests first, then the fusion of its three views.  Its weights come
from a background of 500 further third-party modules that occur in no query.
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

from common import ALPHA, SEED, env_info, evaluate_fused, evaluate_queries, resplit, save_json, shares_passage, without_reuse
import code_transforms as ct
from outshine.fingerprint import CodeFingerprinter, MinHasher, MinHashLSH
from outshine.fingerprint.index import InvertedIndex as Registry, similarity as sims
from outshine.oracle import Background, Sketcher, pool
from pypi_corpus import verbatim_windows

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


N_ORIG, N_BACKGROUND = 200, 500


def build(n_orig: int = N_ORIG, n_indep: int = 1000):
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
    stream = lambda oi, t: random.Random((SEED * 1_000_003 + oi * 101 + ct.TRANSFORMS.index(t)) & 0xFFFFFFFF)
    hosts = {stream(oi, t).randrange(len(host_pool)) for oi in idx[:N_ORIG] for t in ct.NEEDS_HOST}
    background = [x for i, x in enumerate(host_pool) if i not in hosts][:N_BACKGROUND]      # occurs in no query
    queries = []  # (orig_idx, transform, src, host_idx)
    t0 = time.perf_counter()
    for oi in originals:
        for t in ct.TRANSFORMS:
            r = stream(oi, t)
            host = r.randrange(len(host_pool)) if t in ct.NEEDS_HOST else None
            q = ct.apply(t, reg[oi][1], r, host_pool[host][1] if host is not None else None)
            queries.append((oi, t, q, host))
    gen_s = time.perf_counter() - t0
    valid = sum(1 for _, _, q, _ in queries if _parses(q))
    windows = lambda xs: [np.unique(verbatim_windows(s)) for _, s in xs]
    remain = {"20 lines": ~shares_passage(windows(indep), windows(reg))}
    return reg, indep, queries, gen_s, valid, background, remain


def _parses(src: str) -> bool:
    try:
        ast.parse(src)
        return True
    except SyntaxError:
        return False



VIEWS = ("normalised", "raw", "anchors")


def tabulate(M_q, M_n, queries):
    """Maximum over the registry and attribution per query, grouped by attack."""
    pos, att, neg = {}, {}, {}
    for v in M_q:
        best, arg = M_q[v].max(axis=1), M_q[v].argmax(axis=1)
        pos[v], att[v] = {}, {}
        for t in ct.TRANSFORMS:
            i = [j for j, q in enumerate(queries) if q[1] == t]
            pos[v][t], att[v][t] = best[i], np.array([arg[j] == queries[j][0] for j in i])
        neg[v] = M_n[v].max(axis=1)
    return pos, att, neg


def score(reg, indep, queries, background, remain):
    """Score all queries with the oracle and with the baselines."""
    sk = Sketcher()
    t0 = time.perf_counter()
    R = [sk.file(r, s) for r, s in reg]
    fp_ms = 1000 * (time.perf_counter() - t0) / len(reg)
    Q, N = [sk.file("q", q[2]) for q in queries], [sk.file(r, s) for r, s in indep]
    one = lambda xs: [pool([x]) for x in xs]
    pR, pQ, pN = one(R), one(Q), one(N)
    B = Background(one([sk.file(r, s) for r, s in background]))
    t0 = time.perf_counter()
    M_q, M_n = B.score_matrix(pQ, pR), B.score_matrix(pN, pR)
    look_ms = 1000 * (time.perf_counter() - t0) / (len(Q) + len(N))
    # baselines: exact digests, resemblance and plain containment of the winnowed fingerprints
    I = Registry([x.normalised for x in R])
    raw, canon = {x.digest for x in R}, {x.canonical for x in R}
    for M, xs in ((M_q, Q), (M_n, N)):
        S = [sims(*I.raw(x.normalised), 0.0) for x in xs]
        M["jaccard"], M["containment"] = np.array([s["jaccard"] for s in S]), np.array([s["overlap"] for s in S])
    pos, att, neg = tabulate(M_q, M_n, queries)
    for name, known, get in (("raw_sha256", raw, lambda x: x.digest), ("canon_sha256", canon, lambda x: x.canonical)):
        hit = np.array([float(get(x) in known) for x in Q])
        pos[name] = {t: hit[[j for j, q in enumerate(queries) if q[1] == t]] for t in ct.TRANSFORMS}
        neg[name] = np.array([float(get(x) in known) for x in N])
        att[name] = {t: np.ones(len(v), bool) for t, v in pos[name].items()}
    res = {"_without_reuse": without_reuse(pos, neg, remain, VIEWS, ct.TRANSFORMS)}
    top = np.argsort(-neg["normalised"])[:5]
    res["_top_independent_matches"] = [{"file": indep[i][0], "score": float(neg["normalised"][i]),
                                        "attributed_to": reg[int(M_n["normalised"][i].argmax())][0]} for i in top]
    for name, views in (("oracle", VIEWS), ("oracle_lexical", VIEWS[:2])):
        fa = {t: np.any([att[v][t] for v in views], axis=0) for t in ct.TRANSFORMS}
        res[name] = evaluate_fused(pos, neg, views, ct.TRANSFORMS, fa)
    res["_resplit"] = resplit(pos, neg, VIEWS, ct.TRANSFORMS)
    for m in pos:
        res[m] = evaluate_queries(pos[m], neg[m], att[m])
        res[m]["neg_scores_quantiles"] = {str(q): float(np.quantile(neg[m], q)) for q in (0.5, 0.9, 0.99, 1.0)}
        res[m]["pos_scores"] = {t: list(map(float, v)) for t, v in pos[m].items()}
        res[m]["neg_scores"] = list(map(float, neg[m]))
    res["_timing"] = {"sketch_ms_per_file": fp_ms, "lookup_ms_per_query": look_ms,
                      "registry_fingerprints": {v: int(sum(len(p[v]) for p in pR)) for v in VIEWS}}
    return res, R


def sensitivity_of(reg, indep, queries, background, k, w):
    """The normalised view alone for other winnowing parameters."""
    f = CodeFingerprinter(k=k, w=w)
    fp = lambda xs: [{"normalised": f.fingerprint(s).fingerprints} for s in xs]
    B = Background(fp([s for _, s in background]))
    R = fp([s for _, s in reg])
    pos, att, neg = tabulate(B.score_matrix(fp([q[2] for q in queries]), R), B.score_matrix(fp([s for _, s in indep]), R), queries)
    o = evaluate_queries(pos["normalised"], neg["normalised"], att["normalised"])
    tpr = {t: o["per_transform"][t][f"tpr@{ALPHA}"] for t in ct.TRANSFORMS}
    return {"k": k, "w": w, "auc_all": o["auc_all"], "tpr": tpr, "tpr_mean": float(np.mean(list(tpr.values()))),
            "test_fpr": o["thresholds"][str(ALPHA)]["test_fpr"], "fingerprints_per_file": float(np.mean([len(x["normalised"]) for x in R]))}


def run(k: int = 12, w: int = 8, sensitivity: bool = True) -> dict:
    reg, indep, queries, gen_s, valid, background, remain = build()
    main, reg_fp = score(reg, indep, queries, background, remain)

    # MinHash-LSH candidate recall (fixed-size sketches, as published to IPFS)
    f = CodeFingerprinter(k=k, w=w)
    mh = MinHasher(128, seed=SEED)
    reg_sig = [mh.signature(x.normalised) for x in reg_fp]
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
                sens[f"k{kk}_w{ww}"] = sensitivity_of(reg, indep, queries, background, kk, ww)
    versions = {}
    for p in THIRD_PARTY:
        try:
            versions[p] = md.version(DIST.get(p, p))
        except md.PackageNotFoundError:
            pass
    out = {"env": env_info(),
           "config": {"k": k, "w": w, "mu": 50.0, "n_registry": len(reg), "n_originals": N_ORIG, "n_background": len(background),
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
        print(f"{m:18s} AUC={x['auc_all']:.4f} thr={x['thresholds'][str(ALPHA)]['t']:.3f} "
              f"testFPR={x['thresholds'][str(ALPHA)]['test_fpr']:.3f} ",
              " ".join(f"{t.split('_')[0]}{t.split('_')[1][:3] if t.startswith('P') else ''}={pt[t][f'tpr@{ALPHA}']:.2f}/{pt[t].get(f'attrib_tpr@{ALPHA}', 0):.2f}" for t in pt))
    print(r["_timing"], r["_resplit"])
    print("top independent:", r["_top_independent_matches"])
    for rule, u in r["_without_reuse"].items():
        print("without works that share", rule, "- excluded:", u["excluded"], "flagged", u.get("excluded_flagged"), "FPR", u["result"]["thresholds"][str(ALPHA)]["test_fpr"],
              {t.split("_")[0]: round(x[f"tpr@{ALPHA}"], 3) for t, x in u["result"]["per_transform"].items()})
    for kk, v in o["minhash_lsh"].items():
        print(kk, round(v["mean_candidates"], 1), {t: round(x, 2) for t, x in v["recall"].items()})
    for kk, v in o["sensitivity"].items():
        print(kk, round(v["auc_all"], 4), round(v["tpr_mean"], 3), round(v["test_fpr"], 4))
