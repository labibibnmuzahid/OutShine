"""Source-code fingerprinting: lexical normalisation + winnowing.

Pipeline (cf. MOSS [Schleimer et al., SIGMOD 2003] and Dolos):

1. Lexing.  Python files are tokenised with the standard ``tokenize``
   module; other languages use a regex lexer for C-like syntax, in which line
   breaks end statements only for languages where layout matters.
2. Normalisation.  Comments and layout are dropped; keywords and operators
   are kept; every identifier becomes ``V``, numeric literals ``N`` and
   string literals ``S``; block structure is kept as ``{`` / ``}`` / ``;``.
   The result is insensitive to Type-1 (layout/comment) and Type-2
   (renaming/literal) clone edits.
3. Two exact digests.  ``digest_raw`` = SHA-256 of the bytes;
   ``digest_canonical`` = SHA-256 of the normalised token stream.
4. Winnowing.  All k-grams of normalised tokens are hashed; in every
   window of ``w`` consecutive k-gram hashes the minimum (right-most on
   ties) is selected.  Any shared token run of length >= w + k - 1 yields
   at least one shared fingerprint, and runs shorter than k are ignored.
"""

from __future__ import annotations

import io
import keyword
import re
import token as tok
import tokenize
from dataclasses import dataclass

import numpy as np

from .hashing import kgram_hashes, sha256, stable_token_id

_GENERIC_KEYWORDS = set(keyword.kwlist) | {
    # C / C++ / Java / JavaScript / TypeScript / Solidity / Go keywords
    "auto", "break", "case", "catch", "char", "const", "continue", "default", "do",
    "double", "else", "enum", "extern", "float", "for", "goto", "if", "int", "long",
    "register", "return", "short", "signed", "sizeof", "static", "struct", "switch",
    "typedef", "union", "unsigned", "void", "volatile", "while", "class", "public",
    "private", "protected", "new", "delete", "this", "throw", "try", "virtual",
    "namespace", "template", "typename", "using", "boolean", "byte", "extends",
    "final", "implements", "import", "instanceof", "interface", "native", "package",
    "super", "synchronized", "throws", "transient", "function", "var", "let", "of",
    "typeof", "yield", "async", "await", "export", "contract", "mapping", "modifier",
    "event", "emit", "require", "revert", "payable", "view", "pure", "external",
    "internal", "memory", "storage", "calldata", "returns", "pragma", "func", "go",
    "chan", "defer", "select", "struct", "type", "map", "range", "fallthrough",
}

_GENERIC_TOKEN_RE = re.compile(
    r"""
    (?P<comment>//[^\n]*|/\*.*?\*/|\#[^\n]*)              |
    (?P<string>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`[^`]*`) |
    (?P<number>0[xX][0-9a-fA-F_]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?) |
    (?P<name>[A-Za-z_$][A-Za-z0-9_$]*)                     |
    (?P<op>>>>=|<<=|>>=|\*\*=|===|!==|\.\.\.|->|=>|::|\+\+|--|&&|\|\||[-+*/%&|^!=<>]=?|[{}()\[\];,.:?~@]) |
    (?P<newline>\n)
    """,
    re.VERBOSE | re.DOTALL,
)


def _python_tokens(src: str) -> list[str]:
    out: list[str] = []
    gen = tokenize.generate_tokens(io.StringIO(src).readline)
    string_types = {tok.STRING}
    for name in ("FSTRING_START", "FSTRING_MIDDLE", "FSTRING_END",
                 "TSTRING_START", "TSTRING_MIDDLE", "TSTRING_END"):
        if hasattr(tok, name):
            string_types.add(getattr(tok, name))
    in_fstring = 0
    line: list[str] = []  # tokens of the current logical line
    for t in gen:
        tt = t.type
        if tt in (tok.COMMENT, tok.NL, tok.ENCODING, tok.ENDMARKER):
            continue
        if hasattr(tok, "FSTRING_START") and tt == tok.FSTRING_START:
            in_fstring += 1
            line.append("S")
            continue
        if hasattr(tok, "FSTRING_END") and tt == tok.FSTRING_END:
            in_fstring -= 1
            continue
        if in_fstring:
            continue  # collapse the whole f-string into one 'S'
        if tt in string_types:
            line.append("S")
        elif tt == tok.NUMBER:
            line.append("N")
        elif tt == tok.NAME:
            line.append(t.string if keyword.iskeyword(t.string) else "V")
        elif tt == tok.NEWLINE:
            # a statement made only of string literals is a docstring or a
            # string used as a comment: drop it like a comment
            if line and not all(x == "S" for x in line):
                out.extend(line)
                out.append(";")
            line = []
        elif tt in (tok.INDENT, tok.DEDENT):
            out.extend(line)
            line = []
            out.append("{" if tt == tok.INDENT else "}")
        elif tt == tok.OP:
            line.append(t.string)
    out.extend(line)
    return out


# C-like languages in which layout carries no meaning; '#' does not start a comment in Java or C#
_LAYOUT_FREE = {"java", "c", "cpp", "csharp", "solidity"}
_HASH_IS_CODE = {"java", "csharp", "solidity"}


def _generic_tokens(src: str, language: str = "generic") -> list[str]:
    out: list[str] = []
    layout_free = language in _LAYOUT_FREE
    if language in _HASH_IS_CODE:
        src = src.replace("#", " ")
    for m in _GENERIC_TOKEN_RE.finditer(src):
        kind = m.lastgroup
        if kind == "comment":
            continue
        if kind == "string":
            out.append("S")
        elif kind == "number":
            out.append("N")
        elif kind == "name":
            w = m.group()
            out.append(w if w in _GENERIC_KEYWORDS else "V")
        elif kind == "newline":
            # statements end at a line break in languages such as Go or JavaScript, but breaking
            # lines differently must not change the token stream of a layout-free language
            if not layout_free and out and out[-1] != ";":
                out.append(";")
        else:
            out.append(m.group())
    return out


def normalise(src: str, language: str = "python") -> list[str]:
    """Return the normalised token stream of a source file."""
    if language == "python":
        try:
            return _python_tokens(src)
        except (tokenize.TokenError, IndentationError, SyntaxError):
            pass
    return _generic_tokens(src, language)


@dataclass
class CodeFingerprint:
    digest_raw: bytes
    digest_canonical: bytes
    fingerprints: np.ndarray  # unique uint64 winnowed fingerprints
    n_tokens: int


class CodeFingerprinter:
    """Winnowing fingerprinter for source code."""

    def __init__(self, k: int = 12, w: int = 8, language: str = "python"):
        if k < 1 or w < 1:
            raise ValueError("k and w must be positive")
        self.k, self.w, self.language = k, w, language
        self._vocab: dict[str, int] = {}

    def _ids(self, tokens: list[str]) -> np.ndarray:
        ids = np.empty(len(tokens), dtype=np.uint64)
        vocab = self._vocab
        for i, t in enumerate(tokens):
            v = vocab.get(t)
            if v is None:
                v = vocab[t] = stable_token_id(t)
            ids[i] = v
        return ids

    @staticmethod
    def winnow(hashes: np.ndarray, w: int) -> np.ndarray:
        """Winnowing selection (right-most minimum in each window)."""
        n = hashes.shape[0]
        if n == 0:
            return hashes
        if n <= w:
            return np.unique(hashes[[int(np.argmin(hashes[::-1]) * -1 + n - 1)]])
        win = np.lib.stride_tricks.sliding_window_view(hashes, w)
        # right-most minimum: argmin on the reversed window
        rev_idx = np.argmin(win[:, ::-1], axis=1)
        pos = np.arange(win.shape[0]) + (w - 1 - rev_idx)
        pos = np.unique(pos)  # consecutive windows often select the same position
        return np.unique(hashes[pos])

    def fingerprint(self, src: str | bytes) -> CodeFingerprint:
        raw = src if isinstance(src, bytes) else src.encode("utf-8")
        text = raw.decode("utf-8", errors="replace")
        toks = normalise(text, self.language)
        canonical = " ".join(toks).encode("utf-8")
        hashes = kgram_hashes(self._ids(toks), self.k)
        fps = self.winnow(hashes, self.w)
        return CodeFingerprint(sha256(raw), sha256(canonical), fps, len(toks))
