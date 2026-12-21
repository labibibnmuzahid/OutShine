"""Artificial text obfuscation (PAN plagiarism-corpus style, Potthast et al. 2010)."""

from __future__ import annotations

import random
import re

from nltk.corpus import stopwords, wordnet as wn
from nltk.tokenize import sent_tokenize

_STOP = set(stopwords.words("english"))
_TOKEN = re.compile(r"\w+|[^\w\s]+|\s+")
_SYN_CACHE: dict[str, list[str]] = {}


def synonyms(word: str) -> list[str]:
    w = word.lower()
    if w in _SYN_CACHE:
        return _SYN_CACHE[w]
    out = []
    for s in wn.synsets(w)[:3]:
        for l in s.lemmas():
            n = l.name().replace("_", " ")
            if n.lower() != w and n.isascii():
                out.append(n)
    _SYN_CACHE[w] = sorted(set(out))
    return _SYN_CACHE[w]


def synonym_substitution(text: str, rng: random.Random, rate: float) -> str:
    toks = _TOKEN.findall(text)
    cand = [i for i, t in enumerate(toks)
            if t.isalpha() and len(t) > 3 and t.lower() not in _STOP and synonyms(t)]
    k = int(round(rate * sum(1 for t in toks if t.isalpha())))
    for i in rng.sample(cand, min(k, len(cand))):
        s = rng.choice(synonyms(toks[i]))
        toks[i] = s.capitalize() if toks[i][0].isupper() else s
    return "".join(toks)


def reformat(text: str, rng: random.Random) -> str:
    t = text.upper() if rng.random() < 0.5 else text.lower()
    t = re.sub(r"[,;:]", lambda m: rng.choice([",", ";", " -", ""]), t)
    t = re.sub(r"\s+", lambda m: rng.choice([" ", "  ", "\n", " \t "]), t)
    return t


def sentences(text: str) -> list[str]:
    return [s for s in sent_tokenize(" ".join(text.split())) if s.strip()]


def shuffle_sentences(text: str, rng: random.Random) -> str:
    s = sentences(text)
    rng.shuffle(s)
    return " ".join(s)


def insert_delete(text: str, rng: random.Random, rate: float, vocab: list[str]) -> str:
    ws = text.split()
    out = []
    for w in ws:
        if rng.random() < rate:
            continue
        out.append(w)
        if rng.random() < rate:
            out.append(rng.choice(vocab))
    return " ".join(out)


def partial(text: str, host: str, rng: random.Random, frac: float) -> str:
    s = sentences(text)
    k = max(1, int(round(frac * len(s))))
    start = rng.randint(0, max(0, len(s) - k))
    excerpt = s[start:start + k]  # a contiguous passage, as copied in practice
    h = sentences(host)
    pos = rng.randint(0, len(h))
    return " ".join(h[:pos] + excerpt + h[pos:])


TRANSFORMS = ["X0_exact", "X1_format", "X2_syn20", "X3_syn40", "X4_shuffle", "X5_insdel15",
              "X6_partial40", "X7_partial15", "X8_heavy"]
NEEDS_HOST = {"X6_partial40", "X7_partial15"}


def apply(name: str, text: str, rng: random.Random, vocab: list[str], host: str | None = None) -> str:
    if name == "X0_exact":
        return text
    if name == "X1_format":
        return reformat(text, rng)
    if name == "X2_syn20":
        return synonym_substitution(text, rng, 0.20)
    if name == "X3_syn40":
        return synonym_substitution(text, rng, 0.40)
    if name == "X4_shuffle":
        return shuffle_sentences(text, rng)
    if name == "X5_insdel15":
        return insert_delete(text, rng, 0.15, vocab)
    if name == "X6_partial40":
        return partial(text, host, rng, 0.40)
    if name == "X7_partial15":
        return partial(text, host, rng, 0.15)
    if name == "X8_heavy":
        t = synonym_substitution(text, rng, 0.30)
        t = shuffle_sentences(t, rng)
        return insert_delete(t, rng, 0.10, vocab)
    raise KeyError(name)
