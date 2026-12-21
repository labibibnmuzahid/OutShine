"""Mutation operators that synthesise plagiarised source code.

Operators follow the clone taxonomy of Roy, Cordy & Koschke (2009) and the
mutation/injection evaluation methodology of Roy & Cordy (2009):

  T0  exact copy                       (byte-identical)
  T1a comment/blank-line edits         (Type-1)
  T1b full re-layout via ast.unparse   (Type-1)
  T2a consistent identifier renaming   (Type-2)
  T2b renaming + literal changes       (Type-2)
  T3a statement insertion (~15 %)      (Type-3)
  T3b statement deletion  (~15 %)      (Type-3)
  T3c reordering of definitions        (Type-3)
  T3d heavy obfuscation (T2b+T3a+T3b+T3c, ~10 % each)
  P40 partial copy: 40 % of the original's definitions embedded in an
      unrelated host file
  P15 small excerpt: 15 % of the definitions embedded in a host file
  Pad padding: the whole (renamed) original hidden inside a host file
"""

from __future__ import annotations

import ast
import builtins
import keyword
import random
import re

_BUILTINS = set(dir(builtins)) | set(keyword.kwlist)
_WORDS = ("data value item count index total result buffer node entry state "
          "config record handler token parser worker cache key size flag temp "
          "manager helper source target output input element field").split()


def _fresh_name(rng: random.Random, used: set) -> str:
    while True:
        n = f"{rng.choice(_WORDS)}_{rng.choice(_WORDS)}{rng.randint(0, 99)}"
        if n not in used:
            used.add(n)
            return n


class _Collector(ast.NodeVisitor):
    def __init__(self):
        self.defined: set = set()
        self.imported: set = set()

    def visit_Import(self, node):
        for a in node.names:
            self.imported.add((a.asname or a.name).split(".")[0])

    def visit_ImportFrom(self, node):
        for a in node.names:
            self.imported.add(a.asname or a.name)

    def visit_FunctionDef(self, node):
        self.defined.add(node.name)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        self.defined.add(node.name)
        self.generic_visit(node)

    def visit_arg(self, node):
        self.defined.add(node.arg)

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Store):
            self.defined.add(node.id)


class _Renamer(ast.NodeTransformer):
    def __init__(self, mapping):
        self.m = mapping

    def _r(self, n):
        return self.m.get(n, n)

    def visit_Name(self, node):
        node.id = self._r(node.id)
        return node

    def visit_arg(self, node):
        node.arg = self._r(node.arg)
        return node

    def visit_FunctionDef(self, node):
        node.name = self._r(node.name)
        self.generic_visit(node)
        return node

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        node.name = self._r(node.name)
        self.generic_visit(node)
        return node

    def visit_Attribute(self, node):
        node.attr = self._r(node.attr)
        self.generic_visit(node)
        return node

    def visit_keyword(self, node):
        if node.arg:
            node.arg = self._r(node.arg)
        self.generic_visit(node)
        return node


class _LiteralChanger(ast.NodeTransformer):
    def __init__(self, rng):
        self.rng = rng

    def visit_Constant(self, node):
        v = node.value
        if isinstance(v, bool) or v is None:
            return node
        if isinstance(v, int):
            node.value = v + self.rng.randint(1, 9)
        elif isinstance(v, float):
            node.value = round(v * (1 + self.rng.uniform(0.05, 0.3)), 6)
        elif isinstance(v, str) and len(v) > 0:
            node.value = "".join(self.rng.choice("abcdefghijklmnopqrstuvwxyz ") for _ in range(len(v)))
        return node


def _bodies(tree):
    for node in ast.walk(tree):
        for attr in ("body", "orelse", "finalbody"):
            b = getattr(node, attr, None)
            if isinstance(b, list) and b and isinstance(b[0], ast.stmt):
                yield b
        if isinstance(node, ast.Try):
            for h in node.handlers:
                yield h.body


def _dummy_stmt(rng: random.Random, used: set) -> ast.stmt:
    n = _fresh_name(rng, used)
    templates = [
        f"{n} = {rng.randint(0, 1000)}",
        f"{n} = None",
        f"for _{n} in range(0):\n    pass",
        f"if {n} if False else False:\n    pass",
        f"{n} = [{rng.randint(0, 9)}, {rng.randint(0, 9)}]",
        f"assert True, '{n}'",
    ]
    return ast.parse(rng.choice(templates)).body[0]


def rename(tree: ast.AST, rng: random.Random) -> ast.AST:
    c = _Collector()
    c.visit(tree)
    targets = {n for n in c.defined
               if n not in _BUILTINS and n not in c.imported
               and not (n.startswith("__") and n.endswith("__")) and n != "self" and n != "cls"}
    used = set(targets)
    mapping = {n: _fresh_name(rng, used) for n in sorted(targets)}
    return _Renamer(mapping).visit(tree)


def insert_statements(tree: ast.AST, rng: random.Random, rate: float) -> ast.AST:
    used: set = set()
    for body in list(_bodies(tree)):
        i = 0
        while i < len(body):
            if rng.random() < rate:
                body.insert(i + 1, _dummy_stmt(rng, used))
                i += 1
            i += 1
    return tree


def delete_statements(tree: ast.AST, rng: random.Random, rate: float) -> ast.AST:
    simple = (ast.Expr, ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Return,
              ast.Assert, ast.Raise, ast.Pass, ast.Delete)
    for body in list(_bodies(tree)):
        keep = [s for s in body if not (isinstance(s, simple) and rng.random() < rate)]
        if not keep:
            keep = [ast.Pass()]
        body[:] = keep
    return tree


def reorder(tree: ast.Module, rng: random.Random) -> ast.Module:
    defs_idx = [i for i, s in enumerate(tree.body) if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    defs = [tree.body[i] for i in defs_idx]
    rng.shuffle(defs)
    for i, d in zip(defs_idx, defs):
        tree.body[i] = d
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            mi = [i for i, s in enumerate(node.body) if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef))]
            ms = [node.body[i] for i in mi]
            rng.shuffle(ms)
            for i, m in zip(mi, ms):
                node.body[i] = m
    return tree


_COMMENTS = ["# TODO: refactor", "# updated implementation", "# helper section",
             "# see documentation", "# optimised version", "# author notes", "# fixme"]


def _comment_edits_once(src: str, rng: random.Random) -> str:
    out = []
    prev_continues = False
    for line in src.splitlines():
        stripped = line.strip()
        if stripped.startswith("#") and rng.random() < 0.7:
            continue  # remove most existing full-line comments
        if stripped and not prev_continues and rng.random() < 0.10:
            indent = line[: len(line) - len(line.lstrip())]
            out.append(indent + rng.choice(_COMMENTS))
        out.append(line)
        if not stripped and not prev_continues and rng.random() < 0.3:
            out.append("")  # extra blank line
        prev_continues = line.rstrip().endswith("\\")
    return "\n".join(out) + "\n"


def comment_edits(src: str, rng: random.Random) -> str:
    """Type-1 edit that always yields syntactically valid code."""
    for _ in range(10):
        cand = _comment_edits_once(src, rng)
        try:
            ast.parse(cand)
            return cand
        except SyntaxError:
            continue
    return src.replace("\n\n", "\n\n\n", 3)  # minimal layout change as a fallback


def unparse(tree: ast.AST) -> str:
    return ast.unparse(ast.fix_missing_locations(tree)) + "\n"


def partial_copy(src: str, host_src: str, rng: random.Random, frac: float = 0.4) -> str:
    t = ast.parse(src)
    defs = [s for s in t.body if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    if not defs:
        defs = t.body
    k = max(1, int(round(frac * len(defs))))
    chosen = rng.sample(defs, k)
    h = ast.parse(host_src)
    pos = rng.randint(0, len(h.body))
    h.body[pos:pos] = chosen
    return unparse(h)


TRANSFORMS = ["T0_exact", "T1a_comments", "T1b_relayout", "T2a_rename", "T2b_rename_literals",
              "T3a_insert", "T3b_delete", "T3c_reorder", "T3d_heavy", "P_partial40",
              "P_partial15", "P_padding"]
NEEDS_HOST = {"P_partial40", "P_partial15", "P_padding"}


def apply(name: str, src: str, rng: random.Random, host_src: str | None = None) -> str:
    if name == "T0_exact":
        return src
    if name == "T1a_comments":
        return comment_edits(src, rng)
    if name == "T1b_relayout":
        return unparse(ast.parse(src))
    if name == "T2a_rename":
        return unparse(rename(ast.parse(src), rng))
    if name == "T2b_rename_literals":
        return unparse(_LiteralChanger(rng).visit(rename(ast.parse(src), rng)))
    if name == "T3a_insert":
        return unparse(insert_statements(ast.parse(src), rng, 0.15))
    if name == "T3b_delete":
        return unparse(delete_statements(ast.parse(src), rng, 0.15))
    if name == "T3c_reorder":
        return unparse(reorder(ast.parse(src), rng))
    if name == "T3d_heavy":
        t = rename(ast.parse(src), rng)
        t = _LiteralChanger(rng).visit(t)
        t = insert_statements(t, rng, 0.10)
        t = delete_statements(t, rng, 0.10)
        t = reorder(t, rng)
        return unparse(t)
    if name == "P_partial40":
        assert host_src is not None
        return partial_copy(src, host_src, rng, 0.4)
    if name == "P_partial15":
        assert host_src is not None
        return partial_copy(src, host_src, rng, 0.15)
    if name == "P_padding":
        # the stolen module is hidden inside a larger file padded with unrelated code
        assert host_src is not None
        h = ast.parse(host_src).body
        cut = len(h) // 2
        t = ast.parse(src)
        t.body = h[:cut] + rename(t, rng).body + h[cut:]
        return unparse(t)
    raise KeyError(name)


def strip_encoding_cookie(src: str) -> str:
    return re.sub(r"^#.*coding[:=].*\n", "", src, count=1)
