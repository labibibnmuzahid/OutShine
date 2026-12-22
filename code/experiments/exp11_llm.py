"""Experiment 11 - does the oracle recognise works rewritten by a language model?

The rewrites come from llm_rewrite.py (one per selected registered work and
model).  They are scored against the same registries, with the same background
corpus and the same calibration works as Experiments 1a and 1b, by the oracle,
its single views, the baselines and a dense embedding model (all-MiniLM-L6-v2,
ONNX, in data/minilm).  For code, JPlag and Dolos can be added with
tools/ (see README): their scores are read from WORK/llm_tools/MODEL_{jplag,dolos}.csv.

Every rate is given for the split used in the other experiments and as an
average over 200 random splits of the independent works.  "without_reuse"
repeats the evaluation without independent works that share a long verbatim
passage with a registered work (the secondary analysis of Experiments 1a, 1b).
"""

from __future__ import annotations

import csv
import glob
import hashlib
import json
import os
import re
import sys

import numpy as np

from common import ALPHA, DATA, SEED, env_info, fused_p_values, save_json, threshold_at_fpr, wilson_ci
from outshine.fingerprint.index import InvertedIndex
from outshine.oracle import Background, Sketcher, document, pool

ALPHAS, SPLITS = (0.05, ALPHA, 0.01), 200
SK = Sketcher()


def embedder():
    """Mean-pooled, normalised sentence embedding, averaged over windows of 254 word pieces."""
    import onnxruntime as ort
    from tokenizers import Tokenizer
    base = os.path.join(DATA, "minilm", "onnx")
    tok = Tokenizer.from_file(os.path.join(base, "tokenizer.json"))
    tok.no_padding(); tok.no_truncation()
    so = ort.SessionOptions(); so.intra_op_num_threads = int(os.environ.get("THREADS", "1"))
    ses = ort.InferenceSession(os.path.join(base, "model.onnx"), so)

    def embed(text: str) -> np.ndarray:
        ids = tok.encode(text[:20000], add_special_tokens=False).ids
        out = []
        for i in range(0, max(1, min(len(ids), 4 * 254)), 254):
            x = np.array([[101] + ids[i:i + 254] + [102]], np.int64)
            out.append(ses.run(None, {"input_ids": x, "attention_mask": np.ones_like(x), "token_type_ids": np.zeros_like(x)})[0][0].mean(axis=0))
        v = np.mean(out, axis=0)
        return v / np.linalg.norm(v)
    return embed


def overlap(kind, source, rewrite) -> float:
    """How much of a rewrite is literally in its source: distinct lines of code (without comments and white space),
    or word 3-shingles of a story."""
    if kind == "code":
        parts = lambda s: {re.sub(r"\s+", "", x) for x in s.splitlines() if x.strip() and not x.strip().startswith("#")}
    else:
        words = lambda s: re.findall(r"\w+", s.lower())
        parts = lambda s: set(zip(words(s), words(s)[1:], words(s)[2:]))
    new = parts(rewrite)
    return len(new & parts(source)) / max(1, len(new))


def features(kind, texts):
    if kind == "text":
        from outshine.fingerprint import TextFingerprinter
        tf = TextFingerprinter(3)
        return [document(s) for s in texts], [(f.digest_raw, f.digest_canonical, f.shingles) for f in map(tf.fingerprint, texts)]
    fs = [SK.file("module.py", s) for s in texts]
    return [pool([f]) for f in fs], [(f.digest, f.canonical, f.normalised) for f in fs]


def evaluate(kind, b, sets, embed):
    """sets: model -> list of (registry position, rewritten text).  Returns the results on all independent works and
    those without the works that a rule excludes: (model -> method -> rates, model -> rule -> method -> rates)."""
    reg, indep, background, remain = b[0], b[1], b[-2], b[-1]
    B = Background(features(kind, [s for _, s in background])[0])
    pR, fR = features(kind, [s for _, s in reg])
    J = InvertedIndex([f[2] for f in fR])
    known = [{f[k] for f in fR} for k in (0, 1)]
    E = np.array([embed(s) for _, s in reg]) if embed else None

    def scores(texts):
        p, f = features(kind, texts)
        M = B.score_matrix(p, pR)
        M["jaccard"] = np.array([J.scores(x[2], 0.0)["jaccard"] for x in f])
        if embed:
            M["embedding"] = np.array([embed(s) for s in texts]) @ E.T
        best = {v: m.max(axis=1) for v, m in M.items()}
        best["raw_sha256"], best["canon_sha256"] = (np.array([float(x[k] in known[k]) for x in f]) for k in (0, 1))
        return best, {v: m.argmax(axis=1) for v, m in M.items()}

    neg, _ = scores([s for _, s in indep])
    combos = {"oracle": B.views, "oracle_lexical": tuple(v for v in B.views if v != "anchors")}
    if embed:
        combos["oracle_plus_embedding"] = B.views + ("embedding",)

    def decisions(best, works, seed):
        """method -> error rate -> (flags of the rewritten works, flags of the independent test works), for one split."""
        idx = works[np.random.default_rng(seed).permutation(len(works))]
        cal, test, flags = idx[: len(idx) // 2], idx[len(idx) // 2:], {}
        for v in [v for v in best if v != "canon_sha256"]:
            t = {a: threshold_at_fpr(neg[v][cal], a) for a in ALPHAS}
            flags[v] = {a: (best[v] >= t[a], neg[v][test] >= t[a]) for a in ALPHAS}
        for c, vs in combos.items():
            P, (p0, _) = fused_p_values({v: {"x": s} for v, s in best.items()}, neg, vs, ["x"], cal, test)
            flags[c] = {a: (P["x"][0] <= a + 1e-12, p0 <= a + 1e-12) for a in ALPHAS}
        return flags

    def rates(best, right, works):
        res = {v: {"n": len(right["jaccard"]), "nearest_is_source": float(np.mean(right[v])) if v in right else None} for v in decisions(best, works, SEED)}
        for v, by in decisions(best, works, SEED).items():
            for a, (h, f) in by.items():
                res[v][f"tpr@{a}"], res[v][f"ci@{a}"], res[v][f"fpr@{a}"] = float(h.mean()), list(wilson_ci(int(h.sum()), len(h))), float(f.mean())
        splits = [decisions(best, works, SEED + 100 + i) for i in range(SPLITS)]
        for v in res:
            for a in ALPHAS:
                h, f = (np.array([s[v][a][j].mean() for s in splits]) for j in (0, 1))
                res[v][f"splits@{a}"] = {"tpr_mean": float(h.mean()), "tpr_sd": float(h.std()), "fpr_mean": float(f.mean())}
        return res

    out, clean = {}, {}
    for model, items in sets.items():
        best, arg = scores([s for _, s in items])
        src = np.array([i for i, _ in items])
        right = {v: a == src for v, a in arg.items()}
        right |= {c: np.any([right[v] for v in vs], axis=0) for c, vs in combos.items()}
        out[model] = rates(best, right, np.arange(len(indep)))
        clean[model] = {rule: rates(best, right, np.flatnonzero(keep)) for rule, keep in remain.items()}
    return out, clean


def external_tools(work, models):
    """JPlag and Dolos on the rewritten modules; thresholds from the independent modules of Experiment 7."""
    d7 = json.load(open(os.path.join(os.path.dirname(DATA), "results", "exp7_tools.json")))["attacks"]["results"]
    out, table = {}, lambda p: list(csv.DictReader(open(p)))
    files = {"jplag": [f"{work}/jplag_out/neg{b}_m0.csv" for b in range(10)], "dolos": [f"{work}/dolos_out/neg.csv"]}
    for m in models:
        for tool, col, ref in (("jplag", "avg", "jplag_avg"), ("dolos", "sim", "dolos_sim")):
            p = os.path.join(work, "llm_tools", f"{m}_{tool}.csv")
            if os.path.exists(p):
                rows = {r["query"].split("/")[-1]: r for r in csv.DictReader(open(p))}
                n = len(glob.glob(os.path.join(work, "llm_tools", m, "*.py")))
                s = np.array([float(r[col]) for r in rows.values()] + [0.0] * (n - len(rows)))
                src = np.array([r["arg_" + col][-7:-3] == q[1:5] for q, r in rows.items()] + [False] * (n - len(rows)))
                r = {"n": n, "nearest_is_source": float(src.mean())}
                for a in ALPHAS:
                    th = d7[ref]["thresholds"][str(a)]
                    h = s >= th["t"]
                    r[f"tpr@{a}"], r[f"ci@{a}"], r[f"fpr@{a}"] = float(h.mean()), list(wilson_ci(int(h.sum()), n)), th["test_fpr"]
                known = {x["query"].split("/")[-1]: float(x[col]) for f in files[tool] for x in table(f)}
                neg = np.array([known.get(f"n{i:04d}.py", 0.0) for i in range(1000)])
                for a in ALPHAS:
                    hits = []
                    for i in range(SPLITS):                    # the same splits as in evaluate()
                        idx = np.random.default_rng(SEED + 100 + i).permutation(len(neg))
                        t = threshold_at_fpr(neg[idx[: len(neg) // 2]], a)
                        hits.append(((s >= t).mean(), (neg[idx[len(neg) // 2:]] >= t).mean()))
                    h, f = np.array(hits).T
                    r[f"splits@{a}"] = {"tpr_mean": float(h.mean()), "tpr_sd": float(h.std()), "fpr_mean": float(f.mean())}
                out.setdefault(m, {})[tool] = r
    return out


def main():
    import exp1_code
    import exp1_text
    work = sys.argv[1] if len(sys.argv) > 1 else "work"
    models = sorted(os.path.basename(p) for p in glob.glob(os.path.join(DATA, "llm", "*")))
    embed = embedder() if os.path.isdir(os.path.join(DATA, "minilm")) else None
    out = {"env": env_info(), "models": models, "results": {}}
    for kind, mod in (("text", exp1_text), ("code", exp1_code)):
        b = mod.build(n_orig=0)
        sets, info = {}, {}
        for m in models:
            items, meta = [], []
            for j in sorted(glob.glob(os.path.join(DATA, "llm", m, kind, "*.json"))):
                r = json.load(open(j))
                i = int(r["key"][1:])
                assert hashlib.sha256(b[0][i][1].encode()).hexdigest() == r["source_sha256"], "the registry has changed"
                meta.append(r)
                if r["valid"]:
                    items.append((i, open(j[:-5], encoding="utf-8").read()))
            if items:
                sets[m] = items
                share = [overlap(kind, b[0][i][1], s) for i, s in items]
                info[m] = {"rewritten": len(meta), "usable": len(items), "length_ratio_median": float(np.median([r["chars"] / r["source_chars"] for r in meta if r["valid"]])),
                           "literal_overlap": {"median": float(np.median(share)), "min": float(min(share)), "max": float(max(share))}}
        res, clean = evaluate(kind, b, sets, embed)
        if kind == "code":
            for m, tools in external_tools(work, sets).items():
                res[m].update(tools)
        out["results"][kind], out.setdefault("info", {})[kind], out.setdefault("without_reuse", {})[kind] = res, info, clean
        for m, r in res.items():
            print(f"== {kind}, {m}", info[m])
            for v, x in r.items():
                mean = lambda x, a: f", splits {x[f'splits@{a}']['tpr_mean']:.2f}" if f"splits@{a}" in x else ""
                print(f"   {v:22s} " + "  ".join(f"TPR@{a:.0%} {x[f'tpr@{a}']:.2f} (FPR {x[f'fpr@{a}']:.3f}{mean(x, a)})" for a in ALPHAS) + f"  nearest = source {x['nearest_is_source']}")
            for rule, y in clean[m].items():
                print(f"   oracle without works that share {rule}: " + "  ".join(f"TPR@{a:.0%} {y['oracle'][f'tpr@{a}']:.2f} (FPR {y['oracle'][f'fpr@{a}']:.3f}{mean(y['oracle'], a)})" for a in ALPHAS))
    save_json("exp11_llm.json", out)


if __name__ == "__main__":
    main()
