"""Render every figure of the manuscript from the JSON results (vector PDF + PNG preview).

Palette: the validated categorical order of the dataviz reference palette
(blue, orange, aqua, yellow, ...), light mode, assigned in fixed order; every
series also carries a distinct marker so identity never depends on colour.
"""

from __future__ import annotations

import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from common import FIGURES, RESULTS  # noqa: E402

S1, S2, S3, S4, S5, S6 = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"
BLUE_RAMP = {"300": "#6aabf1", "450": "#257de0", "550": "#1b64be", "700": "#0e3d7e"}
INK, INK2, GRID = "#191919", "#666666", "#e3e3e3"
ONE_COL, TWO_COL = 3.3, 6.45   # IEEE Access: column 3.36 in, text width 6.99 in

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 7.2, "axes.titlesize": 7.4, "axes.labelsize": 7.2,
    "xtick.labelsize": 6.6, "ytick.labelsize": 6.6, "legend.fontsize": 6.6,
    "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "text.color": INK, "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "xtick.major.size": 2.5, "ytick.major.size": 2.5, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.5, "grid.linestyle": "-", "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "lines.linewidth": 1.4, "lines.markersize": 4.2, "pdf.fonttype": 42,
    "savefig.dpi": 300, "axes.axisbelow": True,
})


def load(name):
    with open(os.path.join(RESULTS, name)) as fh:
        return json.load(fh)


def save(fig, name):
    fig.savefig(os.path.join(FIGURES, name + ".pdf"), bbox_inches="tight", pad_inches=0.02)
    fig.savefig(os.path.join(FIGURES, name + ".png"), bbox_inches="tight", pad_inches=0.02, dpi=200)
    plt.close(fig)


CODE_LABELS = {
    "T0_exact": "Exact copy", "T1a_comments": "T1 comments edited", "T1b_relayout": "T1 re-layout",
    "T2a_rename": "T2 identifiers renamed", "T2b_rename_literals": "T2 renamed + literals",
    "T3a_insert": "T3 15% stmts inserted", "T3b_delete": "T3 15% stmts deleted",
    "T3c_reorder": "T3 definitions reordered", "T3d_heavy": "T3 combined (heavy)",
    "P_partial40": "40% excerpt in host", "P_partial15": "15% excerpt in host",
    "P_padding": "Whole file inside host"}
TEXT_LABELS = {
    "X0_exact": "Exact copy", "X1_format": "Re-formatted", "X2_syn20": "20% synonyms",
    "X3_syn40": "40% synonyms", "X4_shuffle": "Sentences shuffled", "X5_insdel15": "15% words ins./del.",
    "X6_partial40": "40% excerpt in host", "X7_partial15": "15% excerpt in host", "X8_heavy": "Combined (heavy)"}
IMG_LABELS = {
    "I0_exact": "Exact copy", "I1_jpeg90": "JPEG q90", "I2_jpeg50": "JPEG q50", "I3_resize50": "Downscale 50%",
    "I4_resize200": "Upscale 200%", "I5_crop10": "Centre crop 90%", "I6_crop20_off": "Off-centre crop 80%",
    "I7_rotate5": "Rotate ±5°", "I8_bright_contrast": "Brightness/contrast", "I9_hue": "Hue shift",
    "I10_gray": "Greyscale", "I11_noise": "Gaussian noise σ=12", "I12_watermark": "Watermark overlay",
    "I13_mirror": "Mirror", "I14_screenshot": "Screenshot frame", "I15_combo": "Crop+scale+bright+JPEG"}


def dot_panel(ax, per_method, labels, title, show_y=True):
    """Cleveland dot plot: one row per transformation, one marker per method (TPR at 1% FPR)."""
    keys = list(labels)
    y = np.arange(len(keys))[::-1]
    n = len(per_method)
    offs = np.linspace(-0.22, 0.22, n) if n > 1 else [0]
    for (name, (res, color, marker)), off in zip(per_method.items(), offs):
        pt = res["per_transform"]
        vals = np.array([pt[k]["tpr@0.01"] for k in keys])
        lo = np.array([pt[k]["ci@0.01"][0] for k in keys])
        hi = np.array([pt[k]["ci@0.01"][1] for k in keys])
        ax.hlines(y + off, lo, hi, color=color, lw=0.8, alpha=0.9, zorder=2)
        ax.scatter(vals, y + off, s=17, color=color, marker=marker, zorder=3, label=name,
                   edgecolors="white", linewidths=0.6)
    ax.set_yticks(y)
    ax.set_yticklabels([labels[k] for k in keys] if show_y else [])
    ax.set_xlim(-0.03, 1.03)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_xticklabels(["0", ".25", ".5", ".75", "1"])
    ax.set_ylim(-0.6, len(keys) - 0.4)
    ax.grid(axis="y", visible=False)
    ax.set_title(title, loc="left", color=INK, fontweight="bold")
    ax.set_xlabel("TPR at 1% FPR (95% CI)")


def fig_detection():
    c, t, im = load("exp1_code.json")["results"], load("exp1_text.json")["results"], load("exp1_image.json")["results"]
    fig, axs = plt.subplots(1, 3, figsize=(TWO_COL, 3.35), gridspec_kw={"wspace": 1.05})
    dot_panel(axs[0], {"OutShine-code": (c["outshine_code"], S1, "o"), "Winnowing Jaccard": (c["jaccard"], S2, "s"),
                       "Canonical SHA-256": (c["canon_sha256"], S3, "^"), "Raw SHA-256": (c["raw_sha256"], S4, "D")},
              CODE_LABELS, "(a) Source code (CPython stdlib)")
    dot_panel(axs[1], {"OutShine-text": (t["outshine_text"], S1, "o"), "Shingle Jaccard": (t["jaccard"], S2, "s"),
                       "SimHash-64": (t["simhash"], S3, "^"), "Raw SHA-256": (t["raw_sha256"], S4, "D")},
              TEXT_LABELS, "(b) Text (Reuters-21578)")
    dot_panel(axs[2], {"OutShine-image": (im["outshine_image"]["photo"], S1, "o"), "pHash-64": (im["phash"]["photo"], S2, "s"),
                       "dHash-64": (im["dhash"]["photo"], S3, "^"), "Raw SHA-256": (im["raw_sha256"]["photo"], S4, "D")},
              IMG_LABELS, "(c) Photographs (flowers)")
    handles = [Line2D([], [], color=col, marker=m, ls="", markersize=4.5) for col, m in
               [(S1, "o"), (S2, "s"), (S3, "^"), (S4, "D")]]
    fig.legend(handles, ["OutShine (proposed)", "Strongest similarity baseline (Jaccard / Jaccard / pHash-64)",
                         "Second baseline (canonical SHA-256 / SimHash-64 / dHash-64)", "Raw SHA-256 (white-paper design)"],
               loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.06))
    fig.subplots_adjust(bottom=0.2, left=0.12, right=0.99, top=0.93)
    save(fig, "fig_detection")


def fig_image_sweeps():
    sw = load("exp1_image.json")["sweeps"]
    spec = [("rotate", "Rotation (degrees)", None), ("crop_keep", "Side kept by off-centre crop", "rev"),
            ("jpeg_q", "JPEG quality", "rev"), ("noise_sigma", "Gaussian noise σ", None)]
    fig, axs = plt.subplots(2, 2, figsize=(ONE_COL, 2.85), sharey=True, gridspec_kw={"hspace": 0.62, "wspace": 0.12})
    for ax, (key, xl, rev) in zip(axs.flat, spec):
        rows = sw[key]
        x = [r["value"] for r in rows]
        for idx, col, m, lab in [("rpf256_tpr", S1, "o", "RPF-256 (OutShine)"), ("phash_tpr", S2, "s", "pHash-64"),
                                 ("rpf_tpr", S3, "^", "RPF-64")]:
            ax.plot(x, [r[idx] for r in rows], color=col, marker=m, label=lab, markeredgecolor="white",
                    markeredgewidth=0.5, ms=3.8)
        if rev:
            ax.invert_xaxis()
        ax.set_xlabel(xl)
        ax.set_ylim(-0.04, 1.04)
    axs[0, 0].set_ylabel("Detection rate")
    axs[1, 0].set_ylabel("Detection rate")
    axs[0, 0].set_xlim(-0.5, 10.5)
    axs[1, 0].legend(loc="lower left", handlelength=1.6, borderaxespad=0.2)
    save(fig, "fig_image_sweeps")


def fig_gossip():
    g = load("exp3_consensus.json")["gossip"]
    fig, axs = plt.subplots(1, 2, figsize=(ONE_COL, 1.75), gridspec_kw={"wspace": 0.42})
    for ax, size, title in [(axs[0], 1024, "(a) 1 KB message"), (axs[1], 262144, "(b) 256 KB block")]:
        rows = [r for r in g if r["bytes"] == size]
        ns = sorted({r["n"] for r in rows})
        series = [("direct", "Direct broadcast", S2, "s", "-")] + [
            (str(d), f"Gossip D={d}", BLUE_RAMP[k], "o", "-") for d, k in [(4, "300"), (8, "450"), (12, "700")]]
        for mode, lab, col, m, ls in series:
            ys = [next(r["t100_ms"] for r in rows if r["n"] == n and r["mode"] == mode) / 1000 for n in ns]
            ax.plot(ns, ys, color=col, marker=m, ls=ls, label=lab, ms=3.5, markeredgecolor="white",
                    markeredgewidth=0.5)
        ax.set_xscale("log", base=2)
        ax.set_yscale("log")
        ax.set_xticks(ns)
        ax.set_xticklabels([str(n) for n in ns])
        ax.set_xlabel("Nodes")
        ax.set_title(title, loc="left", fontweight="bold")
        ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    axs[0].set_yticks([0.1, 0.2, 0.3, 0.4])
    axs[0].set_yticklabels(["0.1", "0.2", "0.3", "0.4"])
    axs[1].set_yticks([0.3, 1, 3, 10, 30])
    axs[1].set_yticklabels(["0.3", "1", "3", "10", "30"])
    axs[0].set_ylabel("Time to reach all nodes (s)")
    h, l = axs[1].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, bbox_to_anchor=(0.5, -0.2), handlelength=1.4, columnspacing=0.9)
    save(fig, "fig_gossip")


def fig_pbft():
    p = load("exp3_consensus.json")["pbft"]
    fig, axs = plt.subplots(1, 2, figsize=(ONE_COL, 1.8), sharey=True, gridspec_kw={"wspace": 0.12})
    for ax, sc, title in [(axs[0], "regional", "(a) Regional (Asia)"), (axs[1], "global", "(b) Global")]:
        for dis, lab, col, m in [("direct", "Direct dissemination", S2, "s"), ("gossip", "Gossip mesh D=8", S1, "o")]:
            rows = sorted([r for r in p if r["scenario"] == sc and r["dissemination"] == dis and r["block_txs"] == 500],
                          key=lambda r: r["n"])
            ax.plot([r["n"] for r in rows], [r["latency_ms_p50"] / 1000 for r in rows], color=col, marker=m,
                    label=lab, ms=3.5, markeredgecolor="white", markeredgewidth=0.5)
            ax.fill_between([r["n"] for r in rows], [r["latency_ms_p50"] / 1000 for r in rows],
                            [r["latency_ms_p95"] / 1000 for r in rows], color=col, alpha=0.12, lw=0)
        ax.set_xlabel("Validators N")
        ax.set_title(title, loc="left", fontweight="bold")
        ax.set_xticks([4, 16, 31, 46, 64, 100])
    axs[0].set_ylabel("Commit latency (s)")
    axs[0].legend(loc="upper left", handlelength=1.5, borderaxespad=0.1)
    save(fig, "fig_pbft")


def fig_faults():
    f = load("exp3_consensus.json")["faults"]
    fig, ax = plt.subplots(figsize=(ONE_COL, 1.75))
    for n, col, m in [(16, S1, "o"), (31, S2, "s")]:
        rows = [r for r in f if r["n"] == n and isinstance(r["crashed"], int)]
        ok = [r for r in rows if r["committed_fraction"] > 0]
        bad = [r for r in rows if r["committed_fraction"] == 0]
        ax.plot([r["crashed"] for r in ok], [r["latency_ms_p50"] / 1000 for r in ok], color=col, marker=m,
                label=f"N={n} (f={ok[0]['f']})", ms=3.5, markeredgecolor="white", markeredgewidth=0.5)
        for r in bad:
            ax.annotate("no quorum", (r["crashed"], 0.95), ha="center", fontsize=6, color=INK2)
            ax.plot([r["crashed"]], [0.9], marker="x", color=col, ms=5, mew=1.2)
    ax.set_xlabel("Crashed backup replicas")
    ax.set_ylabel("Commit latency (s)")
    ax.set_ylim(0, 1.05)
    ax.legend(loc="upper left", handlelength=1.5)
    save(fig, "fig_faults")


def fig_gas():
    g = load("exp4_contract.json")["gas"]
    fig, axs = plt.subplots(1, 2, figsize=(ONE_COL, 1.75), gridspec_kw={"wspace": 0.45})
    t = sorted(int(k) for k in g["reveal_by_threshold"])
    axs[0].plot(t, [g["reveal_by_threshold"][str(k)] / 1000 for k in t], color=S1, marker="o", ms=3.5,
                markeredgecolor="white", markeredgewidth=0.5)
    axs[0].axhline(g["commit"] / 1000, color=INK2, lw=1.0, ls=(0, (6, 4)))
    axs[0].text(7, g["commit"] / 1000 + 12, f"commit {g['commit'] / 1000:.1f}k", ha="right", fontsize=6, color=INK2)
    axs[0].set_ylim(0, 360)
    axs[0].set_xticks(t)
    axs[0].set_xlabel("Committee threshold t")
    axs[0].set_ylabel("Gas (thousands)")
    axs[0].set_title("(a) Reveal + mint", loc="left", fontweight="bold")
    vf = g["verify_file"]
    axs[1].plot([v["depth"] for v in vf], [v["tx_gas"] / 1000 for v in vf], color=S1, marker="o", ms=3,
                markeredgecolor="white", markeredgewidth=0.4)
    axs[1].set_xlabel("Merkle depth ⌈log₂ n⌉")
    axs[1].set_title("(b) verifyFile tx", loc="left", fontweight="bold")
    axs[1].set_ylim(0, 65)
    axs[1].set_ylabel("Gas (thousands)")
    axs[1].set_xticks([0, 5, 10, 15, 20])
    save(fig, "fig_gas")


def fig_committee():
    rows = load("exp4_contract.json")["committee"]["rows"]
    cfgs = [(4, 3, S4, "D"), (7, 5, S3, "^"), (16, 11, S2, "s"), (31, 21, S1, "o")]
    fig, axs = plt.subplots(1, 2, figsize=(ONE_COL, 1.85), sharey=True, gridspec_kw={"wspace": 0.12})
    for ax, key, title in [(axs[0], "p_forge", "(a) Forged attestation"), (axs[1], "p_censor", "(b) Censorship")]:
        for m, t, col, mk in cfgs:
            rs = [r for r in rows if r["m"] == m and r["t"] == t]
            xs = [r["beta"] for r in rs]
            ys = [max(r[key], 1e-12) for r in rs]
            ax.plot(xs, ys, color=col, marker=mk, ms=3, label=f"m={m}, t={t}", markeredgecolor="white",
                    markeredgewidth=0.4)
        ax.set_yscale("log")
        ax.set_ylim(1e-10, 1.5)
        ax.set_xlabel("Corrupt fraction β")
        ax.set_title(title, loc="left", fontweight="bold")
    axs[0].set_ylabel("Probability")
    axs[1].legend(loc="lower right", handlelength=1.3, borderaxespad=0.1)
    save(fig, "fig_committee")


def fig_design_collisions():
    from PIL import Image
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    import image_transforms as it
    pairs = [(506, 61), (498, 263), (540, 624)]
    fig, axs = plt.subplots(2, 3, figsize=(ONE_COL, 1.75), gridspec_kw={"hspace": 0.08, "wspace": 0.05})
    for j, (a, b) in enumerate(pairs):
        for i, s in enumerate((a, b)):
            ax = axs[i, j]
            ax.imshow(it.synthetic_design(s).resize((300, 225)))
            ax.set_xticks([])
            ax.set_yticks([])
            for sp in ax.spines.values():
                sp.set_visible(False)
            ax.grid(False)
    axs[0, 0].set_ylabel("Registered", fontsize=6.6)
    axs[1, 0].set_ylabel("Independent", fontsize=6.6)
    save(fig, "fig_design_collisions")


if __name__ == "__main__":
    for f in (fig_detection, fig_image_sweeps, fig_gossip, fig_pbft, fig_faults, fig_gas, fig_committee,
              fig_design_collisions):
        f()
        print("ok", f.__name__)
