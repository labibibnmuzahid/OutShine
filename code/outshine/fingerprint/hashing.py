"""Cryptographic and non-cryptographic hashing primitives.

SHA-256 (FIPS 180-4) is used for every security-relevant digest: file
digests, Merkle nodes, commitments and block hashes.  A fast 64-bit mixer
(SplitMix64 finaliser) is used only for *similarity* sketches, where
collision resistance is not a security requirement.
"""

from __future__ import annotations

import hashlib

import numpy as np

MASK64 = np.uint64(0xFFFFFFFFFFFFFFFF)


def sha256(data: bytes) -> bytes:
    """Return the 32-byte SHA-256 digest of ``data``."""
    return hashlib.sha256(data).digest()


def sha256_hex(data: bytes) -> str:
    """Return the hex SHA-256 digest of ``data``."""
    return hashlib.sha256(data).hexdigest()


def mix64(x: np.ndarray) -> np.ndarray:
    """SplitMix64 finaliser applied element-wise to a uint64 array.

    Turns structured integers (e.g. polynomial k-gram hashes) into
    well-distributed 64-bit values.  Arithmetic wraps modulo 2**64.
    """
    z = np.asarray(x, dtype=np.uint64).copy()
    with np.errstate(over="ignore"):
        z = z + np.uint64(0x9E3779B97F4A7C15)
        z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
        z = z ^ (z >> np.uint64(31))
    return z


def stable_token_id(token: str) -> int:
    """Deterministic 64-bit identifier of a token (independent of PYTHONHASHSEED)."""
    return int.from_bytes(hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest(), "little")


def kgram_hashes(token_ids: np.ndarray, k: int) -> np.ndarray:
    """Polynomial hashes of all contiguous k-grams of a token-id sequence.

    Implements a Karp-Rabin style rolling hash in vectorised form:
    h_j = mix64( sum_{i<k} t_{j+i} * P^{k-1-i}  mod 2**64 ).
    """
    t = np.asarray(token_ids, dtype=np.uint64)
    n = t.shape[0]
    if n < k:
        if n == 0:
            return np.empty(0, dtype=np.uint64)
        k = n  # a very short file still yields one fingerprint
    P = np.uint64(0x100000001B3)  # FNV-64 prime (odd)
    powers = np.ones(k, dtype=np.uint64)
    with np.errstate(over="ignore"):
        for i in range(k - 2, -1, -1):
            powers[i] = powers[i + 1] * P
        windows = np.lib.stride_tricks.sliding_window_view(t, k)
        acc = np.zeros(windows.shape[0], dtype=np.uint64)
        for i in range(k):
            acc = acc + windows[:, i] * powers[i]
    return mix64(acc)
