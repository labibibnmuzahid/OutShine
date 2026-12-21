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
    """Smallest threshold t such that P(neg >= t) <= target_fpr (score: higher = more similar)."""
    neg = np.sort(np.asarray(neg, dtype=float))
    n = len(neg)
    allowed = int(math.floor(target_fpr * n))
    if allowed <= 0:
        return float(np.nextafter(neg[-1], np.inf))
    # we may accept at most `allowed` negatives at or above t
    t = neg[n - allowed]
    # if ties push the count over the budget, move just above the tie value
    if (neg >= t).sum() > allowed:
        t = float(np.nextafter(t, np.inf))
    return float(t)


def evaluate(pos_by_t: Dict[str, np.ndarray], neg: np.ndarray,
             fprs: Iterable[float] = (0.01, 0.001)) -> dict:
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
                     fprs: Iterable[float] = (0.01, 0.001), seed: int = SEED,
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
