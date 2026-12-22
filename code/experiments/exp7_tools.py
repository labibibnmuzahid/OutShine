"""Experiment 7 - OutShine against established plagiarism detectors.

(a) The 12 code attacks and 1,000 independent modules of Experiment 1a, scored
    by JPlag 6.2.0 (with and without match merging) and Dolos 3 (k = 23, w = 17)
    under exactly the same protocol: maximum similarity over the registry,
    threshold calibrated on one half of the independent modules, evaluated on
    the other half.  Files that a tool cannot parse get score 0.
(b) IR-Plag (Karnalim et al., Informatics in Education 2019): 355 Java programs
    plagiarised by people at six levels and 105 independently written solutions
    of seven programming tasks, compared with the task's original program.  The
    oracle runs with its default parameters; the other six tasks are its
    background corpus.  A program is flagged if it is more similar to the original
    than all 15 independent solutions of its task, i.e. if its conformal p-value
    is 1/16, which bounds the false-positive rate for exchangeable solutions.

The tools write their scores with the drivers in tools/ (see README).
Usage: python exp7_tools.py WORKDIR
"""

from __future__ import annotations

import csv
import glob
import os
import sys

import numpy as np

import code_transforms as ct
from common import ALPHA, FLOOR, auc, env_info, evaluate_queries, save_json, wilson_ci
from outshine.oracle import Background, RankFusion, Sketcher, pool
from outshine.oracle.engine import VIEWS

WORK = sys.argv[1] if len(sys.argv) > 1 else "work"


def read(path, key, cols):
    with open(path) as fh:
        return {r[key].split("/")[-1]: [float(r[c]) if c[0] != "a" or c == "avg" else r[c] for c in cols] for r in csv.DictReader(fh)}


# ------------------------------------------------------------------------------------------ (a)
def attacks():
    out = {}
    orig = sorted(int(f[1:5]) for f in os.listdir(f"{WORK}/codeq/T0_exact"))
    cfg = {"jplag_avg": ("m0", "avg"), "jplag_max": ("m0", "max"), "jplag_merge_avg": ("m1", "avg"), "jplag_merge_max": ("m1", "max")}
    unparsed = {}
    for name, (m, col) in cfg.items():
        pos, att = {}, {}
        for t in ct.TRANSFORMS:
            p = f"{WORK}/jplag_out/{t}_{m}.csv"
            if not os.path.exists(p):
                return None
            d = read(p, "query", [col, "arg_" + col])
            pos[t] = np.array([d.get(f"q{o:04d}.py", [0.0, ""])[0] for o in orig])
            att[t] = np.array([d.get(f"q{o:04d}.py", [0.0, ""])[1].endswith(f"r{o:04d}.py") for o in orig])
            unparsed.setdefault(name, {})[t] = len(orig) - len(d)
        neg = {}
        for b in range(10):
            neg.update(read(f"{WORK}/jplag_out/neg{b}_{m}.csv", "query", [col]))
        nv = np.array([neg.get(f"n{i:04d}.py", [0.0])[0] for i in range(1000)])
        unparsed[name]["neg"] = 1000 - len(neg)
        out[name] = evaluate_queries(pos, nv, att)
    rows = list(csv.DictReader(open(f"{WORK}/dolos_out/attacks.csv"))) + list(csv.DictReader(open(f"{WORK}/dolos_out/neg.csv")))
    for name, col in (("dolos_sim", "sim"), ("dolos_cover", "cover")):
        d = {(r["set"], r["query"]): (float(r[col]), r["arg_" + col]) for r in rows}
        pos = {t: np.array([d.get((t, f"q{o:04d}.py"), (0.0, ""))[0] for o in orig]) for t in ct.TRANSFORMS}
        att = {t: np.array([d.get((t, f"q{o:04d}.py"), (0.0, ""))[1] == f"r{o:04d}.py" for o in orig]) for t in ct.TRANSFORMS}
        neg = {q: v[0] for (s, q), v in d.items() if s.startswith("negb")}
        out[name] = evaluate_queries(pos, np.array([neg.get(f"n{i:04d}.py", 0.0) for i in range(1000)]), att)
    return {"results": out, "unparsed": unparsed}


# ------------------------------------------------------------------------------------------ (b)
def irplag():
    cases = sorted(glob.glob(f"{WORK}/irplag/case-*"))
    n_cases = range(len(cases))
    read_src = lambda p: open(p, encoding="utf-8", errors="replace").read()
    new = [sorted(os.listdir(f"{c}/new")) for c in cases]
    sk = Sketcher(language="java")
    work = lambda path: pool([sk.file("Main.java", read_src(path))])
    progs = [[work(f"{c}/new/{f}") for f in fs] for c, fs in zip(cases, new)]
    orig = [work(f"{c}/old/orig.java") for c in cases]
    scores: dict[str, list] = {}
    for ci, c in enumerate(cases):
        for m, n, tag in ((0, 0, "jplag"), (1, 0, "jplag_merge"), (0, 1, "jplag_norm"), (1, 1, "jplag_norm_merge")):
            d = read(f"{c}/jplag_m{m}_n{n}.csv", "query", ["avg", "max"])
            for j, s in enumerate(("avg", "max")):
                scores.setdefault(f"{tag}_{s}", []).extend(d.get(f, [0.0, 0.0])[j] for f in new[ci])
        d = {r["query"]: r for r in csv.DictReader(open(f"{c}/dolos.csv"))}
        for col, name in (("sim", "dolos_sim"), ("cover", "dolos_cover")):
            scores.setdefault(name, []).extend(float(d[f][col]) if f in d else 0.0 for f in new[ci])
        B = Background([x for cj in n_cases if cj != ci for x in (orig[cj], *progs[cj])])
        M = B.score_matrix(progs[ci], [orig[ci]])
        for v in VIEWS:
            scores.setdefault(v, []).extend(M[v][:, 0])
    case = np.repeat(np.arange(len(cases)), [len(x) for x in new])
    lev = np.array([f.split("_")[0] for fs in new for f in fs]); neg = lev == "N"
    levels = sorted(set(lev[~neg]))
    scores = {k: np.array(v, float) for k, v in scores.items()}

    def task_auc(s, which):
        return float(np.mean([auc(s[(case == c) & which], s[(case == c) & neg]) for c in n_cases]))

    # the fused score and the p-value refer to the independent solutions of the same task; an independent
    # solution is scored against the other fourteen, so that no program is ranked against itself
    flagged = {}
    for name, views in (("oracle", VIEWS), ("oracle_lexical", VIEWS[:2])):
        fused, hit = np.zeros(len(case)), np.zeros(len(case), bool)
        for c in n_cases:
            here, own = case == c, np.flatnonzero((case == c) & neg)
            f, x = RankFusion({v: scores[v][own] for v in views}), {v: scores[v][here] for v in views}
            hit[here] = (f.p_value(x) <= 1.0 / (len(own) + 1) + 1e-12) & (np.max(list(x.values()), axis=0) >= FLOOR)
            fused[here] = f(x)
            for i in own:
                rest = own[own != i]
                f, x = RankFusion({v: scores[v][rest] for v in views}), {v: scores[v][i] for v in views}
                fused[i], hit[i] = f(x), f.p_value(x) <= 1.0 / len(own) + 1e-12
        flagged[name] = hit
        scores[name] = fused
    res = {}
    for name, s in scores.items():
        top = np.array([s[(case == c) & neg].max() for c in n_cases])
        second = np.array([np.sort(s[(case == c) & neg])[-2] for c in n_cases])
        hit = flagged.get(name, np.where(neg, s > second[case], s > top[case]))        # independent: against the other fourteen
        res[name] = {"auc": task_auc(s, ~neg), "auc_by_level": {l: task_auc(s, lev == l) for l in levels},
                     "auc_by_task": [auc(s[(case == c) & ~neg], s[(case == c) & neg]) for c in n_cases],
                     "fpr_leave_one_out": float(hit[neg].mean()), "tpr": float(hit[~neg].mean()), "tpr_ci": list(wilson_ci(int(hit[~neg].sum()), int((~neg).sum()))),
                     "tpr_by_level": {l: float(hit[lev == l].mean()) for l in levels}}
    return {"n_plagiarised": int((~neg).sum()), "n_independent": int(neg.sum()),
            "conformal_level": 1 / 16, "levels": {str(l): int((lev == l).sum()) for l in sorted(set(lev))}, "results": res}


if __name__ == "__main__":
    r = {"env": env_info(), "attacks": attacks(), "irplag": irplag()}
    save_json("exp7_tools.json", r)
    if r["attacks"]:
        for n, x in r["attacks"]["results"].items():
            print(f"{n:16s} AUC {x['auc_all']:.3f} FPR {x['thresholds'][str(ALPHA)]['test_fpr']:.3f} ",
                  " ".join(f"{v[f'tpr@{ALPHA}']:.2f}" for v in x["per_transform"].values()))
        print(r["attacks"]["unparsed"])
    x = r["irplag"]
    print(x["n_plagiarised"], x["n_independent"], x["levels"])
    for n, v in sorted(x["results"].items(), key=lambda e: -e[1]["auc"]):
        print(f"{n:22s} AUC {v['auc']:.3f} FPR {v['fpr_leave_one_out']:.3f} TPR {v['tpr']:.3f} ",
              " ".join(f"{l}:{a:.2f}/{v['tpr_by_level'][l]:.2f}" for l, a in v["auc_by_level"].items()))
