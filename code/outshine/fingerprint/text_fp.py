"""Document fingerprinting: canonical text, word shingles, MinHash, SimHash.

* ``digest_canonical`` = SHA-256 of the canonical text (Unicode NFKC,
  case-folded, punctuation removed, whitespace collapsed).  It is invariant
  to re-formatting but not to any wording change.
* ``shingles`` = 64-bit hashes of all contiguous word k-shingles; their
  resemblance/containment captures partial copying (Broder, 1997).
* ``simhash`` = 64-bit Charikar SimHash, included as a baseline.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

import numpy as np

from .hashing import kgram_hashes, sha256, stable_token_id

_WORD_RE = re.compile(r"[^\W_]+(?:'[^\W_]+)?", re.UNICODE)


def canonical_text(text: str) -> str:
    t = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(_WORD_RE.findall(t))


def words(text: str) -> list[str]:
    return canonical_text(text).split()


@dataclass
class TextFingerprint:
    digest_raw: bytes
    digest_canonical: bytes
    shingles: np.ndarray  # unique uint64
    simhash: int
    n_words: int


class TextFingerprinter:
    def __init__(self, k: int = 3):
        self.k = k
        self._vocab: dict[str, int] = {}

    def _ids(self, ws: list[str]) -> np.ndarray:
        out = np.empty(len(ws), dtype=np.uint64)
        for i, w in enumerate(ws):
            v = self._vocab.get(w)
            if v is None:
                v = self._vocab[w] = stable_token_id(w)
            out[i] = v
        return out

    @staticmethod
    def simhash(hashes: np.ndarray) -> int:
        if hashes.size == 0:
            return 0
        bits = ((hashes[:, None] >> np.arange(64, dtype=np.uint64)[None, :]) & np.uint64(1)).astype(np.int64)
        v = (2 * bits - 1).sum(axis=0)
        out = 0
        for i in range(64):
            if v[i] > 0:
                out |= 1 << i
        return out

    def fingerprint(self, text: str | bytes) -> TextFingerprint:
        raw = text if isinstance(text, bytes) else text.encode("utf-8")
        s = raw.decode("utf-8", errors="replace")
        canon = canonical_text(s)
        ws = canon.split()
        ids = self._ids(ws)
        sh = np.unique(kgram_hashes(ids, self.k))
        unigram = kgram_hashes(ids, 1)  # term frequency acts as the SimHash weight
        return TextFingerprint(sha256(raw), sha256(canon.encode("utf-8")), sh,
                               self.simhash(unigram), len(ws))
