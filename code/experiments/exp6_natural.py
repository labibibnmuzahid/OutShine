"""Experiment 6b - copies and edits made by real developers.

(a) Vendored copies.  Python packages often ship copies of other packages in a
    directory such as ``_vendor``.  Every such copy whose original is in the
    corpus is submitted to a registry that contains the original (usually in a
    newer version) and hundreds of unrelated packages.
(b) Natural evolution.  For long-lived packages the first available yearly
    release is registered, and the last release of every later year is
    submitted: how long does a developed copy remain recognisable?

Hash-only registration is the baseline: the share of files whose SHA-256
digest is unchanged.
"""

from __future__ import annotations

import os
import pickle
import time

import numpy as np

from common import DATA, env_info, save_json
from exp6_scale import independent, load, rate
from outshine.oracle import Background, Calibration, ProjectIndex, pool

ALPHAS = (0.05, 0.02)
# directory names that coincide with an unrelated PyPI project (checked by hand):
# bleach/_vendor/parse.py is a copy of CPython's urllib.parse, not of the package "parse"
NOT_A_COPY = {("bleach", "parse")}


def main():
    t0 = time.time()
    d, bg, reg, cal, test, small = load()
    hist = pickle.load(open(os.path.join(DATA, "pypi", "history.pkl"), "rb"))
    hist = {n: sorted(v, key=lambda x: x[0]) for n, v in hist.items()}
    hist = {n: [(y, f) for y, f in v if sum(x.n_tokens for x in f) >= 500] for n, v in hist.items()}
    hist = {n: v for n, v in hist.items() if len(v) >= 5}
    owner = {}
    for n, v in d.items():
        for x in v["import_names"]:
            owner.setdefault(x.replace("-", "_"), n)
    # vendored copies whose original is in the corpus
    pairs = []
    for host, v in d.items():
        for child, files in v["vendored"].items():
            o = owner.get(child.replace("-", "_"))
            if (host, child) in NOT_A_COPY:
                continue
            if o and o != host and files and d[o]["own"] and sum(f.n_tokens for f in files) >= 500:
                pairs.append((host, child, o, files))
    originals = sorted({p[2] for p in pairs})
    base = [n for n in reg if n not in hist and n not in originals]
    B = Background([pool(d[n]["own"]) for n in bg if n not in hist and n not in originals])
    projects = [(n, pool(d[n]["own"])) for n in base + [o for o in originals if o not in hist]]
    projects += [(n, pool(v[0][1])) for n, v in hist.items()]                       # first release of each long-lived package
    names = [n for n, _ in projects]
    cal_i = [n for n in independent(d, cal, base + originals) if n not in hist and n not in originals]
    cb = Calibration(B, [pool(d[n]["own"]) for n in cal_i], alpha=ALPHAS[0])
    index = ProjectIndex(B, cb, [p for _, p in projects])
    print(f"registry {len(names)} projects, calibration {len(cal_i)}, {len(pairs)} vendored copies of {len(originals)} packages, "
          f"{len(hist)} histories  [{time.time() - t0:.0f} s]", flush=True)

    vend = []
    for host, child, o, files in pairs:
        m = index.evaluate(pool(files))
        target = names.index(o)
        same = {f.digest for f in (d[o]["own"] if o not in hist else hist[o][0][1])}
        vend.append({"host": host, "copy": child, "original": o, "files": len(files), "matched": names[m.project], "attributed": m.project == target,
                     "scores": m.scores, "p_value": m.p_value, **{f"flagged@{a}": bool(m.p_value <= a and max(m.scores.values()) >= cb.floor) for a in ALPHAS},
                     "identical_files": float(np.mean([f.digest in same for f in files]))})
    for a in ALPHAS:
        print(f"vendored copies, alpha {a}: flagged {rate([v[f'flagged@{a}'] for v in vend])}, attributed {rate([v[f'flagged@{a}'] and v['attributed'] for v in vend])}")
    print("  hash-only: copies with any identical file", rate([v["identical_files"] > 0 for v in vend]), "all files identical", rate([v["identical_files"] == 1 for v in vend]), flush=True)
    for v in vend:
        if not v["flagged@0.05"] or not v["attributed"]:
            print("  missed:", {k: v[k] for k in ("host", "copy", "original", "matched", "files")}, {k: round(x, 2) for k, x in v["scores"].items()})

    evo = []
    for n, v in hist.items():
        y0, first = v[0]
        same = {f.digest for f in first}
        for y, files in v[1:]:
            m = index.evaluate(pool(files))
            evo.append({"package": n, "years": y - y0, "matched": names[m.project], "attributed": names[m.project] == n, "scores": m.scores,
                        "p_value": m.p_value, **{f"flagged@{a}": bool(m.p_value <= a and max(m.scores.values()) >= cb.floor and names[m.project] == n) for a in ALPHAS},
                        "identical_files": float(np.mean([f.digest in same for f in files]))})
    by = []
    for lo, hi in ((1, 1), (2, 2), (3, 4), (5, 6), (7, 8), (9, 12)):
        xs = [e for e in evo if lo <= e["years"] <= hi]
        if xs:
            by.append({"years": [lo, hi], "n": len(xs), **{f"flagged@{a}": rate([e[f"flagged@{a}"] for e in xs]) for a in ALPHAS},
                       "identical_files_mean": float(np.mean([e["identical_files"] for e in xs])),
                       "any_identical_file": rate([e["identical_files"] > 0 for e in xs]),
                       "normalised_median": float(np.median([e["scores"]["normalised"] if e["attributed"] else 0.0 for e in xs]))})
            print(by[-1], flush=True)
    save_json("exp6_natural.json", {"env": env_info(), "config": {"registry": len(names), "calibration": len(cal_i), "histories": len(hist)},
              "vendored": vend, "evolution": evo, "evolution_by_age": by, "runtime_s": time.time() - t0})


if __name__ == "__main__":
    main()
