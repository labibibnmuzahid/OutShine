"""Experiment 6c - what do the parts of the project-level oracle contribute?

Same packages, attacks and calibration as Experiment 6a, all 400 packages
registered, target rate ALPHA.

(a) The complete oracle against variants without the chance correction and
    with single views or pairs of views.
(b) The number of calibration projects.
(c) The rule for independent packages: results if packages that share 20
    identical lines of code with a registered one are not left out.

All rates are averages over the random divisions of the independent packages into
calibration and test packages that Experiment 6a uses.
"""

from __future__ import annotations

import json
import os
import time

import numpy as np

from common import ALPHA, FLOOR, RESULTS, env_info, save_json
from exp6_scale import DIVISIONS, N_SOURCES, attacked, division, independent, load
from outshine.oracle import Background, RankFusion, pool
from outshine.oracle.engine import VIEWS, corrected

VARIANTS = {"complete": VIEWS, "no anchors": ("normalised", "raw"), "no raw text": ("normalised", "anchors"), "no normalised tokens": ("raw", "anchors"),
            "normalised only": ("normalised",), "raw only": ("raw",), "anchors only": ("anchors",)}


def main():
    t0 = time.time()
    d, bg, reg, cal, test, small = load()
    entry_of = {e["name"]: e for e in json.load(open(os.path.join(RESULTS, "pypi_corpus.json")))["top"]}
    cal_i, test_i = independent(d, cal, reg), independent(d, test, reg)
    B = Background([pool(d[n]["own"]) for n in bg])
    R = B.compare([pool(d[n]["own"]) for n in reg])
    q_reg = {v: np.array([B.chance(pool(d[n]["own"]))[v] for n in reg]) for v in VIEWS}
    att = attacked(entry_of, small, [d[n]["own"] for n in test_i[:N_SOURCES]])

    def best(projects):
        """Largest score over the registry, with and without the chance correction."""
        out = {c: {v: [] for v in VIEWS} for c in (True, False)}
        for p in projects:
            q = B.chance(p)
            for v in VIEWS:
                inter, w = R[v].intersections(p[v])
                out[True][v].append(corrected(inter, w, R[v].total, q[v], q_reg[v], B.mu).max())
                out[False][v].append(corrected(inter, w, R[v].total, 0.0, np.zeros(len(reg)), B.mu).max())
        return {c: {v: np.array(x) for v, x in s.items()} for c, s in out.items()}

    S_cal, S_test = best([pool(d[n]["own"]) for n in cal_i]), best([pool(d[n]["own"]) for n in test_i])
    S_att = {k: best([pool(v[n]) for n in small]) for k, v in att.items()}
    print(f"scores done [{time.time() - t0:.0f} s]", flush=True)

    def flags(fusion, s, views):
        s = {v: s[v] for v in views}
        return (fusion.p_value(s) <= ALPHA + 1e-12) & (np.max(list(s.values()), axis=0) >= FLOOR)

    # averages over random divisions of the independent packages into n calibration packages and test packages
    both = {c: {v: np.concatenate([S_cal[c][v], S_test[c][v]]) for v in VIEWS} for c in (True, False)}

    def divisions(views, c, n, S=None):
        S = S or both[c]
        fpr, det = [], {k: [] for k in S_att}
        for r in range(DIVISIONS):
            i = division(r, len(S[views[0]]))                     # the divisions of Experiment 6a
            f = RankFusion({v: S[v][i[:n]] for v in views})
            fpr.append(flags(f, {v: S[v][i[n:]] for v in views}, views).mean())
            for k, s in S_att.items():
                det[k].append(flags(f, s[c], views).mean())
        stat = lambda x: {"mean": float(np.mean(x)), "sd": float(np.std(x))}
        return {"fpr": stat(fpr), "detected": {k: stat(x) for k, x in det.items()}}

    rows, sizes = [], []
    for name, views, c in [("no chance correction", VIEWS, False)] + [(n, v, True) for n, v in VARIANTS.items()]:
        rows.append({"variant": name, **divisions(views, c, len(cal_i))})
        print(f"{name:24s} FPR {rows[-1]['fpr']['mean']:.3f} ", {k: round(x["mean"], 2) for k, x in rows[-1]["detected"].items()}, flush=True)
    for n in (50, 100, 150, 200, len(cal_i), 400):
        sizes.append({"calibration": n, "bound": float(np.floor(ALPHA * (n + 1) + 1e-9) / (n + 1)), **divisions(VIEWS, True, n)})
        print(f"{n:4d} calibration packages: FPR {sizes[-1]['fpr']['mean']:.4f} +- {sizes[-1]['fpr']['sd']:.4f} (bound {sizes[-1]['bound']:.4f}) ", {k: round(x["mean"], 2) for k, x in sizes[-1]["detected"].items()}, flush=True)

    # (c) all packages of the two sets, whether or not they contain registered code
    A = best([pool(d[n]["own"]) for n in cal + test])[True]
    everything = {"packages": len(cal) + len(test), "calibration": len(cal), **divisions(VIEWS, True, len(cal), A)}
    print(f"no rule: FPR {everything['fpr']['mean']:.3f} ", {k: round(x["mean"], 2) for k, x in everything["detected"].items()}, flush=True)
    save_json("exp6_ablation.json", {"env": env_info(), "config": {"alpha": ALPHA, "registry": len(reg), "calibration": len(cal_i), "test": len(test_i), "sources": N_SOURCES, "divisions": DIVISIONS},
              "variants": rows, "calibration_size": sizes, "without_rule": everything, "runtime_s": time.time() - t0})


if __name__ == "__main__":
    main()
