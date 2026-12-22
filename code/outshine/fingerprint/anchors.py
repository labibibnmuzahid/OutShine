"""Behaviour-bearing anchors: a view of a work that survives rewriting.

A plagiarist, or a language model working for one, can rename every local
identifier, restructure control flow and reword comments without changing what
a program does.  What it cannot change freely are the tokens through which the
program interacts with the outside world: the names of imported modules and of
attributes and functions it did not define, keyword arguments of external
calls, string constants (keys, formats, patterns, messages) and unusual
numbers.  The same holds for documents: a paraphrase keeps the names, numbers
and rare terms that carry the facts.

``code_anchors`` and ``text_anchors`` return the set of such anchors of a work
as 64-bit identifiers.  ``AnchorIndex`` weights every anchor by its inverse
document frequency in the registry, w(a) = ln((N + 1) / (df(a) + 1)), and
scores a query A against a registered set B with the weighted counterpart of
the regularised overlap coefficient,

    s(A, B) = W(A n B) / (min(W(A), W(B)) + mu),      W(S) = sum of w over S,

so that an anchor that occurs everywhere (``len``, ``append``) contributes
almost nothing and a few rare anchors are not enough for a high score.

Constants inside large literal tables (lists, sets, dictionaries with more than
``TABLE`` constants, e.g. HTML entities, time zones or error codes) are public
data that independent programs share; a table counts as one anchor.
"""

from __future__ import annotations

import ast
import re

import numpy as np

from .hashing import stable_token_id
from .text_fp import canonical_text

_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}|\d{2,}")
_TRIVIAL = {"0", "1", "2", "-1", "10", "100", "0.0", "1.0", "0.5"}
TABLE = 24


def _ids(tokens) -> np.ndarray:
    return np.unique(np.fromiter((stable_token_id(t) for t in tokens), dtype=np.uint64, count=-1)) if tokens else np.empty(0, np.uint64)


def _string_anchors(s: str, out: set) -> None:
    t = " ".join(s.split()).casefold()
    if not t:
        return
    if len(t) <= 40:
        out.add("s:" + t)
    for w in _WORD.findall(t):
        out.add("w:" + w)


def _python_anchors(src: str) -> set[str]:
    tree = ast.parse(src)
    out: set[str] = set()
    defined: set[str] = set()
    docs = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.List, ast.Tuple, ast.Set, ast.Dict)) and id(n) not in docs:
            c = [x for x in ast.walk(n) if isinstance(x, ast.Constant)]
            if len(c) > TABLE:
                out.add("table:" + "|".join(sorted({repr(x.value) for x in c})))
                docs.update(id(x) for x in ast.walk(n))
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined.add(n.name)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            a = n.args
            defined.update(x.arg for x in a.args + a.posonlyargs + a.kwonlyargs)
            defined.update(x.arg for x in (a.vararg, a.kwarg) if x)
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            defined.add(n.id)
        if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store):
            defined.add(n.attr)              # attributes set by the module itself can be renamed
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
            docs.add(id(n.value))            # docstrings and strings used as comments
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out.update("i:" + a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom):
            out.update(f"i:{n.module or ''}" for _ in (0,))
            out.update("n:" + a.name for a in n.names)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in defined:
            out.add("n:" + n.id)
        elif isinstance(n, ast.Attribute) and n.attr not in defined:
            out.add("n:" + n.attr)
        elif isinstance(n, ast.keyword) and n.arg and n.arg not in defined:
            out.add("k:" + n.arg)
        elif isinstance(n, ast.Constant) and id(n) not in docs:
            v = n.value
            if isinstance(v, str):
                _string_anchors(v, out)
            elif isinstance(v, bytes):
                _string_anchors(v.decode("latin-1"), out)
            elif isinstance(v, (int, float, complex)) and not isinstance(v, bool) and repr(v) not in _TRIVIAL:
                out.add("c:" + repr(v))
    return out


_JAVA_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
_JAVA_STR = re.compile(r'"((?:\\.|[^"\\])*)"')
_JAVA_NUM = re.compile(r"\b(0[xX][0-9a-fA-F]+|\d+(?:\.\d+)?)[lLfFdD]?\b")


def _c_like_anchors(src: str) -> set[str]:
    out: set[str] = set()
    t = _JAVA_COMMENT.sub(" ", src)
    for s in _JAVA_STR.findall(t):
        _string_anchors(s, out)
    t = _JAVA_STR.sub('""', t)
    declared = set(re.findall(r"\b(?:class|interface|enum)\s+(\w+)", t))
    declared |= set(re.findall(r"\b[\w<>\[\]]+\s+(\w+)\s*(?=[=;,)(])", t))
    out.update("n:" + x for x in re.findall(r"\.\s*([A-Za-z_]\w*)", t) if x not in declared)
    out.update("n:" + x for x in re.findall(r"\b([A-Z]\w+)\b", t) if x not in declared)
    out.update("c:" + x for x in _JAVA_NUM.findall(t) if x not in _TRIVIAL)
    return out


def code_anchors(src: str, language: str = "python") -> np.ndarray:
    if language == "python":
        try:
            return _ids(_python_anchors(src))
        except (SyntaxError, ValueError, RecursionError):
            pass
    return _ids(_c_like_anchors(src))


def text_anchors(text: str) -> np.ndarray:
    """All distinct words of at least three letters and all numbers; IDF weighting separates rare from common."""
    return _ids({"t:" + w for w in canonical_text(text).split() if len(w) > 2 or w.isdigit()})


class AnchorIndex:
    """Inverted index with IDF-weighted, regularised overlap scores."""

    def __init__(self, sets: list[np.ndarray], mu: float = 40.0, reference: "AnchorIndex | None" = None):
        """``reference`` supplies the document frequencies (used to compare a few pending works)."""
        self.mu, self.n = mu, len(sets)
        fps = np.concatenate(sets) if sets else np.empty(0, np.uint64)
        own = np.repeat(np.arange(self.n), np.array([len(s) for s in sets], dtype=int))
        order = np.argsort(fps, kind="stable")
        self.fps, self.own = fps[order], own[order]
        self.vocab, df = np.unique(self.fps, return_counts=True)
        self.df = df
        self.ref = reference
        self.idf = np.log((self.n + 1) / (df + 1.0)) if reference is None else reference.lookup(self.vocab)
        self.weight = np.repeat(self.idf, df)
        self.total = np.bincount(self.own, weights=self.weight, minlength=self.n)
        self.unseen = float(np.log(self.n + 1.0)) if reference is None else reference.unseen

    def lookup(self, q: np.ndarray) -> np.ndarray:
        """IDF weights of the given anchors; anchors that were never registered get the largest weight."""
        if self.ref is not None:
            return self.ref.lookup(q)
        i = np.minimum(np.searchsorted(self.vocab, q), max(len(self.vocab) - 1, 0))
        found = self.vocab[i] == q if len(self.vocab) else np.zeros(len(q), bool)
        return np.where(found, self.idf[i] if len(self.vocab) else 0.0, self.unseen)

    def scores(self, q: np.ndarray) -> np.ndarray:
        inter, w_q = self.intersections(q)
        return inter / (np.minimum(w_q, self.total) + self.mu)

    def postings(self, q: np.ndarray) -> np.ndarray:
        """Positions of all postings (anchor, set) whose anchor occurs in the sorted array q."""
        lo, hi = np.searchsorted(self.fps, q, "left"), np.searchsorted(self.fps, q, "right")
        cnt = hi - lo
        return np.repeat(lo, cnt) + np.arange(int(cnt.sum())) - np.repeat(np.cumsum(cnt) - cnt, cnt)

    def intersections(self, q: np.ndarray) -> tuple[np.ndarray, float]:
        """W(q n B) for every registered set B, and W(q)."""
        q = np.asarray(q, np.uint64)
        if len(q) > 1 and not (q[1:] > q[:-1]).all():
            q = np.unique(q)
        i = self.postings(q)
        return np.bincount(self.own[i], weights=self.weight[i], minlength=self.n), float(self.lookup(q).sum())
