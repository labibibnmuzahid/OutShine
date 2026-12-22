"""Exact inverted index over fingerprint sets (the oracle's main lookup path).

For a query set A the index returns |A ∩ B| for *every* registered set B in
one vectorised pass (posting-list expansion + bincount).  Two standard
refinements make the scores robust when the query is compared against the
whole registry and the maximum is taken:

* document-frequency filtering - fingerprints that occur in more than
  ``max_df`` x N registered works are boilerplate and are ignored
  (cf. MOSS's -m option and Dolos);
* a regularised overlap coefficient

      ovl_lambda(A, B) = |A ∩ B| / (min(|A|, |B|) + lambda)

  which keeps containment-type evidence (excerpts, padding) but prevents
  low-information works with only a handful of fingerprints from scoring 1.
"""

from __future__ import annotations

import numpy as np


class InvertedIndex:
    def __init__(self, sets: list[np.ndarray], max_df: float | None = None, stop: np.ndarray | None = None):
        """``stop`` replaces the document-frequency filter by the stop list of another index."""
        sets = [np.unique(np.asarray(s, dtype=np.uint64)) for s in sets]
        self.stop = np.empty(0, dtype=np.uint64)
        if stop is not None:
            self.stop = stop
            sets = [s[~np.isin(s, stop)] for s in sets]
        elif max_df is not None and sets:
            u, c = np.unique(np.concatenate(sets), return_counts=True)
            self.stop = u[c > max(1, int(max_df * len(sets)))]
            sets = [s[~np.isin(s, self.stop)] for s in sets]
        self.sizes = np.array([len(s) for s in sets], dtype=np.int64)
        fps = np.concatenate(sets) if sets else np.empty(0, dtype=np.uint64)
        own = (np.concatenate([np.full(len(s), i, dtype=np.int64) for i, s in enumerate(sets)])
               if sets else np.empty(0, dtype=np.int64))
        order = np.argsort(fps, kind="stable")
        self.fps, self.own = fps[order], own[order]
        self.n = len(sets)

    def filter(self, q: np.ndarray) -> np.ndarray:
        q = np.unique(np.asarray(q, dtype=np.uint64))
        return q[~np.isin(q, self.stop)] if self.stop.size else q

    def intersections(self, q: np.ndarray) -> np.ndarray:
        lo = np.searchsorted(self.fps, q, "left")
        hi = np.searchsorted(self.fps, q, "right")
        counts = hi - lo
        total = int(counts.sum())
        if total == 0:
            return np.zeros(self.n, dtype=np.int64)
        starts = np.repeat(lo, counts)
        offsets = np.arange(total) - np.repeat(np.cumsum(counts) - counts, counts)
        return np.bincount(self.own[starts + offsets], minlength=self.n)

    def raw(self, q: np.ndarray):
        q = self.filter(q)
        return self.intersections(q).astype(float), float(len(q)), self.sizes.astype(float)

    def scores(self, q: np.ndarray, lam: float = 0.0) -> dict:
        return similarity(*self.raw(q), lam=lam)


def similarity(inter: np.ndarray, a: float, b: np.ndarray, lam: float = 0.0) -> dict:
    union = a + b - inter
    with np.errstate(divide="ignore", invalid="ignore"):
        jac = np.where(union > 0, inter / union, 0.0)
        ovl = np.where(np.minimum(a, b) + lam > 0, inter / (np.minimum(a, b) + lam), 0.0)
    return {"jaccard": jac, "overlap": ovl}
