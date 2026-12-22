"""Experiment 6 - what happens when the registry grows, on real software.

Corpus: the latest release of the most-downloaded PyPI packages, one package
per repository owner (fetch_pypi.py, pypi_corpus.py).  Packages are split at
random into

  background   fingerprint weights (pinned; a score never depends on later registrations),
  registry     registered one after another,
  calibration  packages that set the thresholds,
  test         packages that measure the false-positive rate.

A calibration or test package counts as independent only if it shares no window
of 20 consecutive identical lines of code with any registered package; the
others contain verifiably copied code and serve as naturally occurring positives.

(a) False-positive rate against registry size, with thresholds calibrated once
    and with thresholds that follow the registry.
(b) Detection of transformed copies: files thresholded one by one and then
    aggregated ("file rule") against evidence pooled per project ("pooled").
    Both also as averages over random divisions of the independent packages
    into calibration and test packages.
(c) Naturally occurring reuse, vendored copies, and yearly releases of
    long-lived packages compared with the first registered release.

WORKERS (environment variable) sets the number of processes for the averages.
"""

from __future__ import annotations

import json
import multiprocessing
import os
import pickle
import random
import time
import warnings
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np

warnings.filterwarnings("ignore")
import code_transforms as ct  # noqa: E402
from common import ALPHA, DATA, FLOOR, RESULTS, SEED, env_info, save_json, wilson_ci  # noqa: E402
from pypi_corpus import SKIP, archive_files, eligible, split_vendored  # noqa: E402
from outshine.fingerprint.anchors import AnchorIndex  # noqa: E402
from outshine.fingerprint.index import InvertedIndex  # noqa: E402
from outshine.oracle.calibration import RankFusion, conformal_threshold  # noqa: E402
from outshine.oracle.engine import VIEWS, Background, Sketcher, corrected, pool  # noqa: E402

N_BACKGROUND, N_REGISTRY, N_CAL = 150, 400, 300
SIZES = (25, 50, 100, 200, 400)
N_SOURCES = 25                                  # attacked packages, registered first
ALPHAS = (0.05, 0.02, 0.01)
DIVISIONS, FILE_DIVISIONS = 1000, 20            # random divisions for the averages (the file rule is slow)
SK = Sketcher()
ATTACKS = (("re-layout (T1b)", "T1b_relayout", 1.0, False), ("renaming (T2a)", "T2a_rename", 1.0, False),
           ("heavy edits (T3d)", "T3d_heavy", 1.0, False), ("whole copy in a host", "T2a_rename", 1.0, True),
           ("40% copied into a host", "T2a_rename", 0.4, True))


def load():
    d = pickle.load(open(os.path.join(DATA, "pypi", "sketches.pkl"), "rb"))
    ok = [n for n, v in d.items() if len(v["own"]) >= 3 and sum(f.n_tokens for f in v["own"]) >= 1000]
    random.Random(SEED + 6).shuffle(ok)
    a, b, c = N_BACKGROUND, N_BACKGROUND + N_REGISTRY, N_BACKGROUND + N_REGISTRY + N_CAL
    bg, reg, cal, test = ok[:a], ok[a:b], ok[b:c], ok[c:]
    small = [n for n in reg if 3 <= len(d[n]["own"]) <= 40][:N_SOURCES]
    return d, bg, small + [n for n in reg if n not in set(small)], cal, test, small


def independent(d, names, others):
    """The packages that share no window of 20 identical lines of code with any other package in ``others``."""
    others = list(others)
    pos = {n: i for i, n in enumerate(others)}
    vix = InvertedIndex([d[n]["verbatim"] for n in others])
    out = []
    for n in names:
        s = vix.intersections(np.unique(d[n]["verbatim"]))
        if n in pos:
            s[pos[n]] = 0
        if s.max() == 0:
            out.append(n)
    return out


def read_package(entry):
    files = {}
    for p, b in archive_files(os.path.join(DATA, "pypi", "top", entry["file"])):
        if not SKIP.search(p):
            s = eligible(b)
            if s is not None:
                files[p] = s
    return split_vendored(files)


def transform_project(files, name, rng):
    out = {}
    for p, s in files.items():
        try:
            out[p] = ct.apply(name, ct.strip_encoding_cookie(s), rng)
        except Exception:                       # the operator does not apply to this file
            out[p] = s
    return out


def attacked(entry_of, sources, hosts):
    cache = os.path.join(DATA, "pypi", "attacks.pkl")
    key = (tuple(sources), ATTACKS)
    if os.path.exists(cache):
        k, v = pickle.load(open(cache, "rb"))
        if k == key:
            return v
    rng = random.Random(SEED + 61)
    res = {a[0]: {} for a in ATTACKS}
    for i, n in enumerate(sources):
        files, _ = read_package(entry_of[n])
        for kind, t, share, hide in ATTACKS:
            keep = files if share == 1.0 else {p: files[p] for p in rng.sample(sorted(files), max(1, round(share * len(files))))}
            sk = SK.project((f"borrowed/{p}" if hide else p, s) for p, s in transform_project(keep, t, rng).items())
            res[kind][n] = sk + (list(hosts[i]) if hide else [])
    pickle.dump((key, res), open(cache, "wb"), protocol=5)
    return res


# ------------------------------------------------------------------ baseline: files first, then coverage
class FileRule:
    """Two-stage rule: a file counts if its fused score passes a file-level threshold (1 % FPR); a project is
    flagged if matched files make up a calibrated share of either project."""

    def __init__(self, projects, bg_files):
        files = [f for p in projects for f in p]
        self.owner = np.repeat(np.arange(len(projects)), [len(p) for p in projects])
        self.n_p = len(projects)
        self.tokens = np.array([max(1, f.n_tokens) for f in files], float)
        self.ptok = np.bincount(self.owner, weights=self.tokens, minlength=self.n_p)
        self.starts = np.concatenate([[0], np.cumsum(np.bincount(self.owner, minlength=self.n_p))[:-1]])
        ref = {v: AnchorIndex([getattr(f, v) for f in bg_files], mu=40.0) for v in VIEWS}
        self.ix = {v: AnchorIndex([getattr(f, v) for f in files], mu=40.0, reference=ref[v]) for v in VIEWS}
        self.exact = defaultdict(list)
        for i, f in enumerate(files):
            if f.n_tokens >= 100:
                self.exact[f.digest].append(i)
                self.exact[f.canonical].append(i)

    def score(self, files, floor):
        top = {v: np.zeros((len(files), self.n_p), np.float32) for v in VIEWS}
        exact = np.zeros((len(files), self.n_p), bool)
        fi, fj, fs, fe = [], [], [], []
        for i, f in enumerate(files):
            s = {v: self.ix[v].scores(getattr(f, v)) for v in VIEWS}
            ex = np.zeros(len(self.owner), bool)
            if f.n_tokens >= 100:
                for dg in (f.digest, f.canonical):
                    ex[self.exact.get(dg, [])] = True
            keep = ex.copy()
            for v in VIEWS:
                top[v][i] = np.maximum.reduceat(s[v], self.starts)
                keep |= s[v] >= floor[v]
            exact[i] = np.logical_or.reduceat(ex, self.starts)
            j = np.flatnonzero(keep)
            fi.append(np.full(len(j), i)); fj.append(j); fe.append(ex[j]); fs.append(np.array([s[v][j] for v in VIEWS], np.float32))
        return {"top": top, "exact": exact, "fi": np.concatenate(fi), "fj": np.concatenate(fj), "fs": np.concatenate(fs, axis=1),
                "fe": np.concatenate(fe), "tokens": np.array([max(1, f.n_tokens) for f in files], float)}

    def calibrate(self, cal, n, alpha):
        col = {v: np.concatenate([s["top"][v][:, :n].max(axis=1) for s in cal]) for v in VIEWS}
        ex = np.concatenate([s["exact"][:, :n].any(axis=1) for s in cal])
        fusion = RankFusion({v: col[v][~ex] for v in VIEWS})
        c = {"fusion": fusion, "tau": conformal_threshold(fusion({v: col[v][~ex] for v in VIEWS}), 0.01)}
        cov = np.array([self.coverage(s, n, c) for s in cal])
        c["out"], c["inn"] = (conformal_threshold(cov[:, k], alpha / 2) for k in (0, 1))
        return c

    def coverage(self, s, n, c):
        r = c["fusion"]({v: s["fs"][k] for k, v in enumerate(VIEWS)})
        m = (s["fe"] | (r >= c["tau"])) & (self.owner[s["fj"]] < n)
        key = np.unique(s["fi"][m].astype(np.int64) * self.n_p + self.owner[s["fj"][m]])
        out = np.bincount(key % self.n_p, weights=s["tokens"][key // self.n_p], minlength=self.n_p) / s["tokens"].sum()
        g = np.unique(s["fj"][m])
        inn = np.bincount(self.owner[g], weights=self.tokens[g], minlength=self.n_p) / np.maximum(self.ptok, 1)
        return float(out.max()), float(inn.max())

    def flagged(self, s, n, c):
        o, i = self.coverage(s, n, c)
        return o >= c["out"] or i >= c["inn"]

    def file_flags(self, s, n, c):
        r = c["fusion"]({v: s["top"][v][:, :n].max(axis=1) for v in VIEWS})
        return r >= c["tau"], s["exact"][:, :n].any(axis=1)


# --------------------------------------------------------------------------------------------- pooled rule
class PooledRule:
    """Pooled scores (matrices: query x registered project) evaluated for the first n registered projects."""

    def __init__(self, cal, n, alpha):
        self.n, self.alpha = n, alpha
        self.fusion = RankFusion({v: cal[v][:, :n].max(axis=1) for v in VIEWS})

    def verdict(self, s, n=None):
        n = n or self.n
        s = {v: s[v][:, :n] for v in VIEWS}
        j = np.argmax(self.fusion(s) + 1e-6 * np.mean([s[v] for v in VIEWS], axis=0), axis=1)
        share = np.max([s[v][np.arange(len(j)), j] for v in VIEWS], axis=0)
        return (self.fusion.p_value({v: s[v].max(axis=1) for v in VIEWS}) <= self.alpha + 1e-12) & (share >= FLOOR), j

    def share_flagged(self, s, n, top) -> float:
        """Share of flagged works; top: precomputed maxima over the first n registered projects."""
        hit = self.fusion.p_value(top) <= self.alpha + 1e-12
        if hit.any():                                  # the closest work is needed only for works with a small p-value
            hit[hit] = self.verdict({v: s[v][hit] for v in VIEWS}, n)[0]
        return float(hit.mean())


def division(r: int, n: int) -> np.ndarray:
    """The r-th random order of n independent packages; the first ones are used for calibration."""
    return np.random.default_rng(SEED + 200 + r).permutation(n)


_JOB = {}


def _pooled_division(r):
    """One random division, pooled rule: tag -> [(false-positive rate, detection rates)] for all registry sizes."""
    s, s_att, n_cal, top, top_att = _JOB["pooled"]
    perm, out = division(r, len(s[VIEWS[0]])), {"pooled_fixed": [], "pooled_recalibrated": []}
    cal, test = ({v: x[i] for v, x in s.items()} for i in (perm[:n_cal], perm[n_cal:]))
    first = PooledRule(cal, SIZES[0], ALPHA)
    for n in SIZES:
        for tag, c in (("pooled_fixed", first), ("pooled_recalibrated", PooledRule(cal, n, ALPHA))):
            out[tag].append([c.share_flagged(test, n, {v: x[perm[n_cal:]] for v, x in top[n].items()})]
                            + [c.share_flagged(x, n, top_att[k][n]) for k, x in s_att.items()])
    return out


def _file_division(r):
    fr, f_all, f_att, n_cal = _JOB["files"]
    perm, out = division(r, len(f_all)), {"file_rule_fixed": [], "file_rule_recalibrated": []}
    cal, test = [f_all[i] for i in perm[:n_cal]], [f_all[i] for i in perm[n_cal:]]
    first = fr.calibrate(cal, SIZES[0], ALPHA)
    for n in SIZES:
        for tag, c in (("file_rule_fixed", first), ("file_rule_recalibrated", fr.calibrate(cal, n, ALPHA))):
            out[tag].append([np.mean([fr.flagged(s, n, c) for s in x]) for x in (test, *f_att.values())])
    return out


def average_over_divisions(s, s_att, n_cal, fr, f_all, f_att, n_cal_files):
    top = lambda x: {n: {v: m[:, :n].max(axis=1) for v, m in x.items()} for n in SIZES}
    _JOB.update(pooled=(s, s_att, n_cal, top(s), {k: top(x) for k, x in s_att.items()}), files=(fr, f_all, f_att, n_cal_files))
    with ProcessPoolExecutor(int(os.environ.get("WORKERS", "1")), mp_context=multiprocessing.get_context("fork")) as ex:
        runs = [list(ex.map(f, range(k), chunksize=c)) for f, k, c in ((_pooled_division, DIVISIONS, 10), (_file_division, FILE_DIVISIONS, 1))]
    out = {}
    for run in runs:
        for tag in run[0]:
            x = np.array([r[tag] for r in run], float)                              # division x size x (test, attacks)
            col = lambda j: [{"mean": float(x[:, i, j].mean()), "sd": float(x[:, i, j].std())} for i in range(len(SIZES))]
            out[tag] = {"divisions": len(run), "sizes": list(SIZES), "project_fpr": col(0), "detected": {k: col(1 + j) for j, k in enumerate(s_att)}}
            print(f"{tag:24s} FPR", [round(v["mean"], 3) for v in out[tag]["project_fpr"]], {k: [round(v["mean"], 2) for v in x] for k, x in out[tag]["detected"].items()}, flush=True)
    return out


def rate(x):
    x = np.asarray(x, bool)
    return {"rate": float(x.mean()), "ci": list(wilson_ci(int(x.sum()), len(x))), "n": int(len(x))}


def main():
    t0 = time.time()
    d, bg, reg, cal, test, small = load()
    corpus = json.load(open(os.path.join(RESULTS, "pypi_corpus.json")))
    entry_of = {e["name"]: e for e in corpus["top"]}
    n_files = lambda ns: sum(len(d[n]["own"]) for n in ns)
    P = {n: pool(d[n]["own"]) for n in bg + reg + cal + test}
    # which calibration and test packages share verbatim code with a registered package?
    vix = InvertedIndex([d[n]["verbatim"] for n in reg])
    shared = {n: vix.intersections(np.unique(d[n]["verbatim"])) for n in cal + test}
    cal_i = [n for n in cal if shared[n].max() == 0]
    test_i = [n for n in test if shared[n].max() == 0]
    reuse = [n for n in cal + test if shared[n].max() > 0]
    print(f"background {len(bg)}, registry {len(reg)} ({n_files(reg)} files), calibration {len(cal_i)} of {len(cal)} independent, "
          f"test {len(test_i)} of {len(test)} independent, {len(reuse)} with verbatim reuse  [{time.time() - t0:.0f} s]", flush=True)

    B = Background([P[n] for n in bg])
    R = B.compare([P[n] for n in reg])
    att = attacked(entry_of, small, [d[n]["own"] for n in test_i[:N_SOURCES]])
    q_reg = {v: np.array([B.chance(P[n])[v] for n in reg]) for v in VIEWS}

    def score(ps):
        out = {v: [] for v in VIEWS}
        for p in ps:
            q = B.chance(p)
            for v in VIEWS:
                inter, w = R[v].intersections(p[v])
                out[v].append(corrected(inter, w, R[v].total, q[v], q_reg[v], B.mu))
        return {v: np.array(x) for v, x in out.items()}

    t1 = time.time()
    s_cal, s_test, s_reuse = score([P[n] for n in cal_i]), score([P[n] for n in test_i]), score([P[n] for n in reuse])
    lookup_ms = 1e3 * (time.time() - t1) / (len(cal_i) + len(test_i) + len(reuse))
    s_att = {k: score([pool(v[q]) for q in small]) for k, v in att.items()}
    print(f"pooled scores done, {lookup_ms:.0f} ms per project lookup  [{time.time() - t0:.0f} s]", flush=True)

    # file rule: sparse candidate lists; cut-offs of the smallest registry are lower bounds for all larger ones
    rng = random.Random(SEED + 62)
    fr = FileRule([d[n]["own"] for n in reg], [f for n in bg for f in d[n]["own"]])
    low = {"normalised": 0.12, "raw": 0.10, "anchors": 0.15}
    f_cal = [fr.score(d[n]["own"], low) for n in rng.sample(cal_i, min(200, len(cal_i)))]
    f_test = [fr.score(d[n]["own"], low) for n in test_i]
    f_att = {k: [fr.score(v[q], low) for q in small] for k, v in att.items()}
    print(f"file scores done  [{time.time() - t0:.0f} s]", flush=True)

    rows = []
    for alpha in ALPHAS:
        first_p = PooledRule(s_cal, SIZES[0], alpha)
        first_f = fr.calibrate(f_cal, SIZES[0], alpha)
        for n in SIZES:
            now_p, now_f = PooledRule(s_cal, n, alpha), fr.calibrate(f_cal, n, alpha)
            row = {"alpha": alpha, "registry_projects": n, "registry_files": int((fr.owner < n).sum())}
            for tag, c in (("file_rule_fixed", first_f), ("file_rule_recalibrated", now_f)):
                ff = [fr.file_flags(s, n, c) for s in f_test]
                flags, ex = np.concatenate([x[0] for x in ff]), np.concatenate([x[1] for x in ff])
                row[tag] = {"file_fpr": rate(flags[~ex]), "project_fpr": rate([fr.flagged(s, n, c) for s in f_test]),
                            "detected": {k: rate([fr.flagged(s, n, c) for s in v]) for k, v in f_att.items()}}
            for tag, c in (("pooled_fixed", first_p), ("pooled_recalibrated", now_p)):
                flag, _ = c.verdict(s_test, n)
                row[tag] = {"project_fpr": rate(flag), "detected": {}, "attributed": {},
                            "calibration_q95": {v: float(np.quantile(c.fusion.ref[v], 0.95)) for v in VIEWS}}
                for k, s in s_att.items():
                    f, x = c.verdict(s, n)
                    row[tag]["detected"][k] = rate(f)
                    row[tag]["attributed"][k] = rate(f & (x == np.arange(len(small))))
            rows.append(row)
            show = lambda t: f"{row[t]['project_fpr']['rate']:.3f} " + "/".join(f"{v['rate']:.2f}" for v in row[t]["detected"].values())
            print(f"alpha {alpha} N {n}: file FPR fixed {row['file_rule_fixed']['file_fpr']['rate']:.3f} recal {row['file_rule_recalibrated']['file_fpr']['rate']:.3f} | "
                  + " | ".join(f"{t}: {show(t)}" for t in ("file_rule_fixed", "file_rule_recalibrated", "pooled_fixed", "pooled_recalibrated")), flush=True)

    # the same rates as averages over random divisions of the independent packages into calibration and test packages
    t1 = time.time()
    divisions = average_over_divisions({v: np.concatenate([s_cal[v], s_test[v]]) for v in VIEWS}, s_att, len(cal_i), fr, f_cal + f_test, f_att, len(f_cal))
    print(f"random divisions done in {time.time() - t1:.0f} s  [{time.time() - t0:.0f} s]", flush=True)

    # naturally occurring verbatim reuse, by the amount of shared code
    full = {a: PooledRule(s_cal, len(reg), a) for a in ALPHAS}
    nat = []
    fl = {a: full[a].verdict(s_reuse) for a in ALPHAS}
    for i, n in enumerate(reuse):
        x = int(shared[n].argmax())
        nat.append({"package": n, "shares_code_with": reg[x], "windows": int(shared[n][x]), "own_windows": int(len(d[n]["verbatim"])),
                    "score": {v: float(s_reuse[v][i, x]) for v in VIEWS}, **{f"flagged@{a}": bool(fl[a][0][i]) for a in ALPHAS},
                    **{f"attributed@{a}": bool(fl[a][0][i] and fl[a][1][i] == x) for a in ALPHAS}})
    big = [r for r in nat if r["windows"] >= 0.1 * max(1, r["own_windows"])]
    print("reuse in the wild:", {a: (rate([r[f"flagged@{a}"] for r in nat])["rate"], rate([r[f"flagged@{a}"] for r in big])["rate"]) for a in ALPHAS}, len(nat), len(big))
    flag, x = full[0.05].verdict(s_test)
    fps = [{"package": test_i[i], "matched": reg[x[i]], **{v: float(s_test[v][i, x[i]]) for v in VIEWS}} for i in np.flatnonzero(flag)]
    print("independent packages flagged at 5 %:", fps)
    save_json("exp6_scale.json", {"env": env_info(), "config": {
        "background": len(bg), "registry": len(reg), "registry_files": n_files(reg), "calibration": len(cal), "calibration_independent": len(cal_i),
        "test": len(test), "test_independent": len(test_i), "verbatim_reuse": len(reuse), "sources": small, "lookup_ms_per_project": lookup_ms,
        "registry_fingerprints": {v: int(len(R[v].fps)) for v in VIEWS}},
        "growth": rows, "divisions": divisions, "natural_reuse": nat, "flagged_independent": fps, "runtime_s": time.time() - t0})


if __name__ == "__main__":
    main()
