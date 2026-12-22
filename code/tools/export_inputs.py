"""Write the inputs of JPlag and Dolos: the queries of Experiment 1a, the programs of IR-Plag and the
modules rewritten by a language model, one directory per set.

    python tools/export_inputs.py WORKDIR
"""

from __future__ import annotations

import glob
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "experiments"))
from common import DATA  # noqa: E402


def put(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def code(work: str) -> None:
    from exp1_code import build
    reg, indep, queries, *_ = build()
    for i, (_, s) in enumerate(reg):
        put(f"{work}/codeq/reg/r{i:04d}.py", s)
    for i, (_, s) in enumerate(indep):
        put(f"{work}/codeq/neg_b/{i // 100}/neg/n{i:04d}.py", s)      # batches keep the tools' memory use low
    for oi, t, s, _ in queries:
        put(f"{work}/codeq/{t}/q{oi:04d}.py", s)


def irplag(work: str) -> None:
    for case in sorted(glob.glob(os.path.join(DATA, "irplag", "x", "IR-Plag-Dataset", "case-*"))):
        out = os.path.join(work, "irplag", os.path.basename(case))
        for sub in ("new", "old"):
            os.makedirs(os.path.join(out, sub), exist_ok=True)
        (orig,) = glob.glob(os.path.join(case, "original", "**", "*.java"), recursive=True)
        shutil.copy(orig, os.path.join(out, "old", "orig.java"))
        for f in glob.glob(os.path.join(case, "plagiarized", "*", "**", "*.java"), recursive=True):
            level, number = os.path.relpath(f, os.path.join(case, "plagiarized")).split(os.sep)[:2]
            shutil.copy(f, os.path.join(out, "new", f"{level}_{number}_{os.path.basename(f)}"))
        for f in glob.glob(os.path.join(case, "non-plagiarized", "**", "*.java"), recursive=True):
            number = os.path.relpath(f, os.path.join(case, "non-plagiarized")).split(os.sep)[0]
            shutil.copy(f, os.path.join(out, "new", f"N_{number}_{os.path.basename(f)}"))


def rewritten(work: str) -> None:
    for meta in glob.glob(os.path.join(DATA, "llm", "*", "code", "*.json")):
        r = json.load(open(meta))
        if r["valid"]:
            model = os.path.basename(os.path.dirname(os.path.dirname(meta)))
            os.makedirs(os.path.join(work, "llm_tools", model), exist_ok=True)
            shutil.copy(meta[:-5], os.path.join(work, "llm_tools", model, "q" + r["key"][1:] + ".py"))


if __name__ == "__main__":
    w = os.path.abspath(sys.argv[1])
    for part in sys.argv[2:] or ("code", "irplag", "rewritten"):
        {"code": code, "irplag": irplag, "rewritten": rewritten}[part](w)
    print("inputs written to", w)
