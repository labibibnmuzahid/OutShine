"""Calibrated fusion of several similarity views with an exact finite-sample guarantee.

Input: for every view v, the maximum scores c_1v, ..., c_nv of n independent
calibration works over the registry, and the scores x_v of a new work.

Transformation.  Let Z_v be the n + 1 values of view v, the new one included.
Every y in Z_v is mapped to its rank among the other n values,

    g_v(y) = #{z in Z_v \\ y : z < y} / n,

continued linearly beyond the largest of them,

    g_v(y) = 1 + (y - max(Z_v \\ y)) / (q90(Z_v) - median(Z_v))    if y > max(Z_v \\ y),

so that far outliers remain comparable.  The fused score G is the maximum over
the views: a work is suspicious if any single view is.

Decision.  The conformal p-value of the new work is

    p = (1 + #{i : G_i >= G_new}) / (n + 1),

and the work is flagged if p <= alpha.  All n + 1 works are treated alike, so
if the new work is independent of the registry and exchangeable with the
calibration works, p is super-uniform: Pr[p <= alpha] <= alpha for every n,
every number of views and any dependence between them.
"""

from __future__ import annotations

from typing import Mapping, Sequence

import numpy as np


class RankFusion:
    def __init__(self, cal: Mapping[str, Sequence[float]]):
        self.views = tuple(cal)
        self.cal = {v: np.asarray(cal[v], float) for v in self.views}
        self.n = len(self.cal[self.views[0]])
        if self.n < 3:
            raise ValueError("at least three calibration scores are needed")
        self.ref = {v: np.sort(c) for v, c in self.cal.items()}
        self.less = {v: np.searchsorted(self.ref[v], self.cal[v], side="left") for v in self.views}

    def _order_stat(self, v: str, x: np.ndarray, k: int) -> np.ndarray:
        """k-th smallest (0-based) of the calibration scores together with x."""
        r = self.ref[v]
        lo = r[k - 1] if k > 0 else -np.inf
        hi = r[k] if k < self.n else np.inf
        return np.clip(x, lo, hi)

    def _scale(self, v: str, x: np.ndarray) -> np.ndarray:
        return np.maximum(self._order_stat(v, x, int(0.9 * (self.n + 1))) - self._order_stat(v, x, (self.n + 1) // 2), 1e-9)

    def __call__(self, scores: Mapping[str, np.ndarray]) -> np.ndarray:
        """Fused score G of new works; larger means more suspicious."""
        return np.max(self.transform(scores), axis=0)

    def transform(self, scores: Mapping[str, np.ndarray]) -> np.ndarray:
        """g_v of every view (first axis) for new works."""
        g = []
        for v in self.views:
            x, r = np.asarray(scores[v], float), self.ref[v]
            g.append(np.where(x > r[-1], 1.0 + (x - r[-1]) / self._scale(v, x), np.searchsorted(r, x, side="left") / self.n))
        return np.array(g)

    def p_value(self, scores: Mapping[str, np.ndarray]) -> np.ndarray:
        """Exact conformal p-values of new works (one value per element of the score arrays)."""
        X = {v: np.atleast_1d(np.asarray(scores[v], float)) for v in self.views}
        new = np.atleast_1d(self(X))
        G = np.full((len(new), self.n), -np.inf)
        for v in self.views:
            x, c, r = X[v][:, None], self.cal[v][None, :], self.ref[v]
            g = (self.less[v][None, :] + (x < c)) / self.n
            if r[-1] > r[-2]:                                          # a unique largest calibration score
                t = int(np.argmax(self.cal[v]))
                rest = np.maximum(X[v], r[-2])
                g[:, t] = np.where(r[-1] > rest, 1.0 + (r[-1] - rest) / self._scale(v, X[v]), g[:, t])
            np.maximum(G, g, out=G)
        p = (1.0 + (G >= new[:, None]).sum(axis=1)) / (self.n + 1)
        return p if np.ndim(scores[self.views[0]]) else p[0]


def conformal_threshold(cal: np.ndarray, alpha: float) -> float:
    """Single-score counterpart: smallest t such that at most floor(alpha n) calibration scores are >= t."""
    s = np.sort(np.asarray(cal, float))
    k = int(np.floor(alpha * len(s) + 1e-9))
    if k == 0:
        return float(np.nextafter(s[-1], np.inf))
    t = s[len(s) - k]
    return float(np.nextafter(t, np.inf)) if (s >= t).sum() > k else float(t)


def fpr_band(n: int, alpha: float, level: float = 0.95) -> tuple[float, float]:
    """Central interval of the false-positive rate realised by one calibration sample (a Beta distribution
    for a continuous score): the guarantee holds on average over calibration samples, not for each of them."""
    from scipy.stats import beta
    k = int(np.floor(alpha * (n + 1) + 1e-9))
    if k == 0:
        return 0.0, 0.0
    a = (1 - level) / 2
    return float(beta.ppf(a, k, n + 1 - k)), float(beta.ppf(1 - a, k, n + 1 - k))
