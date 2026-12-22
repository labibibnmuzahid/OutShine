"""Experiment 12 - poisoning the online calibration.

The thresholds follow the registry, so an adversary may try to raise them: it
registers a project that bundles renamed copies of k calibration packages.
Their maximum scores jump to about one, and if k exceeds the number of
calibration works allowed above the boundary, later copies of registered works
pass unnoticed.  The guard (Calibration.lifted) sends every submission that
would push a calibration project over the boundary to a human reviewer.

(a) effect of the attack on the detection of copies, without and with the guard;
(b) how many honest registrations the guard sends to review.
"""

from __future__ import annotations

import json
import os
import time

import numpy as np

from common import RESULTS, SEED, env_info, save_json, wilson_ci
from exp6_scale import N_REGISTRY, attacked, independent, load, rate
from outshine.oracle import Background, Calibration, ProjectIndex, RankFusion, pool
from outshine.oracle.engine import VIEWS

ALPHA, START, DRAWS = 0.02, 100, 20


def main():
    t0 = time.time()
    rng = np.random.default_rng(SEED + 12)
    d, bg, reg, cal, test, small = load()
    entry_of = {e["name"]: e for e in json.load(open(os.path.join(RESULTS, "pypi_corpus.json")))["top"]}
    P = {n: pool(d[n]["own"]) for n in bg + reg + cal + test}
    B = Background([P[n] for n in bg])
    cal_i = independent(d, cal, reg)
    C = Calibration(B, [P[n] for n in cal_i], alpha=ALPHA)
    ix = ProjectIndex(B, C, [P[n] for n in reg[:START]])
    # (b) honest growth from START to N_REGISTRY projects
    lifted = []
    for n in reg[START:]:
        lifted.append(len(C.lifted(P[n])))
        C.register([P[n]])
    print(f"honest registrations {START + 1}..{N_REGISTRY}: {sum(x > 0 for x in lifted)} of {len(lifted)} need a review, "
          f"at most {max(lifted)} calibration projects per registration  [{time.time() - t0:.0f} s]", flush=True)
    ix = ProjectIndex(B, C, [P[n] for n in reg])                  # registering again changes no maximum
    att = attacked(entry_of, small, None)
    best = lambda ps: {v: np.array([s[v].max() for s in ps]) for v in VIEWS}
    queries = {k: best([ix.scores(pool(v[n])) for n in small]) for k, v in att.items()}
    queries["independent"] = best([ix.scores(P[n]) for n in independent(d, test, reg)[:100]])

    def flagged(fusion):
        return {k: float(((fusion.p_value(s) <= ALPHA + 1e-12) & (np.max(list(s.values()), axis=0) >= C.floor)).mean()) for k, s in queries.items()}
    clean = flagged(C.fusion)
    print("no attack", clean, flush=True)
    rows = []
    for k in (1, 2, 4, 5, 6, 8, 12, 20):
        noticed, count, after = [], [], []
        for _ in range(DRAWS):
            pick = rng.choice(len(cal_i), k, replace=False)
            files = [P[cal_i[i]] for i in pick]                   # renaming preserves the normalised tokens and the anchors
            bad = {v: np.unique(np.concatenate([f[v] for f in files])) if v != "raw" else np.empty(0, np.uint64) for v in VIEWS}
            up = C.lifted(bad)
            noticed.append(len(up) > 0); count.append(len(up))
            s = C._scores(bad)
            after.append(flagged(RankFusion({v: np.maximum(C.maxima[v], s[v]) for v in VIEWS})))
        rows.append({"bundled": k, "noticed": rate(noticed), "lifted_mean": float(np.mean(count)),
                     "detected_without_guard": {q: float(np.mean([a[q] for a in after])) for q in clean}})
        print(k, {x: (round(y, 2) if isinstance(y, float) else y) for x, y in rows[-1].items() if x != "detected_without_guard"},
              {q: round(v, 2) for q, v in rows[-1]["detected_without_guard"].items()}, f"[{time.time() - t0:.0f} s]", flush=True)
    save_json("exp12_poison.json", {"env": env_info(), "config": {"alpha": ALPHA, "registry": len(reg), "calibration": len(cal_i), "draws": DRAWS},
              "honest": {"start": START, "registrations": len(lifted), "reviews": int(sum(x > 0 for x in lifted)), "max_lifted": int(max(lifted)),
                         "ci": list(wilson_ci(int(sum(x > 0 for x in lifted)), len(lifted)))},
              "clean": clean, "attack": rows, "runtime_s": time.time() - t0})


if __name__ == "__main__":
    main()
