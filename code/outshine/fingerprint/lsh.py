"""Sub-linear candidate retrieval for the verification oracle.

* ``MinHashLSH`` - banding technique (b bands x r rows) over MinHash
  signatures.  Two sets with Jaccard s become candidates with probability
  1 - (1 - s**r)**b (Leskovec, Rajaraman & Ullman, ch. 3).
* ``HammingIndex`` - multi-index hashing (Norouzi et al., CVPR 2012) for
  64-bit perceptual hashes: the code is split into m disjoint chunks, so any
  code within Hamming radius R of the query agrees with it on at least one
  chunk up to radius floor(R/m).  A vectorised linear scan with hardware
  popcount is also provided as the exact baseline.
"""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations
from typing import Dict, Hashable, Iterable, List, Set

import numpy as np


class MinHashLSH:
    def __init__(self, num_perm: int = 128, bands: int = 32):
        if num_perm % bands:
            raise ValueError("num_perm must be divisible by bands")
        self.b, self.r = bands, num_perm // bands
        self.tables: List[Dict[bytes, List[Hashable]]] = [defaultdict(list) for _ in range(bands)]
        self.size = 0

    def _keys(self, sig: np.ndarray) -> Iterable[bytes]:
        s = np.asarray(sig, dtype=np.uint32)
        for i in range(self.b):
            yield s[i * self.r:(i + 1) * self.r].tobytes()

    def insert(self, key: Hashable, sig: np.ndarray) -> None:
        for t, k in zip(self.tables, self._keys(sig)):
            t[k].append(key)
        self.size += 1

    def query(self, sig: np.ndarray) -> Set[Hashable]:
        out: Set[Hashable] = set()
        for t, k in zip(self.tables, self._keys(sig)):
            hit = t.get(k)
            if hit:
                out.update(hit)
        return out

    def threshold(self) -> float:
        """Approximate similarity at which the S-curve is steepest."""
        return (1.0 / self.b) ** (1.0 / self.r)

    def candidate_probability(self, s: float) -> float:
        return 1.0 - (1.0 - s ** self.r) ** self.b


def _popcount64(x: np.ndarray) -> np.ndarray:
    if hasattr(np, "bitwise_count"):
        return np.bitwise_count(x)
    # fallback: byte-table popcount
    table = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)
    b = x.view(np.uint8).reshape(-1, 8)
    return table[b].sum(axis=1)


class HammingIndex:
    def __init__(self, chunks: int = 4):
        if 64 % chunks:
            raise ValueError("chunks must divide 64")
        self.m = chunks
        self.bits = 64 // chunks
        self.codes: List[int] = []
        self.keys: List[Hashable] = []
        self.tables: List[Dict[int, List[int]]] = [defaultdict(list) for _ in range(chunks)]
        self._arr: np.ndarray | None = None

    def _chunks(self, code: int) -> List[int]:
        mask = (1 << self.bits) - 1
        return [(code >> (i * self.bits)) & mask for i in range(self.m)]

    def insert(self, key: Hashable, code: int) -> None:
        idx = len(self.codes)
        self.codes.append(code)
        self.keys.append(key)
        for t, c in zip(self.tables, self._chunks(code)):
            t[c].append(idx)
        self._arr = None

    def _neighbours(self, value: int, radius: int) -> Iterable[int]:
        yield value
        for r in range(1, radius + 1):
            for pos in combinations(range(self.bits), r):
                v = value
                for p in pos:
                    v ^= 1 << p
                yield v

    def query(self, code: int, radius: int) -> List[tuple]:
        """Exact radius search via multi-index hashing."""
        sub_r = radius // self.m
        cand: Set[int] = set()
        for t, c in zip(self.tables, self._chunks(code)):
            for v in self._neighbours(c, sub_r):
                hit = t.get(v)
                if hit:
                    cand.update(hit)
        out = []
        for i in cand:
            d = (self.codes[i] ^ code).bit_count()
            if d <= radius:
                out.append((self.keys[i], d))
        return out

    def scan(self, code: int, radius: int) -> List[tuple]:
        """Exact radius search via vectorised linear scan (baseline)."""
        if self._arr is None:
            self._arr = np.array(self.codes, dtype=np.uint64)
        d = _popcount64(self._arr ^ np.uint64(code))
        hits = np.nonzero(d <= radius)[0]
        return [(self.keys[i], int(d[i])) for i in hits]
