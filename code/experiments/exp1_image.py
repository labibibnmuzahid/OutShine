"""Experiment 1c - copy detection for images (photographs + synthetic UI designs).

Corpus     : TensorFlow 'flower_photos' (3,670 CC-BY photographs) after removing
             within-dataset exact / near duplicates, plus 700 procedurally
             generated UI / landing-page designs (image_transforms.synthetic_design).
Registry   : 2,000 photos + 500 designs.     Independent queries: 1,000 photos + 200 designs.
Plagiarised: 16 attacks x (250 photo + 150 design) registered originals = 6,400 queries.
Score      : min distance over the registry (argmin = attributed source).
"""

from __future__ import annotations

import glob
import os
import pickle
import random
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image
from skimage.metrics import structural_similarity

from common import ALPHA, DATA, SEED, env_info, evaluate_queries, save_json
import image_transforms as it
from outshine.fingerprint.image_fp import ImageFingerprinter

FP = ImageFingerprinter()


def _fp(data: bytes):
    return FP.fingerprint(data)


def _attack(args):
    name, data, seed = args
    return it.apply(name, data, random.Random(seed))


def _design(seed: int) -> bytes:
    return it.to_png(it.synthetic_design(seed))


def pmap(fn, items, workers=4, chunksize=16):
    with ProcessPoolExecutor(workers) as ex:
        return list(ex.map(fn, items, chunksize=chunksize))


def dedupe(items, fps, radius=4):
    keep, codes = [], []
    for i, f in enumerate(fps):
        if codes:
            d = np.bitwise_count(np.array(codes, dtype=np.uint64) ^ np.uint64(f.phash)).min()
            if d <= radius:
                continue
        keep.append(i)
        codes.append(f.phash)
    return keep


def words256(x: int) -> list:
    return [(x >> (64 * i)) & 0xFFFFFFFFFFFFFFFF for i in range(4)]


def matrices(fps):
    a = np.array([f.ahash for f in fps], dtype=np.uint64)
    d = np.array([f.dhash for f in fps], dtype=np.uint64)
    p = np.array([f.phash for f in fps], dtype=np.uint64)
    regions = np.array([[f.phash] + list(f.region_phashes) for f in fps], dtype=np.uint64)
    p256 = np.array([words256(f.phash256) for f in fps], dtype=np.uint64)                     # (N, 4)
    r256 = np.array([[words256(x) for x in [f.phash256] + list(f.region_phashes256)] for f in fps],
                    dtype=np.uint64)                                                         # (N, 12, 4)
    return a, d, p, regions, p256, r256


def query_scores(qf, M, raw, canon):
    a, d, p, regions, p256, r256 = M
    da = np.bitwise_count(a ^ np.uint64(qf.ahash))
    dd = np.bitwise_count(d ^ np.uint64(qf.dhash))
    dp = np.bitwise_count(p ^ np.uint64(qf.phash))
    q2 = np.array([qf.phash, qf.phash_mirror], dtype=np.uint64)
    d_asym = np.bitwise_count(regions[:, :, None] ^ q2[None, None, :]).reshape(len(regions), -1).min(axis=1)
    qreg = np.array(qf.region_phashes, dtype=np.uint64)
    d_qreg = np.bitwise_count(p[:, None] ^ qreg[None, :]).min(axis=1)
    dr = np.minimum(d_asym, d_qreg)
    # 256-bit variants
    q256 = np.array(words256(qf.phash256), dtype=np.uint64)
    dp256 = np.bitwise_count(p256 ^ q256[None, :]).sum(axis=1)
    qq = np.array([words256(qf.phash256), words256(qf.phash256_mirror)], dtype=np.uint64)       # (2, 4)
    d1 = np.bitwise_count(r256[:, :, None, :] ^ qq[None, None, :, :]).sum(axis=3).reshape(len(r256), -1).min(axis=1)
    qr = np.array([words256(x) for x in qf.region_phashes256], dtype=np.uint64)                 # (11, 4)
    d2 = np.bitwise_count(p256[:, None, :] ^ qr[None, :, :]).sum(axis=2).min(axis=1)
    dr256 = np.minimum(d1, d2)
    sc = {"raw_sha256": float(qf.digest_raw in raw), "canon_sha256": float(qf.digest_canonical in canon),
          "ahash": float(da.min()), "dhash": float(dd.min()), "phash": float(dp.min()),
          "rpf_asym": float(d_asym.min()), "rpf": float(dr.min()),
          "phash256": float(dp256.min()), "rpf256": float(dr256.min())}
    arg = {"ahash": int(da.argmin()), "dhash": int(dd.argmin()), "phash": int(dp.argmin()),
           "rpf_asym": int(d_asym.argmin()), "rpf": int(dr.argmin()),
           "phash256": int(dp256.argmin()), "rpf256": int(dr256.argmin())}
    exact = sc["raw_sha256"] > 0 or sc["canon_sha256"] > 0
    sc["outshine_image"] = -1.0 if exact else sc["rpf256"]
    arg["outshine_image"] = arg["rpf256"]
    return sc, arg


def ssim_pair(orig: bytes, att: bytes) -> float:
    import io
    a = Image.open(io.BytesIO(orig)).convert("L")
    b = Image.open(io.BytesIO(att)).convert("L").resize(a.size)
    s = 256 / max(a.size)
    size = (max(16, int(a.size[0] * s)), max(16, int(a.size[1] * s)))
    return float(structural_similarity(np.asarray(a.resize(size), float), np.asarray(b.resize(size), float),
                                       data_range=255.0))


def corpus():
    """Registry, independent images and attacked queries (deterministic; shared with Experiment 10)."""
    rng = random.Random(SEED)
    photo_paths = sorted(glob.glob(os.path.join(DATA, "flower_photos", "*", "*.jpg")))
    photos = [open(p, "rb").read() for p in photo_paths]
    t0 = time.perf_counter()
    photo_fp = pmap(_fp, photos)
    fp_ms = 1000 * (time.perf_counter() - t0) * 4 / len(photos)  # per-image, single core equivalent
    keep = dedupe(photos, photo_fp)
    n_photo_dups = len(photos) - len(keep)
    order = keep[:]
    rng.shuffle(order)
    ph_reg, ph_ind = order[:2000], order[2000:3000]

    designs = pmap(_design, list(range(1, 701)))
    design_fp = pmap(_fp, designs)
    # every generated design is a distinct work: remove byte-identical files only
    seen_raw, dkeep = set(), []
    for i, f in enumerate(design_fp):
        if f.digest_raw not in seen_raw:
            seen_raw.add(f.digest_raw)
            dkeep.append(i)
    rng.shuffle(dkeep)
    de_reg, de_ind = dkeep[:500], dkeep[500:700]

    reg = [("photo", photo_paths[i], photos[i], photo_fp[i]) for i in ph_reg] + \
          [("design", f"design_{i + 1}", designs[i], design_fp[i]) for i in de_reg]
    indep = [("photo", photo_paths[i], photos[i], photo_fp[i]) for i in ph_ind] + \
            [("design", f"design_{i + 1}", designs[i], design_fp[i]) for i in de_ind]
    orig_idx = list(range(250)) + list(range(2000, 2150))  # registry positions of originals
    jobs, meta = [], []
    for oi in orig_idx:
        for t in it.TRANSFORMS:
            jobs.append((t, reg[oi][2], (SEED * 131 + oi * 17 + it.TRANSFORMS.index(t)) & 0x7FFFFFFF))
            meta.append((oi, t))
    attacked = pmap(_attack, jobs)
    q_fp = pmap(_fp, attacked)
    info = {"n_photos_raw": len(photos), "photo_near_duplicates_removed": n_photo_dups, "n_registry": len(reg),
            "n_registry_photos": len(ph_reg), "n_registry_designs": len(de_reg), "n_independent": len(indep),
            "n_originals": len(orig_idx), "n_plagiarised_queries": len(meta), "fingerprint_ms_per_image": fp_ms}
    return reg, indep, meta, attacked, q_fp, info


def shared_corpus():
    """The corpus takes a while to build; it is kept for Experiment 10."""
    path = os.path.join(DATA, "exp10_corpus.pkl")
    if not os.path.exists(path):
        with open(path + ".part", "wb") as fh:
            pickle.dump(corpus(), fh, protocol=5)
        os.replace(path + ".part", path)
    with open(path, "rb") as fh:
        return pickle.load(fh)


def run():
    t_start = time.perf_counter()
    reg, indep, meta, attacked, q_fp, info = shared_corpus()
    M = matrices([r[3] for r in reg])
    raw = {r[3].digest_raw for r in reg}
    canon = {r[3].digest_canonical for r in reg}

    methods = ["raw_sha256", "canon_sha256", "ahash", "dhash", "phash", "rpf_asym", "rpf", "phash256", "rpf256",
               "outshine_image"]
    pos = {m: {d: {t: [] for t in it.TRANSFORMS} for d in ("all", "photo", "design")} for m in methods}
    att = {m: {d: {t: [] for t in it.TRANSFORMS} for d in ("all", "photo", "design")} for m in methods}
    t1 = time.perf_counter()
    for (oi, t), qf in zip(meta, q_fp):
        sc, arg = query_scores(qf, M, raw, canon)
        dom = reg[oi][0]
        for m in methods:
            for dkey in ("all", dom):
                pos[m][dkey][t].append(sc[m])
                att[m][dkey][t].append(arg.get(m, oi) == oi)
    neg = {m: {"all": [], "photo": [], "design": []} for m in methods}
    neg_arg = []
    for dom, name, data, f in indep:
        sc, arg = query_scores(f, M, raw, canon)
        neg_arg.append(arg["rpf"])
        for m in methods:
            neg[m]["all"].append(sc[m])
            neg[m][dom].append(sc[m])
    lookup_ms = 1000 * (time.perf_counter() - t1) / (len(meta) + len(indep))

    res = {}
    for m in methods:
        hi = m in ("raw_sha256", "canon_sha256")
        res[m] = {}
        for dkey in ("all", "photo", "design"):
            res[m][dkey] = evaluate_queries({t: np.array(v) for t, v in pos[m][dkey].items()},
                                            np.array(neg[m][dkey]),
                                            {t: np.array(v) for t, v in att[m][dkey].items()},
                                            higher_is_similar=hi)
        res[m]["neg_hist"] = np.bincount(np.clip(np.array(neg[m]["all"], int), 0, 256), minlength=257).tolist() if not hi else None
        res[m]["pos_scores"] = {t: list(map(float, v)) for t, v in pos[m]["all"].items()}
        res[m]["neg_scores"] = list(map(float, neg[m]["all"]))
    tops = sorted(((s, i) for i, s in enumerate(neg["rpf"]["all"])))[:5]
    res["_top_independent_matches"] = [{"query": indep[i][1], "rpf_distance": s,
                                        "attributed_to": reg[neg_arg[i]][1]} for s, i in tops]

    # ---------------------------------------------------- evasion / robustness sweeps
    thr_p = res["phash"]["all"]["thresholds"][str(ALPHA)]["t"]
    thr_r = res["rpf"]["all"]["thresholds"][str(ALPHA)]["t"]
    thr_r256 = res["rpf256"]["all"]["thresholds"][str(ALPHA)]["t"]
    sub = list(range(100)) + list(range(2000, 2050))
    sweeps = {
        "rotate": [0, 1, 2, 3, 5, 7, 10, 15, 20, 30],
        "crop_keep": [1.0, 0.95, 0.9, 0.85, 0.8, 0.7, 0.6, 0.5],
        "jpeg_q": [95, 75, 50, 30, 15, 5],
        "noise_sigma": [0, 5, 10, 20, 35, 50],
    }
    sweep_res = {}
    for kind, values in sweeps.items():
        sweep_res[kind] = []
        for v in values:
            jobs = [(kind, v, reg[oi][2], SEED + oi) for oi in sub]
            outs = pmap(_sweep_attack, jobs)
            fps = pmap(_fp, outs)
            det_p, det_r, det_r256, ss = [], [], [], []
            for oi, qf, data in zip(sub, fps, outs):
                sc, _ = query_scores(qf, M, raw, canon)
                det_p.append(sc["phash"] <= thr_p)
                det_r.append(sc["rpf"] <= thr_r)
                det_r256.append(sc["rpf256"] <= thr_r256)
            ss = pmap(_ssim_job, [(reg[oi][2], d) for oi, d in zip(sub, outs)])
            sweep_res[kind].append({"value": v, "phash_tpr": float(np.mean(det_p)), "rpf_tpr": float(np.mean(det_r)),
                                    "rpf256_tpr": float(np.mean(det_r256)), "ssim_mean": float(np.mean(ss))})
    out = {"env": env_info(),
           "config": {**info, "lookup_ms_per_query": lookup_ms,
                      "runtime_s": time.perf_counter() - t_start,
                      "thresholds": {"phash": thr_p, "rpf": thr_r, "rpf256": thr_r256}},
           "results": res, "sweeps": sweep_res}
    save_json("exp1_image.json", out)
    return out


def _sweep_attack(args):
    kind, v, data, seed = args
    import io
    from PIL import ImageOps
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    r = random.Random(seed)
    if kind == "rotate":
        return it.to_jpeg(img.rotate(r.choice([-1, 1]) * v, resample=Image.Resampling.BICUBIC, fillcolor=(0, 0, 0)))
    if kind == "crop_keep":
        return it.to_jpeg(it.crop_frac(img, v, r, centred=False))
    if kind == "jpeg_q":
        return it.to_jpeg(img, int(v))
    if kind == "noise_sigma":
        arr = np.asarray(img, dtype=np.float64)
        arr = np.clip(arr + np.random.default_rng(seed).normal(0, v, arr.shape), 0, 255).astype(np.uint8)
        return it.to_jpeg(Image.fromarray(arr))
    raise KeyError(kind)


def _ssim_job(args):
    return ssim_pair(*args)


if __name__ == "__main__":
    o = run()
    print(o["config"])
    r = o["results"]
    for m in ["raw_sha256", "canon_sha256", "ahash", "dhash", "phash", "rpf_asym", "rpf", "phash256", "rpf256",
              "outshine_image"]:
        for dom in ("photo", "design"):
            y = r[m][dom]
            print(f"   [{dom}] AUC={y['auc_all']:.4f} testFPR={y['thresholds'][str(ALPHA)]['test_fpr']:.3f} "
                  + " ".join(f"{t.split('_')[0]}={y['per_transform'][t][f'tpr@{ALPHA}']:.2f}" for t in y['per_transform']))
        x = r[m]["all"]
        pt = x["per_transform"]
        print(f"{m:14s} AUC={x['auc_all']:.4f} thr={x['thresholds'][str(ALPHA)]['t']:.2f} "
              f"testFPR={x['thresholds'][str(ALPHA)]['test_fpr']:.3f} ",
              " ".join(f"{t.split('_')[0]}={pt[t][f'tpr@{ALPHA}']:.2f}" for t in pt))
    print(r["_top_independent_matches"])
    for k, v in o["sweeps"].items():
        print(k, [(s["value"], round(s["phash_tpr"], 2), round(s["rpf_tpr"], 2), round(s["rpf256_tpr"], 2), round(s["ssim_mean"], 2)) for s in v])
