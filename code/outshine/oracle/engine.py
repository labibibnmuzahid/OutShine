"""Similarity engine of the verification oracle.

Views.  A work is described by one set of 64-bit fingerprints per view.  Source
code has three views, each the union over the files of a project: winnowed
fingerprints of the normalised token stream, word 5-shingles of the raw source,
and behaviour-bearing anchors (outshine.fingerprint.anchors).  Documents have
two: word 3-shingles of the canonical text, and anchors.  The engine works with
any views; it reads their names from the works of the background corpus.

Pooled evidence.  Every fingerprint a has a weight w(a) = ln((B + 1) / (df(a) + 1)),
estimated once on a public background corpus of B projects.  Evidence is pooled
over all files of a project before anything is thresholded, so many weak
file-level similarities that point to the same project add up.  Let S be the
lighter and L the heavier of a submission P and a registered project X, and let
I = W(P n X).  The score is the share of S that reappears in L, corrected for
chance:

    s(P, X) = (I - q_L W(S)) / ((1 - q_L) W(S) + mu).

q_L is the average share of an unrelated project that L covers by accident;
without it a small project would always look similar to a very large one.
Because the lighter side is the reference, s is high both if P is mostly X and
if X is hidden inside a larger P.

Weights and chance shares are estimated once on the background corpus and then
pinned, so s is a fixed symmetric function of two projects.

Calibration.  The maximum scores of n independent calibration projects over the
registry turn the maximum scores of a submission into one conformal p-value
(outshine.oracle.calibration).  The submission is flagged if p <= alpha and if
the shared part is substantial (at least ``floor`` in some view).  Since s does
not depend on other registered projects, the maxima can only grow, and
``Calibration`` updates them with a single lookup whenever a project is
registered: the false-positive guarantee holds at every registry size.

Poisoning.  A registered project that reproduces several calibration projects
would raise their maxima and thereby blind the test.  The boundary can move only
if some calibration project crosses it, so ``Calibration.lifted`` reports the
calibration projects that a submission would push over the boundary; such a
submission is registered only after a human has looked at it, and a pending one
is left out of the calibration.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Iterable, Optional, Sequence

import numpy as np

from ..fingerprint.anchors import AnchorIndex, code_anchors, text_anchors
from ..fingerprint.code_fp import CodeFingerprinter
from ..fingerprint.text_fp import TextFingerprinter
from .calibration import RankFusion

VIEWS = ("normalised", "raw", "anchors")


@dataclass(frozen=True)
class FileSketch:
    path: str
    size: int
    digest: bytes             # SHA-256 of the content
    canonical: bytes          # SHA-256 of the normalised token stream
    n_tokens: int
    normalised: np.ndarray
    raw: np.ndarray
    anchors: np.ndarray

    def record(self) -> bytes:
        """Canonical byte encoding; its digest is one leaf of the sketch tree."""
        p = self.path.encode()
        head = len(p).to_bytes(2, "big") + p + self.size.to_bytes(8, "big") + self.digest + self.canonical
        body = b"".join(len(v).to_bytes(4, "big") + np.asarray(v, dtype=">u8").tobytes()
                        for v in (self.normalised, self.raw, self.anchors))
        return head + self.n_tokens.to_bytes(8, "big") + body


class Sketcher:
    def __init__(self, k: int = 12, w: int = 8, raw_k: int = 5, language: str = "python"):
        self.code, self.text, self.language = CodeFingerprinter(k, w, language), TextFingerprinter(raw_k), language

    def file(self, path: str, content: bytes | str) -> FileSketch:
        b = content if isinstance(content, bytes) else content.encode("utf-8")
        s = b.decode("utf-8", errors="replace")
        f = self.code.fingerprint(b)
        return FileSketch(path, len(b), f.digest_raw, f.digest_canonical, f.n_tokens, f.fingerprints,
                          self.text.fingerprint(s).shingles, code_anchors(s, self.language))

    def project(self, files: Iterable[tuple[str, bytes | str]]) -> list[FileSketch]:
        return [self.file(p, c) for p, c in sorted(files, key=lambda e: e[0])]


Pooled = dict[str, np.ndarray]             # view -> sorted, distinct fingerprints


def pool(files: Sequence[FileSketch]) -> Pooled:
    """Union of the file fingerprints of a project, per view."""
    return {v: np.unique(np.concatenate([getattr(f, v) for f in files])) if files else np.empty(0, np.uint64) for v in VIEWS}


def document(text: str, _tf=TextFingerprinter(3)) -> Pooled:
    """The two views of a document."""
    return {"shingles": np.unique(_tf.fingerprint(text).shingles), "anchors": text_anchors(text)}


@dataclass(frozen=True)
class OracleConfig:
    """Everything that determines a verdict apart from the registry; its digest is pinned in the contract."""
    k: int = 12
    w: int = 8
    raw_k: int = 5
    mu: float = 50.0
    alpha: float = 0.05
    floor: float = 0.05
    views: tuple = VIEWS
    background: str = ""               # digest of the background corpus
    calibration: str = ""              # digest of the calibration projects
    version: str = "outshine-oracle/2"

    def digest(self) -> bytes:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).digest()


Shares = dict[str, float]


class _Memo:
    """Remembers the values of a function for the works seen last (by identity)."""

    def __init__(self, fn, size: int = 256):
        self.fn, self.size, self.d = fn, size, {}

    def __call__(self, p: Pooled):
        e = self.d.get(id(p))
        if e is None:                                      # the stored reference keeps the identity unique
            if len(self.d) >= self.size:
                self.d.pop(next(iter(self.d)))
            e = self.d[id(p)] = (p, self.fn(p))
        return e[1]


class Background:
    """Public corpus outside the registry.  It fixes the fingerprint weights and the chance shares."""

    def __init__(self, projects: Sequence[Pooled], mu: float = 50.0):
        self.mu, self.views = mu, tuple(projects[0])
        self.index = {v: AnchorIndex([p[v] for p in projects], mu=mu) for v in self.views}
        # Weights that a background project would get if it were not part of the background itself:
        # ln(B / df) instead of ln((B + 1) / (df + 1)).
        self._loo = {}
        for v, ix in self.index.items():
            w = np.repeat(np.log(ix.n / ix.df), ix.df)
            self._loo[v] = (w, np.maximum(np.bincount(ix.own, weights=w, minlength=ix.n), 1e-9))
        self.chance = _Memo(self._chance)

    def _chance(self, p: Pooled) -> Shares:
        """Average share of an unrelated project's weight that p covers by accident."""
        out = {}
        for v, ix in self.index.items():
            (w, total), i = self._loo[v], ix.postings(p[v])
            out[v] = float((np.bincount(ix.own[i], weights=w[i], minlength=ix.n) / total).mean())
        return out

    def weight(self, view: str, fingerprints: np.ndarray) -> float:
        return float(self.index[view].lookup(fingerprints).sum()) if len(fingerprints) else 0.0

    def compare(self, projects: Sequence[Pooled]) -> dict[str, AnchorIndex]:
        return {v: AnchorIndex([p[v] for p in projects], mu=self.mu, reference=self.index[v]) for v in self.views}

    def pair(self, a: Pooled, b: Pooled) -> Shares:
        """Scores of two works."""
        q_a, q_b, out = self.chance(a), self.chance(b), {}
        for v in self.views:
            inter = self.weight(v, np.intersect1d(a[v], b[v], assume_unique=True))
            out[v] = float(corrected(inter, self.weight(v, a[v]), self.weight(v, b[v]), q_a[v], q_b[v], self.mu))
        return out

    def score_matrix(self, queries: Sequence[Pooled], registered: Sequence[Pooled]) -> dict[str, np.ndarray]:
        """Scores of every query against every registered work, per view."""
        ix = self.compare(registered)
        q_x = [self._chance(x) for x in registered]
        out = {v: np.zeros((len(queries), len(registered))) for v in self.views}
        for i, p in enumerate(queries):
            q_p = self._chance(p)
            for v in self.views:
                inter, w_p = ix[v].intersections(p[v])
                out[v][i] = corrected(inter, w_p, ix[v].total, q_p[v], np.array([c[v] for c in q_x]), self.mu)
        return out


def corrected(inter, w_p, w_x, q_p, q_x, mu):
    """Chance-corrected share of the lighter project that reappears in the heavier one."""
    light, q = np.minimum(w_p, w_x), np.where(np.asarray(w_p) <= w_x, q_x, q_p)
    return np.maximum(inter - q * light, 0.0) / ((1.0 - q) * light + mu)


class Calibration:
    """Independent projects whose maximum scores follow the growth of the registry."""

    def __init__(self, background: Background, projects: Sequence[Pooled], alpha: float = 0.05, floor: float = 0.05):
        self.background, self.alpha, self.floor, self.n = background, alpha, floor, len(projects)
        self.views = background.views
        self.index = background.compare(projects)          # fixed; new registrations are looked up in it
        q = [background._chance(p) for p in projects]
        self.q = {v: np.array([c[v] for c in q]) for v in self.views}
        self.maxima = {v: np.zeros(self.n) for v in self.views}
        self.fusion = None
        self.scores = _Memo(self._scores)

    def _scores(self, x: Pooled) -> dict[str, np.ndarray]:
        """Scores of all calibration projects against x (one lookup, because the score is symmetric)."""
        c, out = self.background.chance(x), {}
        for v in self.views:
            inter, w_x = self.index[v].intersections(x[v])
            out[v] = corrected(inter, self.index[v].total, w_x, self.q[v], c[v], self.background.mu)
        return out

    def register(self, new: Sequence[Pooled]) -> None:
        for x in new:
            for v, s in self._scores(x).items():
                np.maximum(self.maxima[v], s, out=self.maxima[v])
        self.fusion = RankFusion(self.maxima)

    def beyond(self, s: dict[str, np.ndarray]) -> np.ndarray:
        """Which of the given score vectors lie beyond the current decision boundary?"""
        big = np.max([s[v] for v in self.views], axis=0) >= self.floor
        return big if self.fusion is None else big & (self.fusion.p_value(s) <= self.alpha + 1e-12)

    def lifted(self, x: Pooled) -> np.ndarray:
        """Calibration projects that the registration of x would push over the boundary."""
        return np.flatnonzero(self.beyond(self.scores(x)) & ~self.beyond(self.maxima))

    def including(self, others: Sequence[Pooled]) -> Optional[RankFusion]:
        """The calibration as it would be if ``others`` were registered as well, except those that need a review."""
        if self.fusion is not None:
            others = [o for o in others if not len(self.lifted(o))]
        if not len(others):
            return self.fusion
        m = {v: x.copy() for v, x in self.maxima.items()}
        for o in others:
            for v, s in self.scores(o).items():
                np.maximum(m[v], s, out=m[v])
        return RankFusion(m)


@dataclass
class Match:
    project: Optional[int]             # position of the closest registered project, or None
    other: Optional[int]               # position of the closest work among ``others``, or None
    p_value: float                     # probability that an independent project scores this high
    scores: dict[str, float]           # per-view scores against the closest work

    @staticmethod
    def none() -> "Match":
        return Match(None, None, 1.0, {})


class ProjectIndex:
    """Registered projects of the oracle, searchable by pooled evidence.

    New projects go to a small segment that is merged into the main one from time to time, so that a
    registration does not rebuild the whole index."""

    def __init__(self, background: Background, calibration: Calibration, projects: Sequence[Pooled] = (),
                 merge_every: int = 16):
        self.background, self.calibration, self.merge_every = background, calibration, merge_every
        self.views = background.views
        self.projects = list(projects)
        self.q = [background._chance(p) for p in projects]
        if self.projects:
            calibration.register(self.projects)
        self._merge()

    def _merge(self) -> None:
        self.main, self.n_main, self.recent = self.background.compare(self.projects), len(self.projects), None

    def add(self, project: Pooled) -> int:
        self.q.append(self.background.chance(project))
        self.calibration.register([project])
        self.projects.append(project)
        if len(self.projects) - self.n_main >= self.merge_every:
            self._merge()
        else:
            self.recent = self.background.compare(self.projects[self.n_main:])
        return len(self.projects) - 1

    def scores(self, p: Pooled) -> dict[str, np.ndarray]:
        """Scores of p against all registered projects, per view."""
        q_p, out = self.background.chance(p), {}
        for v in self.views:
            part = [(self.main[v], self.q[: self.n_main])] + ([(self.recent[v], self.q[self.n_main:])] if self.recent else [])
            s = []
            for ix, q in part:
                inter, w_p = ix.intersections(p[v])
                s.append(corrected(inter, w_p, ix.total, q_p[v], np.array([c[v] for c in q]), self.background.mu))
            out[v] = np.concatenate(s)
        return out

    def evaluate(self, p: Pooled, others: Sequence[Pooled] = ()) -> Match:
        """One p-value for p against the registry and against ``others``, which are treated as if they were registered."""
        if not self.projects and not len(others):
            return Match.none()
        s = self.scores(p) if self.projects else {v: np.empty(0) for v in self.views}
        if len(others):
            extra = [self.background.pair(p, o) for o in others]
            s = {v: np.concatenate([s[v], [e[v] for e in extra]]) for v in self.views}
        fusion = self.calibration.including(others)
        # ties in the fused score are resolved by the mean score
        j = int(np.argmax(fusion(s) + 1e-6 * np.mean([s[v] for v in self.views], axis=0)))
        n = len(self.projects)
        return Match(j if j < n else None, None if j < n else j - n, float(fusion.p_value({v: s[v].max() for v in self.views})),
                     {v: float(s[v][j]) for v in self.views})

    def compare(self, a: Pooled, b: Pooled) -> Match:
        """The single comparison of a with b, calibrated by the scores of the calibration projects against b."""
        s = self.background.pair(a, b)
        return Match(None, 0, float(RankFusion(self.calibration.scores(b)).p_value(s)), s)

    def flagged(self, m: Match) -> bool:
        """Significant (p <= alpha) and substantial (some view shares at least ``floor``)."""
        return m.p_value <= self.calibration.alpha + 1e-12 and max(m.scores.values()) >= self.calibration.floor


def matching_files(a: Sequence[FileSketch], b: Sequence[FileSketch], min_tokens: int = 100) -> list[tuple[str, str, float]]:
    """Evidence for a human reviewer: files of a, their closest file of b and the shared share of fingerprints."""
    out = []
    ix = AnchorIndex([f.normalised for f in b], mu=5.0)
    exact = {f.digest: f.path for f in b if f.n_tokens >= min_tokens}
    for f in a:
        if f.digest in exact:
            out.append((f.path, exact[f.digest], 1.0))
        elif len(f.normalised):
            s = ix.scores(f.normalised)
            j = int(np.argmax(s))
            if s[j] > 0.2:
                out.append((f.path, b[j].path, float(s[j])))
    return sorted(out, key=lambda x: -x[2])
