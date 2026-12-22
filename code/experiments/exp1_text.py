"""Experiment 1b - near-duplicate / plagiarism detection on documents (Reuters-21578).

Registry          : ModApte *training* stories with >= 200 words.
Plagiarised       : 9 PAN-style obfuscations x 300 registered originals.
Independent       : ModApte *test* stories with >= 200 words (never registered). A
                    secondary analysis leaves out those that share 10, 12, 15 or 20
                    consecutive identical words with a registered story (mostly
                    updates of recurring reports).
Background        : 1,000 shorter stories that occur in no query (fingerprint weights).
Score per query   : max similarity over the registry (argmax = attributed source).
"""

from __future__ import annotations

import random
import sys
import time

import numpy as np

from common import ALPHA, SEED, env_info, evaluate_fused, evaluate_queries, resplit, save_json, shares_passage, without_reuse
import text_transforms as tt
from nltk.corpus import reuters
from outshine.fingerprint import MinHasher, MinHashLSH, TextFingerprinter
from outshine.fingerprint.index import InvertedIndex
from outshine.oracle import Background, document

MIN_WORDS, N_ORIG, N_BACKGROUND, PASSAGES = 200, 300, 1000, (10, 12, 15, 20)
VIEWS = ("shingles", "anchors")


def load():
    train, test, short = [], [], []
    for f in reuters.fileids():
        txt = reuters.raw(f)
        n = len(txt.split())
        if n < MIN_WORDS:
            if 120 <= n < MIN_WORDS:
                short.append((f, txt))  # unregistered stories used as the plagiarist's own text
            continue
        (train if f.startswith("training/") else test).append((f, txt))
    return train, test, short


def build(n_orig: int = N_ORIG):
    rng = random.Random(SEED)
    train, test, short = load()
    tf = TextFingerprinter(3)
    seen, reg = set(), []
    for f, t in train:
        d = tf.fingerprint(t).digest_canonical
        if d not in seen:
            seen.add(d)
            reg.append((f, t))
    indep = []
    for f, t in test:
        d = tf.fingerprint(t).digest_canonical
        if d not in seen:
            seen.add(d)
            indep.append((f, t))
    vocab = sorted({w for _, t in reg for w in t.split() if w.isalpha()})
    idx = list(range(len(reg)))
    rng.shuffle(idx)
    originals = idx[:n_orig]
    stream = lambda oi, t: random.Random((SEED * 7919 + oi * 31 + tt.TRANSFORMS.index(t)) & 0xFFFFFFFF)
    hosts = {stream(oi, t).randrange(len(short)) for oi in idx[:N_ORIG] for t in tt.NEEDS_HOST}
    background = [x for i, x in enumerate(short) if i not in hosts]
    background = random.Random(SEED + 9).sample(background, min(N_BACKGROUND, len(background)))
    queries = []
    for oi in originals:
        for t in tt.TRANSFORMS:
            r = stream(oi, t)
            host = r.randrange(len(short)) if t in tt.NEEDS_HOST else None
            q = tt.apply(t, reg[oi][1], r, vocab, short[host][1] if host is not None else None)
            queries.append((oi, t, q, host))
    windows = lambda xs, k: [np.unique(TextFingerprinter(k).fingerprint(x).shingles) for _, x in xs]
    remain = {f"{k} words": ~shares_passage(windows(indep, k), windows(reg, k)) for k in PASSAGES}
    return reg, indep, queries, background, remain


def tabulate(M_q, M_n, queries):
    pos, att, neg = {}, {}, {}
    for v in M_q:
        best, arg = M_q[v].max(axis=1), M_q[v].argmax(axis=1)
        pos[v], att[v] = {}, {}
        for t in tt.TRANSFORMS:
            i = [j for j, q in enumerate(queries) if q[1] == t]
            pos[v][t], att[v][t] = best[i], np.array([arg[j] == queries[j][0] for j in i])
        neg[v] = M_n[v].max(axis=1)
    return pos, att, neg


def score(reg, indep, queries, background, remain):
    tf = TextFingerprinter(3)
    t0 = time.perf_counter()
    R = [tf.fingerprint(x) for _, x in reg]
    fp_ms = 1000 * (time.perf_counter() - t0) / len(reg)
    Q, N = [tf.fingerprint(q[2]) for q in queries], [tf.fingerprint(x) for _, x in indep]
    B = Background([document(x) for _, x in background])
    dR = [document(x) for _, x in reg]
    t0 = time.perf_counter()
    M_q, M_n = B.score_matrix([document(q[2]) for q in queries], dR), B.score_matrix([document(x) for _, x in indep], dR)
    look_ms = 1000 * (time.perf_counter() - t0) / (len(Q) + len(N))
    # baselines: exact digests, resemblance of the shingle sets, SimHash
    I = InvertedIndex([x.shingles for x in R])
    sim_reg = np.array([x.simhash for x in R], dtype=np.uint64)
    raw, canon = {x.digest_raw for x in R}, {x.digest_canonical for x in R}
    for M, xs in ((M_q, Q), (M_n, N)):
        M["jaccard"] = np.array([I.scores(x.shingles, 0.0)["jaccard"] for x in xs])
        M["simhash"] = np.array([1.0 - np.bitwise_count(sim_reg ^ np.uint64(x.simhash)) / 64.0 for x in xs])
    pos, att, neg = tabulate(M_q, M_n, queries)
    for name, known, get in (("raw_sha256", raw, lambda x: x.digest_raw), ("canon_sha256", canon, lambda x: x.digest_canonical)):
        hit = np.array([float(get(x) in known) for x in Q])
        pos[name] = {t: hit[[j for j, q in enumerate(queries) if q[1] == t]] for t in tt.TRANSFORMS}
        neg[name] = np.array([float(get(x) in known) for x in N])
        att[name] = {t: np.ones(len(v), bool) for t, v in pos[name].items()}
    res = {"_without_reuse": without_reuse(pos, neg, remain, VIEWS, tt.TRANSFORMS)}
    top = np.argsort(-neg["shingles"])[:5]
    res["_top_independent_matches"] = [{"doc": indep[i][0], "score": float(neg["shingles"][i]),
                                        "attributed_to": reg[int(M_n["shingles"][i].argmax())][0]} for i in top]
    for name, views in (("oracle", VIEWS), ("oracle_lexical", VIEWS[:1])):
        fa = {t: np.any([att[v][t] for v in views], axis=0) for t in tt.TRANSFORMS}
        res[name] = evaluate_fused(pos, neg, views, tt.TRANSFORMS, fa)
    res["_resplit"] = resplit(pos, neg, VIEWS, tt.TRANSFORMS)
    for m in pos:
        res[m] = evaluate_queries(pos[m], neg[m], att[m])
        res[m]["pos_scores"] = {t: list(map(float, v)) for t, v in pos[m].items()}
        res[m]["neg_scores"] = list(map(float, neg[m]))
    res["_timing"] = {"fingerprint_ms_per_doc": fp_ms, "lookup_ms_per_query": look_ms}
    return res, R


def sensitivity_of(reg, indep, queries, background, k):
    """The shingle view alone for other shingle lengths."""
    tf = TextFingerprinter(k)
    fp = lambda xs: [{"shingles": np.unique(tf.fingerprint(x).shingles)} for x in xs]
    B, R = Background(fp([x for _, x in background])), fp([x for _, x in reg])
    pos, att, neg = tabulate(B.score_matrix(fp([q[2] for q in queries]), R), B.score_matrix(fp([x for _, x in indep]), R), queries)
    o = evaluate_queries(pos["shingles"], neg["shingles"], att["shingles"])
    tpr = {t: o["per_transform"][t][f"tpr@{ALPHA}"] for t in tt.TRANSFORMS}
    return {"k": k, "auc_all": o["auc_all"], "tpr": tpr, "tpr_mean": float(np.mean(list(tpr.values()))), "test_fpr": o["thresholds"][str(ALPHA)]["test_fpr"]}


def run(sensitivity: bool = True):
    reg, indep, queries, background, remain = build()
    main, reg_fp = score(reg, indep, queries, background, remain)
    tf = TextFingerprinter(3)
    mh = MinHasher(128, seed=SEED)
    reg_sig = [mh.signature(x.shingles) for x in reg_fp]
    q_sig = [(oi, t, mh.signature(tf.fingerprint(q).shingles)) for oi, t, q, _ in queries]
    lsh = {}
    for bands in (32, 64):
        L = MinHashLSH(128, bands=bands)
        for i, s_ in enumerate(reg_sig):
            L.insert(i, s_)
        hit = {t: [] for t in tt.TRANSFORMS}
        cands = []
        for oi, t, sig in q_sig:
            c = L.query(sig)
            hit[t].append(oi in c)
            cands.append(len(c))
        lsh[f"b{bands}_r{128 // bands}"] = {"threshold": L.threshold(),
                                             "recall": {t: float(np.mean(v)) for t, v in hit.items()},
                                             "mean_candidates": float(np.mean(cands))}
    sens = {}
    if sensitivity:
        for k in (1, 2, 3, 4, 5):
            sens[f"k{k}"] = sensitivity_of(reg, indep, queries, background, k)
    words = [len(t.split()) for _, t in reg]
    out = {"env": env_info(),
           "config": {"shingle_k": 3, "mu": 50.0, "n_registry": len(reg), "n_originals": N_ORIG, "n_background": len(background),
                      "n_plagiarised_queries": len(queries), "n_independent_queries": len(indep),
                      "registry_words_median": float(np.median(words)), "registry_words_total": int(sum(words))},
           "results": main, "minhash_lsh": lsh, "sensitivity": sens}
    save_json("exp1_text.json", out)
    return out


if __name__ == "__main__":
    o = run(sensitivity="--no-sens" not in sys.argv)
    r = o["results"]
    print(o["config"])
    for m in [x for x in r if not x.startswith("_")]:
        x = r[m]
        pt = x["per_transform"]
        print(f"{m:14s} AUC={x['auc_all']:.4f} thr={x['thresholds'][str(ALPHA)]['t']:.3f} "
              f"testFPR={x['thresholds'][str(ALPHA)]['test_fpr']:.3f} ",
              " ".join(f"{t.split('_')[0]}={pt[t][f'tpr@{ALPHA}']:.2f}/{pt[t].get(f'attrib_tpr@{ALPHA}', 0):.2f}" for t in pt))
    print(r["_timing"], r["_top_independent_matches"], r["_resplit"])
    for rule, u in r["_without_reuse"].items():
        print("without works that share", rule, "- excluded:", u["excluded"], "flagged", u.get("excluded_flagged"), "FPR", u["result"]["thresholds"][str(ALPHA)]["test_fpr"],
              {t.split("_")[0]: round(x[f"tpr@{ALPHA}"], 3) for t, x in u["result"]["per_transform"].items()})
    for k, v in o["minhash_lsh"].items():
        print(k, round(v["mean_candidates"], 1), {t: round(x, 2) for t, x in v["recall"].items()})
    for k, v in o["sensitivity"].items():
        print(k, round(v["auc_all"], 4), round(v["tpr_mean"], 3), v["test_fpr"])
