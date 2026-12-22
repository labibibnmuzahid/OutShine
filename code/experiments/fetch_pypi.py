"""Download the PyPI corpora used by Experiments 6 and 7 (needs network access).

  top/      latest release of the most-downloaded packages, at most one package per
            code-hosting owner, so that packages are independent of one another;
  history/  the last release of every calendar year of long-lived pure-Python packages
            (natural edits made by real developers).

Every file is checked against the SHA-256 digest published by PyPI.  The chosen
versions are written to results/pypi_corpus.json so the corpus can be rebuilt.
Usage: python fetch_pypi.py [n_top] [n_history]
"""

from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import os
import re
import sys
import urllib.request

from common import DATA, save_json

OUT = os.path.join(DATA, "pypi")
TOP_LIST = "https://raw.githubusercontent.com/hugovk/top-pypi-packages/main/top-pypi-packages.min.json"
MAX_TOP, MAX_HIST = 8_000_000, 3_000_000


def get(url: str, tries: int = 3) -> bytes:
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "corpus-builder/1.0"}), timeout=60) as r:
                return r.read()
        except Exception:
            if i == tries - 1:
                raise
    raise RuntimeError(url)


def owner_of(info: dict) -> str | None:
    urls = [info.get("home_page") or ""] + list((info.get("project_urls") or {}).values())
    for u in urls:
        m = re.match(r"https?://(?:www\.)?(?:github|gitlab)\.com/([^/#?]+)/", (u or "") + "/")
        if m and m.group(1).lower() not in ("sponsors", "orgs", "apps"):
            return m.group(1).lower()
    return None


def pick(files: list[dict], limit: int, pure_only: bool = False) -> dict | None:
    def rank(f):
        n = f["filename"]
        if n.endswith("-none-any.whl"):
            return 0
        if n.endswith(".whl") and "manylinux" in n and "x86_64" in n:
            return 1
        if n.endswith(".tar.gz"):
            return 2
        return 9
    ok = sorted((f for f in files if rank(f) < (1 if pure_only else 9) or (pure_only and rank(f) == 2)), key=lambda f: (rank(f), -len(f["filename"])))
    ok = [f for f in ok if f["size"] <= limit and not f.get("yanked")]
    return ok[0] if ok else None


def fetch(f: dict, path: str) -> bool:
    if not os.path.exists(path):
        b = get(f["url"])
        if hashlib.sha256(b).hexdigest() != f["digests"]["sha256"]:
            return False
        with open(path, "wb") as fh:
            fh.write(b)
    return True


def main(n_top: int = 1500, n_hist: int = 60) -> None:
    os.makedirs(os.path.join(OUT, "top"), exist_ok=True)
    os.makedirs(os.path.join(OUT, "history"), exist_ok=True)
    rows = json.loads(get(TOP_LIST))["rows"]
    names = [r["project"] for r in rows]
    owners, top, hist = set(), [], []

    def meta(name):
        try:
            return json.loads(get(f"https://pypi.org/pypi/{name}/json"))
        except Exception:
            return None

    with cf.ThreadPoolExecutor(10) as ex:
        for start in range(0, len(names), 100):
            batch = names[start:start + 100]
            jobs = []
            for name, d in zip(batch, ex.map(meta, batch)):
                if not d:
                    continue
                own = owner_of(d["info"])
                if len(hist) < n_hist and own:
                    years = {}
                    for v, fs in d["releases"].items():
                        f = pick(fs, MAX_HIST, pure_only=True)
                        if f and re.fullmatch(r"\d+(\.\d+)*", v):
                            y = f["upload_time"][:4]
                            if y not in years or f["upload_time"] > years[y][1]["upload_time"]:
                                years[y] = (v, f)
                    if len(years) >= 7:
                        rec = {"name": name, "owner": own, "versions": []}
                        for y in sorted(years):
                            v, f = years[y]
                            p = os.path.join(OUT, "history", f"{name}__{y}__{f['filename']}")
                            jobs.append((f, p))
                            rec["versions"].append({"year": int(y), "version": v, "uploaded": f["upload_time"], "file": os.path.basename(p), "sha256": f["digests"]["sha256"]})
                        hist.append(rec)
                if len(top) < n_top and own and own not in owners:
                    f = pick(d["urls"], MAX_TOP)
                    if f:
                        owners.add(own)
                        p = os.path.join(OUT, "top", f["filename"])
                        jobs.append((f, p))
                        top.append({"rank": len(top), "name": name, "version": d["info"]["version"], "owner": own,
                                    "file": f["filename"], "size": f["size"], "sha256": f["digests"]["sha256"]})
            ok = list(ex.map(lambda j: _safe(j), jobs))
            print(f"scanned {start + len(batch)} names, top {len(top)}, history {len(hist)}, files ok {sum(ok)}/{len(ok)}", flush=True)
            if len(top) >= n_top and len(hist) >= n_hist:
                break
    save_json("pypi_corpus.json", {"source": TOP_LIST, "top": top, "history": hist})


def _safe(job) -> bool:
    try:
        return fetch(*job)
    except Exception:
        return False


if __name__ == "__main__":
    a = [int(x) for x in sys.argv[1:]]
    main(*a)
