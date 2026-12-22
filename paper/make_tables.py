"""Write the tables of the supplementary material (paper/tables/*.tex) from the JSON results.

Run from any directory:  python paper/make_tables.py
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES, OUT = HERE.parent / "results", HERE / "tables"
A = "0.02"
load = lambda n: json.loads((RES / n).read_text())
pct = lambda x, d=1: f"{100 * x:.{d}f}"
num = lambda x: f"{x:,.0f}"
CODE = {"T0_exact": "exact copy", "T1a_comments": "comments edited", "T1b_relayout": "re-laid out", "T2a_rename": "identifiers renamed",
        "T2b_rename_literals": "renamed, literals changed", "T3a_insert": "15\\% statements inserted", "T3b_delete": "15\\% statements deleted",
        "T3c_reorder": "definitions reordered", "T3d_heavy": "all of these combined", "P_partial40": "40\\% excerpt in a host",
        "P_partial15": "15\\% excerpt in a host", "P_padding": "whole module in a host"}
TEXT = {"X0_exact": "exact copy", "X1_format": "reformatted", "X2_syn20": "20\\% synonyms", "X3_syn40": "40\\% synonyms",
        "X4_shuffle": "sentences shuffled", "X5_insdel15": "15\\% words inserted or deleted", "X6_partial40": "40\\% excerpt in another story",
        "X7_partial15": "15\\% excerpt in another story", "X8_heavy": "all of these combined"}
IMG = {"I0_exact": "exact copy", "I1_jpeg90": "JPEG quality 90", "I2_jpeg50": "JPEG quality 50", "I3_resize50": "downscale 50\\%",
       "I4_resize200": "upscale 200\\%", "I5_crop10": "central crop, 90\\% of each side", "I6_crop20_off": "off-center crop, 80\\% of each side",
       "I7_rotate5": "rotation by $\\pm5^\\circ$", "I8_bright_contrast": "brightness and contrast", "I9_hue": "hue shift", "I10_gray": "grayscale",
       "I11_noise": "Gaussian noise ($\\sigma=12$)", "I12_watermark": "text watermark", "I13_mirror": "mirror image",
       "I14_screenshot": "screenshot with frame", "I15_combo": "crop, rescale, brightness, JPEG"}


def write(name: str, cols: str, head: list[str], rows: list, note: str = "") -> None:
    """rows: lists of cells, or None for a rule."""
    body = "\n".join("\\midrule" if r is None else " & ".join(str(c) for c in r) + "\\\\" for r in rows)
    OUT.mkdir(exist_ok=True)
    (OUT / f"{name}.tex").write_text("\\begin{tabular}{@{}" + cols + "@{}}\n\\toprule\n" + "\n".join(head) + "\n\\midrule\n" + body + "\n\\bottomrule\n\\end{tabular}\n")


def per_attack(name, labels, methods, corner):
    """methods: (header, result dictionary of evaluate_queries)."""
    bold = lambda s: "\\textbf{" + s + "}"
    head = [bold(corner) + " & " + " & ".join(bold(h) for h, _ in methods) + "\\\\"]
    tpr = lambda r, k: r["per_transform"][k][f"tpr@{A}"] if "per_transform" in r else r["tpr"][k]
    rows = [[lab] + [pct(tpr(r, k)) for _, r in methods] for k, lab in labels.items()]
    fpr = lambda r: r["thresholds"][A] if "thresholds" in r else {"test_fpr": r["fpr"], "test_fpr_ci": r["fpr_ci"]}
    rows += [None, ["measured FPR"] + [pct(fpr(r)["test_fpr"]) for _, r in methods],
             ["\\quad 95\\% interval"] + ["--".join(pct(x) for x in fpr(r)["test_fpr_ci"]) for _, r in methods],
             ["AUC"] + [f"{r.get('auc_all', r.get('auc')):.3f}" for _, r in methods]]
    write(name, "l" + "r" * len(methods), head, rows)


def code_tables():
    c, j = load("exp1_code.json"), load("exp7_tools.json")["attacks"]["results"]
    r = c["results"]
    per_attack("code", CODE, [("OutShine", r["oracle"]), ("no anchors", r["oracle_lexical"]), ("normalized", r["normalised"]), ("raw", r["raw"]),
                              ("anchors", r["anchors"]), ("Jaccard", r["jaccard"]), ("JPlag", j["jplag_avg"]), ("+merging", j["jplag_merge_avg"]),
                              ("Dolos", j["dolos_sim"]), ("canon.\\ hash", r["canon_sha256"])], "Transformation")
    s = c["sensitivity"]
    write("sens_code", "lccc", [" & $w=4$ & $w=8$ & $w=16$\\\\"],
          [[f"$k={k}$"] + [f"{s[f'k{k}_w{w}']['auc_all']:.3f} / {pct(s[f'k{k}_w{w}']['tpr_mean'])}" for w in (4, 8, 16)] for k in (5, 8, 12, 16, 24)])


def text_tables():
    t = load("exp1_text.json")
    r = t["results"]
    per_attack("text", TEXT, [("OutShine", r["oracle"]), ("shingles", r["oracle_lexical"]), ("anchors", r["anchors"]), ("Jaccard", r["jaccard"]),
                              ("SimHash", r["simhash"]), ("canon.\\ hash", r["canon_sha256"])], "Transformation")
    write("sens_text", "lrrr", ["\\textbf{Shingle length} & \\textbf{AUC} & \\textbf{Mean detection (\\%)} & \\textbf{FPR (\\%)}\\\\"],
          [[k[1:], f"{v['auc_all']:.3f}", pct(v["tpr_mean"]), pct(v["test_fpr"])] for k, v in t["sensitivity"].items()])


def image_table():
    im, geo = load("exp1_image.json")["results"], load("exp10_geometry.json")["results"]
    per_attack("image", IMG, [("dHash", im["dhash"]["photo"]), ("pHash", im["phash"]["photo"]), ("RPF", geo["photo"]["rpf"]), ("geometry", geo["photo"]["geometry"]),
                              ("OutShine", geo["photo"]["fused"]), ("RPF", geo["design"]["rpf"]), ("geometry", geo["design"]["geometry"]), ("OutShine", geo["design"]["fused"])], "Attack")


def student_table():
    ir = load("exp7_tools.json")["irplag"]["results"]
    names = {"oracle": "OutShine", "oracle_lexical": "OutShine without anchors", "anchors": "anchors only", "normalised": "normalized tokens only", "raw": "raw text only",
             "dolos_sim": "Dolos, similarity", "dolos_cover": "Dolos, coverage", "jplag_avg": "JPlag, average", "jplag_max": "JPlag, maximum",
             "jplag_merge_avg": "JPlag, average, merging", "jplag_norm_avg": "JPlag, average, normalization"}
    lv = ["L1", "L2", "L3", "L4", "L5", "L6"]
    write("irplag", "l" + "r" * 10, ["\\textbf{Method} & \\textbf{AUC} & \\textbf{FPR} & \\textbf{Detected} & \\textbf{95\\% interval} & " + " & ".join(f"\\textbf{{{x}}}" for x in lv) + "\\\\"],
          [[lab, f"{ir[k]['auc']:.3f}", pct(ir[k]["fpr_leave_one_out"]), pct(ir[k]["tpr"]), "--".join(pct(x) for x in ir[k]["tpr_ci"])] + [pct(ir[k]["tpr_by_level"][l], 0) for l in lv] for k, lab in names.items()])


def growth_table():
    rows, last = [], None
    for r in load("exp6_scale.json")["growth"]:
        if last not in (None, r["alpha"]):
            rows.append(None)
        last = r["alpha"]
        cell = lambda k: [pct(r[k]["project_fpr"]["rate"])] + [pct(r[k]["detected"][q]["rate"], 0) for q in ("renaming (T2a)", "heavy edits (T3d)", "40% copied into a host")]
        rows.append([f"{100 * r['alpha']:.0f}\\%", r["registry_projects"], num(r["registry_files"])] + cell("file_rule_fixed") + cell("file_rule_recalibrated") + cell("pooled_fixed") + cell("pooled_recalibrated"))
    group = " & ".join(f"\\multicolumn{{4}}{{c}}{{\\textbf{{{x}}}}}" for x in ("File by file, fixed", "File by file, following", "Pooled, fixed", "Pooled, following (OutShine)"))
    write("growth", "lrr" + "rrrr" * 4, [" & & & " + group + "\\\\", "$\\alpha$ & projects & files & " + " & ".join(["FPR & T2 & T3 & 40\\%"] * 4) + "\\\\"], rows)


def ablation_tables():
    d = load("exp6_ablation.json")
    kinds = ["re-layout (T1b)", "renaming (T2a)", "heavy edits (T3d)", "whole copy in a host", "40% copied into a host"]
    head = "\\textbf{FPR} & \\textbf{T1} & \\textbf{T2} & \\textbf{T3} & \\textbf{Hidden} & \\textbf{40\\%}\\\\"
    names = {"normalised only": "normalized tokens only", "no normalised tokens": "no normalized tokens", "raw only": "raw text only"}
    order = sorted(d["variants"], key=lambda r: r["variant"] != "complete")
    write("ablation", "lrrrrrr", ["\\textbf{Variant} & " + head],
          [[names.get(r["variant"], r["variant"]), pct(r["fpr"]["mean"])] + [pct(r["detected"][k]["mean"], 0) for k in kinds] for r in order])
    write("calibration_size", "rrrrrrrr", ["$n_c$ & \\textbf{Bound} & " + head],
          [[r["calibration"], pct(r["bound"]), pct(r["fpr"]["mean"])] + [pct(r["detected"][k]["mean"], 0) for k in kinds] for r in d["calibration_size"]])


def mutant_table():
    m = load("contract_mutants.json")
    short = lambda x: x["scenario"].replace("test_", "").replace("_", " ") if x["scenario"] else "--"
    inv = {"invariant_no_hostile_action_succeeds": "no hostile call succeeds", "invariant_records_are_consistent": "records and balance", "invariant_quorum_rule": "quorum rule",
           "testFuzz_leaf_binds_every_field": "leaf encoding"}
    write("mutants", "lll", ["\\textbf{Removed or weakened} & \\textbf{Scenario test that fails first} & \\textbf{Property that fails}\\\\"],
          [[r["mutant"].replace("%", "\\%").replace("t > m/2", "$t>m/2$"), short(r), ", ".join(inv.get(f, f) for f in r["foundry"]) or "--"] for r in m["rows"]])


def fee_table():
    f = load("exp4_contract.json")["fees"]["rows"]
    write("fees", "lrrr", ["\\textbf{Network} & \\textbf{Token price (US\\$)} & \\textbf{Gas price (gwei)} & \\textbf{Fee (US\\$)}\\\\"],
          [[r["network"].split(" (")[0], num(r["token_usd"]) if r["token_usd"] >= 1 else f"{r['token_usd']:.2f}", f"{r['gwei']:g}", f"{r['usd_per_registration']:.3f}"] for r in f])


def text_rules_table():
    """Which independent stories remain if a shared passage of n words excludes a story?  Averages over random splits."""
    text, llm = load("exp1_text.json")["results"], load("exp11_llm.json")
    (all_,), (clean,) = llm["results"]["text"].values(), llm["without_reuse"]["text"].values()
    row = lambda name, excluded, r, x: [name, excluded, pct(r["fpr"]["mean"])] + [pct(r["tpr"][k]["mean"], 0) for k in ("X3_syn40", "X7_partial15", "X8_heavy")] + [
        pct(x[f"splits@{A}"]["tpr_mean"], 0)]
    rules = sorted(text["_without_reuse"].items(), key=lambda kv: -int(kv[0].split()[0]))
    write("text_rules", "lrrrrrr", ["\\textbf{Passage} & \\textbf{Left out} & \\textbf{FPR} & \\textbf{Synonyms} & \\textbf{15\\%} & \\textbf{Combined} & \\textbf{Rewritten}\\\\"],
          [row("none", 0, text["_resplit"], all_["oracle"])] + [row(rule, u["excluded"], u["resplit"], clean[rule]["oracle"]) for rule, u in rules])


def rewriting_tables():
    llm = load("exp11_llm.json")["results"]
    label = {"oracle": "OutShine", "oracle_lexical": "OutShine without anchors", "oracle_plus_embedding": "OutShine with embedding", "anchors": "anchors only",
             "shingles": "shingles only", "normalised": "normalized tokens only", "raw": "raw text only", "jaccard": "Jaccard", "embedding": "embedding only",
             "jplag": "JPlag", "dolos": "Dolos", "raw_sha256": "SHA-256"}
    for kind in ("text", "code"):
        (res,) = llm[kind].values()
        near = lambda x: "--" if x["nearest_is_source"] is None else pct(x["nearest_is_source"], 0)
        write("llm_" + kind, "lrrrr", ["\\textbf{Method} & $\\alpha=5\\%$ & $\\alpha=2\\%$ & $\\alpha=1\\%$ & \\textbf{Source}\\\\"],
              [[lab] + [pct(res[k][f"tpr@{a}"], 0) for a in ("0.05", "0.02", "0.01")] + [near(res[k])] for k, lab in label.items() if k in res])


def rewriting_summary():
    """The table in the article: averages over random splits of the independent works."""
    llm = load("exp11_llm.json")["results"]
    (story,), (module,) = llm["text"].values(), llm["code"].values()
    cell = lambda res, k, a: pct(res[k][f"splits@{a}"]["tpr_mean"], 0) if k in res else "--"
    near = lambda res, k: pct(res[k]["nearest_is_source"], 0) if k in res else "--"
    label = {"oracle": "\\textbf{OutShine}", "oracle_lexical": "OutShine without anchors", "jaccard": "Jaccard", "dolos": "Dolos", "jplag": "JPlag",
             "embedding": "Embedding (MiniLM)", "oracle_plus_embedding": "OutShine with embedding"}
    write("rewriting", "lrrrrrr", ["& \\multicolumn{3}{c}{\\textbf{Stories}} & \\multicolumn{3}{c@{}}{\\textbf{Modules}}\\\\\n\\cmidrule(lr){2-4}\\cmidrule(l){5-7}\n"
                                   "\\textbf{Method} & $5\\%$ & $2\\%$ & \\textbf{Src.} & $5\\%$ & $2\\%$ & \\textbf{Src.}\\\\"],
          [[lab] + [cell(story, k, "0.05"), cell(story, k, A), near(story, k), cell(module, k, "0.05"), cell(module, k, A), near(module, k)] for k, lab in label.items()])


def main():
    for f in (rewriting_summary, code_tables, text_tables, text_rules_table, image_table, student_table, growth_table, ablation_tables, mutant_table, fee_table, rewriting_tables):
        try:
            f()
        except (FileNotFoundError, KeyError) as e:
            print(f"skipped {f.__name__}: {e!r}")
    print("wrote", ", ".join(sorted(p.name for p in OUT.glob("*.tex"))))


if __name__ == "__main__":
    main()
