"""Turn the downloaded PyPI archives into sketches (used by Experiment 6).

For every package the Python files outside test directories are read from the
wheel or source archive without executing or unpacking anything to disk.  Files
below a vendoring directory (``_vendor``, ``vendor``, ``third_party``, ...)
are kept apart: they are copies of other projects, declared by their location,
and serve as naturally occurring positives.  Output: data/pypi/sketches.pkl.
"""

from __future__ import annotations

import ast
import io
import os
import pickle
import re
import sys
import tarfile
import tokenize
import warnings
import zipfile
from concurrent.futures import ProcessPoolExecutor

from common import DATA, RESULTS

import json  # noqa: E402

import numpy as np  # noqa: E402

from outshine.fingerprint.hashing import kgram_hashes, stable_token_id  # noqa: E402
from outshine.oracle.engine import Sketcher  # noqa: E402

warnings.filterwarnings("ignore")
VENDOR = {"_vendor", "vendor", "_vendored", "vendored", "third_party", "thirdparty", "_third_party", "externals", "extern",
          "_extern", "_externals", "vendored_packages", "_vendored_packages", "3rdparty", "external", "_external"}
SKIP = re.compile(r"(^|/)(tests?|testing|examples?|docs?|benchmarks?|samples?|node_modules)(/|$)|(^|/)(test_[^/]*|[^/]*_test|conftest)\.py$", re.I)
MIN_LINES, MAX_LINES, MAX_FILES = 20, 5000, 400


def archive_files(path: str):
    """Yield (relative path, bytes) of the .py files in a wheel or sdist."""
    if path.endswith((".whl", ".zip")):
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                if i.filename.endswith(".py") and i.file_size < 2_000_000 and ".data/" not in i.filename:
                    yield i.filename, z.read(i)
    else:
        with tarfile.open(path) as t:
            for m in t:
                if m.isfile() and m.name.endswith(".py") and m.size < 2_000_000:
                    yield m.name.split("/", 1)[-1], t.extractfile(m).read()


def eligible(b: bytes) -> str | None:
    try:
        s = b.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not MIN_LINES <= s.count("\n") <= MAX_LINES:
        return None
    try:
        ast.parse(s)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    return s


def split_vendored(files: dict[str, str]):
    """Separate the files of the package itself from copies below a vendoring directory."""
    own, vend = {}, {}
    for p, s in files.items():
        parts = p.split("/")
        i = next((k for k, x in enumerate(parts[:-1]) if x.lower() in VENDOR), None)
        if i is None:
            own[p] = s
        else:
            name = parts[i + 1]
            name = name[:-3] if name.endswith(".py") else name
            vend.setdefault(name.lower(), {})["/".join(parts[i + 1:])] = s
    return own, vend


def verbatim_windows(src: str, n: int = 20) -> np.ndarray:
    """Hashes of all windows of n consecutive logical lines of code (comments, docstrings and layout removed).

    A window shared by two projects is direct evidence that code was copied; it is used only to decide
    which "independent" packages really are independent, never by the detector itself."""
    lines, cur = [], []
    try:
        for t in tokenize.generate_tokens(io.StringIO(src).readline):
            if t.type in (tokenize.COMMENT, tokenize.NL, tokenize.INDENT, tokenize.DEDENT):
                continue
            if t.type in (tokenize.NEWLINE, tokenize.ENDMARKER):
                if cur and not (len(cur) == 1 and cur[0][:1] in "\"'rbuRBU" and cur[0][-1:] in "\"'"):
                    lines.append(" ".join(cur))
                cur = []
            else:
                cur.append(t.string)
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return np.empty(0, np.uint64)
    if len(lines) < n:
        return np.empty(0, np.uint64)
    return np.unique(kgram_hashes(np.array([stable_token_id(x) for x in lines], np.uint64), n))


def process(args):
    path, name = args
    sk = Sketcher()
    files = {}
    try:
        for p, b in archive_files(path):
            if SKIP.search(p):
                continue
            s = eligible(b)
            if s is not None:
                files[p] = s
    except Exception as e:
        return name, None, None, repr(e)[:100]
    own, vend = split_vendored(files)
    if len(own) > MAX_FILES:                                # keep the largest packages tractable
        own = dict(sorted(own.items())[:: max(1, len(own) // MAX_FILES + 1)])
    tops = sorted({p.split("/")[0].removesuffix(".py").lower() for p in files})
    verb = [verbatim_windows(s) for s in own.values()]
    verb = np.unique(np.concatenate(verb)) if verb else np.empty(0, np.uint64)
    return (name, sk.project((p, s) for p, s in own.items()), {k: sk.project((p, s) for p, s in v.items()) for k, v in vend.items()},
            (tops, verb))


def history(workers: int = 1):
    """Sketches of the yearly releases: data/pypi/history.pkl maps a package to [(year, sketches), ...]."""
    c = json.load(open(os.path.join(RESULTS, "pypi_corpus.json")))
    jobs = [(os.path.join(DATA, "pypi", "history", v["file"]), f"{h['name']}@{v['year']}") for h in c["history"] for v in h["versions"]]
    out = {}
    with ProcessPoolExecutor(workers) as ex:
        for name, own, _, info in ex.map(process, jobs, chunksize=4):
            if own is None:
                print("skipped", name, info)
                continue
            pkg, year = name.split("@")
            out.setdefault(pkg, []).append((int(year), own))
    with open(os.path.join(DATA, "pypi", "history.pkl"), "wb") as f:
        pickle.dump(out, f, protocol=5)
    print(len(out), "packages,", sum(len(v) for v in out.values()), "releases")


def main(workers: int = 1):
    c = json.load(open(os.path.join(RESULTS, "pypi_corpus.json")))
    jobs = [(os.path.join(DATA, "pypi", "top", r["file"]), r["name"]) for r in c["top"]]
    out, n = {}, 0
    with ProcessPoolExecutor(workers) as ex:
        for name, own, vend, tops in ex.map(process, jobs, chunksize=8):
            n += 1
            if own is None:
                print("skipped", name, tops)
                continue
            out[name] = {"own": own, "vendored": vend, "import_names": tops[0], "verbatim": tops[1]}
            if n % 250 == 0:
                print(n, "archives,", sum(len(v["own"]) for v in out.values()), "files", flush=True)
    with open(os.path.join(DATA, "pypi", "sketches.pkl"), "wb") as f:
        pickle.dump(out, f, protocol=5)
    own = [len(v["own"]) for v in out.values()]
    print(f"{len(out)} packages, {sum(own)} files, {sum(x >= 3 for x in own)} packages with at least 3 files, "
          f"{sum(len(v['vendored']) for v in out.values())} vendored copies")


if __name__ == "__main__":
    w = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    main(w)
    history(w)
