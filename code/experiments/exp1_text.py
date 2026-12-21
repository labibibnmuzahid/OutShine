"""Experiment 1b - near-duplicate / plagiarism detection on documents (Reuters-21578).

Registry          : ModApte *training* stories with >= 200 words.
Plagiarised       : 9 PAN-style obfuscations x 300 registered originals.
Independent       : ModApte *test* stories with >= 200 words (never registered).
Score per query   : max similarity over the registry (argmax = attributed source).
"""

from __future__ import annotations

import random
import sys
import time

import numpy as np

from common import SEED, env_info, evaluate_queries, save_json
import text_transforms as tt
from nltk.corpus import reuters
from outshine.fingerprint import MinHasher, MinHashLSH, TextFingerprinter
from outshine.fingerprint.index import InvertedIndex

MIN_WORDS = 200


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


def build(n_orig: int = 300):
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
    queries = []
    for oi in originals:
        for t in tt.TRANSFORMS:
            r = random.Random((SEED * 7919 + oi * 31 + tt.TRANSFORMS.index(t)) & 0xFFFFFFFF)
            host = r.randrange(len(short)) if t in tt.NEEDS_HOST else None
            q = tt.apply(t, reg[oi][1], r, vocab, short[host][1] if host is not None else None)
            queries.append((oi, t, q, host))
    return reg, indep, queries


def score(reg, indep, queries, k: int = 3, lam: float = 32.0, max_df: float | None = 0.05, full: bool = True):
    tf = TextFingerprinter(k)
    t0 = time.perf_counter()
    reg_fp = [tf.fingerprint(t) for _, t in reg]
    fp_ms = 1000 * (time.perf_counter() - t0) / len(reg)
    sets = [x.shingles for x in reg_fp]
    I_all = InvertedIndex(sets)
    I_df = InvertedIndex(sets, max_df=max_df)
    raw = {x.digest_raw for x in reg_fp}
    canon = {x.digest_canonical for x in reg_fp}
    sim_reg = np.array([x.simhash for x in reg_fp], dtype=np.uint64)

    def q_scores(txt):
        qf = tf.fingerprint(txt)
        t1 = time.perf_counter()
        s_df = I_df.scores(qf.shingles, lam)
        lk = time.perf_counter() - t1
        o = {"raw_sha256": float(qf.digest_raw in raw), "canon_sha256": float(qf.digest_canonical in canon),
             "outshine": float(s_df["overlap"].max())}
        arg = {"outshine": int(s_df["overlap"].argmax())}
        if full:
            s0 = I_all.scores(qf.shingles, 0.0)
            o["jaccard"] = float(s0["jaccard"].max()); arg["jaccard"] = int(s0["jaccard"].argmax())
            ham = np.bitwise_count(sim_reg ^ np.uint64(qf.simhash))
            o["simhash"] = float(1.0 - ham.min() / 64.0); arg["simhash"] = int(ham.argmin())
        return o, arg, lk

    pos, att, neg, looks, neg_arg = {}, {}, {}, [], []
    for oi, t, txt, host in queries:
        o, arg, lk = q_scores(txt)
        looks.append(lk)
        for m, v in o.items():
            pos.setdefault(m, {x: [] for x in tt.TRANSFORMS})[t].append(v)
            att.setdefault(m, {x: [] for x in tt.TRANSFORMS})[t].append(arg.get(m, oi) == oi)
    for _, txt in indep:
        o, arg, lk = q_scores(txt)
        looks.append(lk)
        neg_arg.append(arg["outshine"])
        for m, v in o.items():
            neg.setdefault(m, []).append(v)
    # proposed detector: exact-digest cascade then regularised shingle overlap
    pos["outshine_text"], att["outshine_text"] = {}, {}
    for t in tt.TRANSFORMS:
        ex = np.maximum(np.array(pos["raw_sha256"][t]), np.array(pos["canon_sha256"][t]))
        pos["outshine_text"][t] = list(np.where(ex > 0, 2.0, np.array(pos["outshine"][t])))
        att["outshine_text"][t] = [bool(e) or a for e, a in zip(ex, att["outshine"][t])]
    exn = np.maximum(np.array(neg["raw_sha256"]), np.array(neg["canon_sha256"]))
    neg["outshine_text"] = list(np.where(exn > 0, 2.0, np.array(neg["outshine"])))
    res = {}
    for m in pos:
        res[m] = evaluate_queries({t: np.array(v) for t, v in pos[m].items()}, np.array(neg[m]),
                                  {t: np.array(v) for t, v in att[m].items()})
        if full:
            res[m]["pos_scores"] = {t: list(map(float, v)) for t, v in pos[m].items()}
            res[m]["neg_scores"] = list(map(float, neg[m]))
    res["_timing"] = {"fingerprint_ms_per_doc": fp_ms, "lookup_ms_per_query": 1000 * float(np.mean(looks))}
    if full:
        tops = sorted(((s_, i) for i, s_ in enumerate(neg["outshine"])), reverse=True)[:5]
        res["_top_independent_matches"] = [{"doc": indep[i][0], "score": s_, "attributed_to": reg[neg_arg[i]][0]}
                                           for s_, i in tops]
    return res, reg_fp


def run(sensitivity: bool = True):
    reg, indep, queries = build()
    main, reg_fp = score(reg, indep, queries)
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
            r, _ = score(reg, indep, queries, k=k, full=False)
            o = r["outshine"]
            sens[f"k{k}"] = {"k": k, "auc_all": o["auc_all"],
                             "tpr1": {t: o["per_transform"][t]["tpr@0.01"] for t in tt.TRANSFORMS},
                             "tpr1_mean": float(np.mean([o["per_transform"][t]["tpr@0.01"] for t in tt.TRANSFORMS])),
                             "test_fpr": o["thresholds"]["0.01"]["test_fpr"]}
    words = [len(t.split()) for _, t in reg]
    out = {"env": env_info(),
           "config": {"shingle_k": 3, "lambda": 32.0, "max_df": 0.05, "n_registry": len(reg), "n_originals": 300,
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
        print(f"{m:14s} AUC={x['auc_all']:.4f} thr={x['thresholds']['0.01']['t']:.3f} "
              f"testFPR={x['thresholds']['0.01']['test_fpr']:.3f} ",
              " ".join(f"{t.split('_')[0]}={pt[t]['tpr@0.01']:.2f}/{pt[t].get('attrib_tpr@0.01', 0):.2f}" for t in pt))
    print(r["_timing"], r["_top_independent_matches"])
    for k, v in o["minhash_lsh"].items():
        print(k, round(v["mean_candidates"], 1), {t: round(x, 2) for t, x in v["recall"].items()})
    for k, v in o["sensitivity"].items():
        print(k, round(v["auc_all"], 4), round(v["tpr1_mean"], 3), v["test_fpr"])
