"""Set-similarity estimation: exact Jaccard/containment and MinHash sketches.

MinHash (Broder, 1997) estimates the Jaccard resemblance J(A,B)=|A∩B|/|A∪B|
from fixed-size signatures: Pr[min h(A) = min h(B)] = J(A,B).  We use
``num_perm`` universal hash functions h_i(x) = (a_i x + b_i) mod p with the
Mersenne prime p = 2**31 - 1, so every product fits in an unsigned 64-bit
integer and the computation vectorises in NumPy.
"""

from __future__ import annotations

import numpy as np

MERSENNE31 = np.uint64((1 << 31) - 1)


def jaccard(a: np.ndarray, b: np.ndarray) -> float:
    """Exact Jaccard resemblance of two fingerprint sets (as uint64 arrays)."""
    if a.size == 0 and b.size == 0:
        return 1.0
    inter = np.intersect1d(a, b, assume_unique=False).size
    union = np.union1d(a, b).size
    return inter / union if union else 0.0


def containment(a: np.ndarray, b: np.ndarray) -> float:
    """Exact containment C(A,B) = |A∩B| / |A| (fraction of A found in B)."""
    a = np.unique(a)
    if a.size == 0:
        return 0.0
    return np.intersect1d(a, b).size / a.size


class MinHasher:
    """Vectorised MinHash with ``num_perm`` permutations."""

    def __init__(self, num_perm: int = 128, seed: int = 20240930):
        rng = np.random.default_rng(seed)
        self.num_perm = num_perm
        p = int(MERSENNE31)
        self.a = rng.integers(1, p, size=num_perm, dtype=np.uint64)
        self.b = rng.integers(0, p, size=num_perm, dtype=np.uint64)

    def signature(self, fingerprints: np.ndarray) -> np.ndarray:
        x = np.unique(np.asarray(fingerprints, dtype=np.uint64))
        if x.size == 0:
            return np.full(self.num_perm, np.iinfo(np.uint32).max, dtype=np.uint32)
        x = (x & np.uint64(0xFFFFFFFF)) % MERSENNE31  # 31-bit universe
        sig = np.empty(self.num_perm, dtype=np.uint32)
        # chunk over set elements to bound memory for very large sets
        chunk = 4096
        cur = np.full(self.num_perm, np.iinfo(np.uint64).max, dtype=np.uint64)
        for s in range(0, x.size, chunk):
            xs = x[s:s + chunk]
            hv = (self.a[:, None] * xs[None, :] + self.b[:, None]) % MERSENNE31
            cur = np.minimum(cur, hv.min(axis=1))
        sig[:] = cur.astype(np.uint32)
        return sig

    @staticmethod
    def estimate(sig_a: np.ndarray, sig_b: np.ndarray) -> float:
        return float(np.mean(sig_a == sig_b))
