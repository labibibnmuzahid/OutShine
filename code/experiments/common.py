"""Shared utilities for the OutShine experiments."""

from __future__ import annotations

import json
import math
import os
import platform
import sys
import time
from typing import Dict, Iterable

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CODE = os.path.join(ROOT, "code")
DATA = os.path.join(ROOT, "data")
RESULTS = os.path.join(ROOT, "results")
FIGURES = os.path.join(ROOT, "figures")
os.environ.setdefault("NLTK_DATA", os.path.join(DATA, "nltk_data"))
os.makedirs(RESULTS, exist_ok=True)
os.makedirs(FIGURES, exist_ok=True)
sys.path.insert(0, CODE)

SEED = 20240930  # date of the original OutShine white paper
ALPHA = 0.02     # target false-positive rate of all experiments unless stated otherwise
FPRS = (0.05, 0.02, 0.01, 0.001)
FLOOR = 0.05     # smallest share in some view that counts as substantial (as in outshine.oracle.Calibration)


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95 % Wilson score interval for a binomial proportion."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def auc(pos: np.ndarray, neg: np.ndarray) -> float:
    """ROC-AUC via the Mann-Whitney U statistic (ties count one half)."""
    pos = np.asarray(pos, dtype=float)
    neg = np.asarray(neg, dtype=float)
    allv = np.concatenate([pos, neg])
    order = allv.argsort(kind="mergesort")
    ranks = np.empty_like(order, dtype=float)
    sv = allv[order]
    i = 0
    n = len(allv)
    while i < n:  # average ranks for ties
        j = i
        while j + 1 < n and sv[j + 1] == sv[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1
        i = j + 1
    r_pos = ranks[: len(pos)].sum()
    u = r_pos - len(pos) * (len(pos) + 1) / 2
    return float(u / (len(pos) * len(neg)))


def threshold_at_fpr(neg: np.ndarray, target_fpr: float) -> float:
    """Smallest threshold t whose conformal p-value (1 + #{neg >= t}) / (n + 1) is at most target_fpr, so that the
    false-positive rate of a new independent work is bounded by the target (score: higher = more similar)."""
    neg = np.sort(np.asarray(neg, dtype=float))
    n = len(neg)
    allowed = int(math.floor(target_fpr * (n + 1) + 1e-9)) - 1
    if allowed <= 0:
        return float(np.nextafter(neg[-1], np.inf))
    # we may accept at most `allowed` negatives at or above t
    t = neg[n - allowed]
    # if ties push the count over the budget, move just above the tie value
    if (neg >= t).sum() > allowed:
        t = float(np.nextafter(t, np.inf))
    return float(t)


def evaluate(pos_by_t: Dict[str, np.ndarray], neg: np.ndarray,
             fprs: Iterable[float] = FPRS) -> dict:
    out = {"n_neg": int(len(neg)), "per_transform": {}, "thresholds": {}}
    allpos = np.concatenate([np.asarray(v, float) for v in pos_by_t.values()])
    out["auc_all"] = auc(allpos, neg)
    for f in fprs:
        t = threshold_at_fpr(neg, f)
        out["thresholds"][str(f)] = {"t": t, "realised_fpr": float((np.asarray(neg) >= t).mean())}
    for name, pos in pos_by_t.items():
        pos = np.asarray(pos, float)
        rec = {"n": int(len(pos)), "auc": auc(pos, neg), "mean_score": float(pos.mean())}
        for f in fprs:
            t = out["thresholds"][str(f)]["t"]
            k = int((pos >= t).sum())
            lo, hi = wilson_ci(k, len(pos))
            rec[f"tpr@{f}"] = k / len(pos)
            rec[f"ci@{f}"] = [lo, hi]
        out["per_transform"][name] = rec
    return out


def evaluate_queries(pos_by_t: Dict[str, np.ndarray], neg: np.ndarray,
                     attrib_by_t: Dict[str, np.ndarray] | None = None,
                     fprs: Iterable[float] = FPRS, seed: int = SEED,
                     higher_is_similar: bool = True) -> dict:
    """Per-query evaluation with held-out threshold calibration.

    ``pos_by_t[t]``  - best-match score of each plagiarised query (transform t)
    ``neg``          - best-match score of each *independent* query
    ``attrib_by_t``  - whether the best match is the true source (optional)

    Negatives are split 50/50 into a calibration half (used to set the
    threshold for each target FPR) and a test half (used to report the
    realised FPR).  Scores are oriented so that larger = more similar; pass
    ``higher_is_similar=False`` for distances.
    """
    sgn = 1.0 if higher_is_similar else -1.0
    neg = sgn * np.asarray(neg, dtype=float)
    rng = np.random.default_rng(seed)
    perm = rng.permutation(len(neg))
    cal, test = neg[perm[: len(neg) // 2]], neg[perm[len(neg) // 2:]]
    out = {"n_neg": int(len(neg)), "n_neg_cal": int(len(cal)), "n_neg_test": int(len(test)),
           "per_transform": {}, "thresholds": {}}
    allpos = np.concatenate([sgn * np.asarray(v, float) for v in pos_by_t.values()])
    out["auc_all"] = auc(allpos, neg)
    for f in fprs:
        t = threshold_at_fpr(cal, f)
        k = int((test >= t).sum())
        out["thresholds"][str(f)] = {"t": float(sgn * t), "test_fpr": k / len(test),
                                     "test_fpr_ci": list(wilson_ci(k, len(test)))}
    for name, pos in pos_by_t.items():
        pos = sgn * np.asarray(pos, float)
        rec = {"n": int(len(pos)), "auc": auc(pos, neg), "mean_score": float(sgn * pos.mean())}
        for f in fprs:
            t = sgn * out["thresholds"][str(f)]["t"]
            hit = pos >= t
            k = int(hit.sum())
            rec[f"tpr@{f}"] = k / len(pos)
            rec[f"ci@{f}"] = list(wilson_ci(k, len(pos)))
            if attrib_by_t is not None:
                rec[f"attrib_tpr@{f}"] = float((hit & np.asarray(attrib_by_t[name], bool)).mean())
        out["per_transform"][name] = rec
    return out


def shares_passage(sets, registered) -> np.ndarray:
    """For every set of window hashes: does it share a window with any registered work?"""
    known = np.unique(np.concatenate(registered))
    return np.array([bool((known[np.minimum(np.searchsorted(known, s), len(known) - 1)] == s).any()) for s in sets])


def without_reuse(pos: dict, neg: dict, masks: dict, views, transforms) -> dict:
    """Secondary analysis, added after the first evaluation: results of the oracle if works that share a long verbatim
    passage with a registered one are not counted as independent, for every rule in masks (name -> works that remain),
    and how many of the excluded works it flags."""
    out = {}
    for rule, mask in masks.items():
        clean = {m: np.asarray(x)[mask] for m, x in neg.items()}
        n = int(mask.sum())
        cal = np.random.default_rng(SEED).permutation(n)[: n // 2]
        out[rule] = {"excluded": int((~mask).sum()), "result": evaluate_fused(pos, clean, views, transforms), "resplit": resplit(pos, clean, views, transforms)}
        if not mask.all():
            _, (p, _) = fused_p_values(pos, {m: np.concatenate([clean[m], np.asarray(x)[~mask]]) for m, x in neg.items()}, views, [], cal, np.arange(n, len(mask)))
            out[rule]["excluded_flagged"] = {str(a): int((p <= a + 1e-12).sum()) for a in FPRS}
    return out


def fused_p_values(pos: dict, neg: dict, views, transforms, cal, test):
    """Conformal p-values and fused scores of queries and of held-out independent works (exact digests get the minimum)."""
    from outshine.oracle.calibration import RankFusion
    f = RankFusion({v: np.asarray(neg[v], float)[cal] for v in views})
    floor = 1.0 / (len(cal) + 1)

    def both(get):
        s = {v: np.asarray(get(v), float) for v in views}
        ex = np.maximum(np.asarray(get("raw_sha256")), np.asarray(get("canon_sha256"))) > 0
        substantial = np.max(list(s.values()), axis=0) >= FLOOR
        return np.where(ex, floor, np.where(substantial, f.p_value(s), 1.0)), np.where(ex, 1e6, f(s))
    return {t: both(lambda v: pos[v][t]) for t in transforms}, both(lambda v: np.asarray(neg[v])[test])


def evaluate_fused(pos: dict, neg: dict, views, transforms, attrib: dict | None = None, fprs=FPRS, seed: int = SEED) -> dict:
    """Counterpart of ``evaluate_queries`` for the oracle: exact-digest cascade, then rank fusion of the views.
    The same calibration half of the independent works is used; a work is flagged if its conformal p-value is <= alpha."""
    n = len(neg[views[0]])
    perm = np.random.default_rng(seed).permutation(n)
    cal, test = perm[: n // 2], perm[n // 2:]
    P, (p0, g0) = fused_p_values(pos, neg, views, transforms, cal, test)
    out = {"n_neg": n, "n_neg_cal": len(cal), "n_neg_test": len(test), "views": list(views), "per_transform": {}, "thresholds": {}}
    out["auc_all"] = auc(np.concatenate([P[t][1] for t in transforms]), g0)
    for f in fprs:
        k = int((p0 <= f + 1e-12).sum())
        out["thresholds"][str(f)] = {"t": f, "test_fpr": k / len(test), "test_fpr_ci": list(wilson_ci(k, len(test)))}
    for t in transforms:
        p, g = P[t]
        rec = {"n": len(p), "auc": auc(g, g0)}
        for f in fprs:
            hit = p <= f + 1e-12
            rec[f"tpr@{f}"], rec[f"ci@{f}"] = float(hit.mean()), list(wilson_ci(int(hit.sum()), len(p)))
            if attrib is not None:
                rec[f"attrib_tpr@{f}"] = float((hit & np.asarray(attrib[t], bool)).mean())
        out["per_transform"][t] = rec
    return out


def resplit(pos: dict, neg: dict, views, transforms, alpha: float = ALPHA, repeats: int = 200) -> dict:
    """Distribution of the realised FPR and of the mean TPR over random calibration / test splits."""
    n, fpr, tpr, each = len(neg[views[0]]), [], [], {t: [] for t in transforms}
    rng = np.random.default_rng(SEED + 1)
    for _ in range(repeats):
        perm = rng.permutation(n)
        P, (p0, _) = fused_p_values(pos, neg, views, transforms, perm[: n // 2], perm[n // 2:])
        fpr.append(float((p0 <= alpha + 1e-12).mean()))
        for t in transforms:
            each[t].append(float((P[t][0] <= alpha + 1e-12).mean()))
        tpr.append(float(np.mean([each[t][-1] for t in transforms])))
    q = lambda x: {"mean": float(np.mean(x)), "sd": float(np.std(x)), "q05": float(np.quantile(x, .05)), "q95": float(np.quantile(x, .95))}
    return {"repeats": repeats, "alpha": alpha, "fpr": q(fpr), "mean_tpr": q(tpr), "tpr": {t: q(x) for t, x in each.items()}}


def save_json(name: str, obj) -> str:
    path = os.path.join(RESULTS, name)
    with open(path, "w") as fh:
        json.dump(obj, fh, indent=2, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
    return path


def env_info() -> dict:
    import scipy
    return {
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "platform": platform.platform(),
        "cpu": _cpu_name(),
        "cores": os.cpu_count(),
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def _cpu_name() -> str:
    try:
        with open("/proc/cpuinfo") as fh:
            for line in fh:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor()
