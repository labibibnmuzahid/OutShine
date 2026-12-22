"""Experiment 10 - geometric verification as a second stage for images.

Same registry, independent images and attacks as Experiment 1c.  The robust
perceptual fingerprint (RPF-256) is combined with SIFT matching and RANSAC
verification (outshine.fingerprint.geometry): the score of a query is the
largest number of keypoint matches with one registered image that agree on a
single similarity transform.  Ranks and thresholds are calibrated separately
for photographs and designs on the calibration half of the independent images.
The false-positive rate is also averaged over 200 random splits into halves;
with the argument --splits, only this part is computed and added to the results.
Needs opencv-python-headless and faiss-cpu.
"""

from __future__ import annotations

import json
import os
import sys
import time

import numpy as np

import exp1_image as E
import image_transforms as it
from common import ALPHA, RESULTS, SEED, auc, env_info, save_json, threshold_at_fpr, wilson_ci
from outshine.fingerprint.geometry import GeometricVerifier
from outshine.oracle.calibration import RankFusion

SWEEPS = {"rotate": [0, 2, 5, 10, 20, 30, 45, 90], "crop_keep": [1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4]}


def rpf(M, f):
    """RPF-256 distance to the nearest registered image, that image, and the ten nearest candidates."""
    _, _, _, _, p256, r256 = M
    w = E.words256
    qq = np.array([w(f.phash256), w(f.phash256_mirror)], dtype=np.uint64)
    d1 = np.bitwise_count(r256[:, :, None, :] ^ qq[None, None, :, :]).sum(axis=3).reshape(len(r256), -1).min(axis=1)
    qr = np.array([w(x) for x in f.region_phashes256], dtype=np.uint64)
    d2 = np.bitwise_count(p256[:, None, :] ^ qr[None, :, :]).sum(axis=2).min(axis=1)
    d = np.minimum(d1, d2)
    return float(d.min()), int(d.argmin()), np.argpartition(d, 10)[:10]


def repeated_splits(neg, repeats=200):
    """False-positive rate of the fused rule over random calibration / test splits of the independent images."""
    out = {}
    for dom, x in neg.items():
        N, rng, f = np.array([(s[0], s[2]) for s in x]), np.random.default_rng(SEED + 1), []
        for _ in range(repeats):
            perm = rng.permutation(len(N))
            cal, test = N[perm[: len(N) // 2]], N[perm[len(N) // 2:]]
            p = RankFusion({"rpf": cal[:, 0], "geo": cal[:, 1]}).p_value({"rpf": test[:, 0], "geo": test[:, 1]})
            f.append(float((p <= ALPHA + 1e-12).mean()))
        out[dom] = {"independent": len(N), "repeats": repeats, "fpr_mean": float(np.mean(f)), "fpr_sd": float(np.std(f))}
        print("repeated splits", dom, {k: round(v, 4) for k, v in out[dom].items()}, flush=True)
    return {"resplit": out, "independent_scores": {dom: [[s[0], s[2]] for s in x] for dom, x in neg.items()}}


def main():
    t0 = time.time()
    reg, indep, meta, attacked, q_fp, info = E.shared_corpus()
    print(f"corpus ready [{time.time() - t0:.0f} s]", info, flush=True)
    M = E.matrices([r[3] for r in reg])
    G = GeometricVerifier()
    t1 = time.time()
    G.build([G.features(r[2]) for r in reg])
    build_s = time.time() - t1
    print(f"index: {len(G.own)} descriptors in {build_s:.0f} s", flush=True)
    lat = []

    def score(data, f):
        d, a, near = rpf(M, f)
        t = time.perf_counter()
        n, b = G.best(G.features(data), near)
        lat.append(time.perf_counter() - t)
        return -d, a, float(n), b

    neg = {dom: [score(x[2], x[3]) for x in indep if x[0] == dom] for dom in ("photo", "design")}
    print(f"independent images scored [{time.time() - t0:.0f} s]", flush=True)
    splits = repeated_splits(neg)
    if "--splits" in sys.argv:
        with open(os.path.join(RESULTS, "exp10_geometry.json")) as fh:
            save_json("exp10_geometry.json", {**json.load(fh), **splits})
        return
    pos = {}
    for (oi, t), data, f in zip(meta, attacked, q_fp):
        pos.setdefault((reg[oi][0], t), []).append((*score(data, f), oi))
    print(f"attacks scored [{time.time() - t0:.0f} s], {1e3 * np.median(lat):.0f} ms per image", flush=True)

    out, rules = {}, {}
    for dom in ("photo", "design"):
        N = np.array([(x[0], x[2]) for x in neg[dom]])
        perm = np.random.default_rng(SEED).permutation(len(N))
        cal, test = perm[: len(N) // 2], perm[len(N) // 2:]
        fus = RankFusion({"rpf": N[cal, 0], "geo": N[cal, 1]})
        th = {"rpf": threshold_at_fpr(N[cal, 0], ALPHA), "geometry": threshold_at_fpr(N[cal, 1], ALPHA), "fused": -ALPHA - 1e-12}

        def S(x, fus=fus):                                   # decision scores: larger is more suspicious
            v = {"rpf": x[:, 0], "geo": x[:, 1]}
            return {"rpf": v["rpf"], "geometry": v["geo"], "fused": -fus.p_value(v)}

        def G_(x, fus=fus):                                  # finer score for the ROC curve (p-values have n + 1 levels)
            v = {"rpf": x[:, 0], "geo": x[:, 1]}
            return {"rpf": v["rpf"], "geometry": v["geo"], "fused": fus(v)}
        rules[dom] = (S, th)
        s_test, s_all = S(N[test]), G_(N[test])
        res = {m: {"fpr": float((s_test[m] >= th[m]).mean()), "fpr_ci": list(wilson_ci(int((s_test[m] >= th[m]).sum()), len(test))),
                   "threshold": float(th[m]), "tpr": {}, "attributed": {}} for m in th}
        allp = {m: [] for m in th}
        for t in it.TRANSFORMS:
            P = pos[(dom, t)]
            X = np.array([(p[0], p[2]) for p in P])
            right = {"rpf": np.array([p[1] == p[4] for p in P]), "geometry": np.array([p[3] == p[4] for p in P])}
            right["fused"] = right["rpf"] | right["geometry"]
            sx, gx = S(X), G_(X)
            for m in th:
                hit = sx[m] >= th[m]
                res[m]["tpr"][t] = float(hit.mean())
                res[m]["attributed"][t] = float((hit & right[m]).mean())
                allp[m].append(gx[m])
        for m in th:
            res[m]["auc"] = auc(np.concatenate(allp[m]), s_all[m])
            res[m]["mean_tpr"] = float(np.mean(list(res[m]["tpr"].values())))
        out[dom] = res
        for m in th:
            print(f"{dom:7s}{m:9s} AUC {res[m]['auc']:.3f} FPR {res[m]['fpr']:.3f} thr {th[m]:.2f} mean TPR {res[m]['mean_tpr']:.3f} | "
                  + " ".join(f"{t.split('_')[0]}={v:.2f}" for t, v in res[m]["tpr"].items()), flush=True)

    sub = {"photo": list(range(60)), "design": list(range(2000, 2040))}
    sweeps = {}
    for kind, values in SWEEPS.items():
        for dom, ids in sub.items():
            S, th = rules[dom]
            for v in values:
                datas = [E._sweep_attack((kind, v, reg[oi][2], SEED + oi)) for oi in ids]
                sc = [score(x, E._fp(x)) for x in datas]
                sx = S(np.array([(s[0], s[2]) for s in sc]))
                sweeps.setdefault(kind, {}).setdefault(dom, []).append({"value": v, **{m: float((sx[m] >= th[m]).mean()) for m in th}})
            print(kind, dom, [(r["value"], round(r["rpf"], 2), round(r["fused"], 2)) for r in sweeps[kind][dom]], flush=True)
    save_json("exp10_geometry.json", {"env": env_info(), "config": {**info, "descriptors": int(len(G.own)), "index_build_s": build_s,
              "ms_per_image": 1e3 * float(np.median(lat)), "side": G.side}, "results": out, "sweeps": sweeps, "runtime_s": time.time() - t0, **splits})


if __name__ == "__main__":
    main()
