"""Compare the numbers quoted in the article with the JSON results.

Every entry formats a sentence fragment from results/ and requires that it occurs literally in the assembled
article or supplement.  Run after assemble.py:  python paper/check_numbers.py
"""

from __future__ import annotations

import json
import re
import statistics as st
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
load = lambda n: json.loads((HERE.parent / "results" / n).read_text())
A = "0.02"


def r(x: float, d: int = 0) -> str:
    """Conventional rounding (half up) with a fixed number of decimals."""
    return str(Decimal(repr(round(x, 9))).quantize(Decimal(1).scaleb(-d), ROUND_HALF_UP))


pct = lambda x, d=1: r(100 * x, d)
num = lambda x: f"{int(Decimal(repr(x)).quantize(Decimal(1), ROUND_HALF_UP)):,}"


def fragments():
    code, text, tools = load("exp1_code.json")["results"], load("exp1_text.json")["results"], load("exp7_tools.json")
    j, ir = tools["attacks"]["results"], tools["irplag"]
    tpr = lambda x, k, a=A: x["per_transform"][k][f"tpr@{a}"]
    fpr = lambda x, a=A: x["thresholds"][a]["test_fpr"]
    # ---------------------------------------------------------------- code
    cols = [code["raw_sha256"], code["jaccard"], j["dolos_sim"], j["jplag_avg"], code["oracle"]]
    short = lambda x: r(100 * x, 1).removesuffix(".0") if x in (0, 1) else pct(x)
    for label, ks in (("Exact copy", ["T0_exact"]), ("Comments, layout (Type 1)", ["T1a_comments", "T1b_relayout"]), ("Renaming, literals (Type 2)", ["T2a_rename", "T2b_rename_literals"]),
                      ("One kind of Type 3 edit", ["T3a_insert", "T3b_delete", "T3c_reorder"]), ("All edits combined", ["T3d_heavy"]), ("Whole module in a host", ["P_padding"]),
                      ("40\\% excerpt in a host", ["P_partial40"]), ("15\\% excerpt in a host", ["P_partial15"])):
        v = [short(st.mean(tpr(c, k) for k in ks)) for c in cols]
        yield label + " & " + " & ".join(v[:-1]) + f" & \\textbf{{{v[-1]}}}"
    yield "Measured FPR & " + " & ".join(pct(fpr(c)) for c in cols[:-1]) + f" & \\textbf{{{pct(fpr(cols[-1]))}}}"
    lo, hi = code["oracle"]["thresholds"][A]["test_fpr_ci"]
    yield f"measured FPR of {pct(fpr(code['oracle']))}\\% (95\\% interval {pct(lo)}\\%--{pct(hi)}\\%)"
    s = code["_resplit"]
    yield f"Over {s['repeats']} random splits of the independent modules, the measured FPR is {pct(s['fpr']['mean'])}\\% on average with a standard deviation of {pct(s['fpr']['sd'])} points"
    # ---------------------------------------------------------------- documents
    t = text["oracle"]
    assert all(tpr(t, k) == 1 for k in ("X0_exact", "X1_format", "X2_syn20", "X4_shuffle", "X5_insdel15"))
    yield f"and {pct(tpr(t, 'X6_partial40'))}\\% of the 40\\% excerpts, at an FPR of {pct(fpr(t))}\\%"
    yield f"({pct(tpr(t, 'X3_syn40'), 0)}\\% detected), 15\\% excerpts ({pct(tpr(t, 'X7_partial15'), 0)}\\%), and a combination of all operators ({pct(tpr(t, 'X8_heavy'), 0)}\\%)"
    yield f"with $\\alpha=5\\%$ they are {pct(tpr(t, 'X3_syn40', '0.05'), 0)}\\%, {pct(tpr(t, 'X7_partial15', '0.05'), 0)}\\% and {pct(tpr(t, 'X8_heavy', '0.05'), 0)}\\%"
    yield f"plain Jaccard similarity is better ({pct(tpr(text['jaccard'], 'X3_syn40'), 0)}\\%), and so is the oracle without its anchor view ({pct(tpr(text['oracle_lexical'], 'X3_syn40'), 0)}\\%)"
    s = text["_resplit"]
    yield (f"Averaged over {s['repeats']} random splits of the independent stories, these rates are only "
           f"{pct(s['tpr']['X3_syn40']['mean'], 0)}\\%, {pct(s['tpr']['X7_partial15']['mean'], 0)}\\% and {pct(s['tpr']['X8_heavy']['mean'], 0)}\\%")
    w = text["_without_reuse"]["10 words"]
    assert all(tpr(w["result"], k) == 1 for k in t["per_transform"] if k != "X7_partial15")
    yield (f"If the {w['excluded']} stories that share ten consecutive words with a registered story are left out, the oracle finds all copies at $\\alpha=2\\%$ "
           f"except {pct(1 - tpr(w['result'], 'X7_partial15'), 0)}\\% of the 15\\% excerpts")
    c6 = load("exp6_scale.json")["config"]
    yield f"This rule excludes {c6['verbatim_reuse']} of {c6['calibration'] + c6['test']} packages"
    # ---------------------------------------------------------------- student programs
    q, L = ir["results"], ir["levels"]
    lo, hi = q["oracle"]["tpr_ci"]
    yield f"OutShine detects {pct(q['oracle']['tpr'])}\\% of the plagiarized programs (95\\% interval {pct(lo)}\\%--{pct(hi)}\\%), Dolos {pct(q['dolos_sim']['tpr'])}\\% and JPlag {pct(q['jplag_avg']['tpr'])}\\%"
    yield f"finds {pct(q['jplag_norm_avg']['tpr'])}\\%"
    high = lambda k: sum(q[k]["tpr_by_level"][l] * L[l] for l in ("L4", "L5", "L6"))
    n = sum(L[l] for l in ("L4", "L5", "L6"))
    yield f"the oracle still finds {pct(high('oracle') / n, 0)}\\%, Dolos {pct(high('dolos_sim') / n, 0)}\\% and JPlag a single one of {n} programs"
    assert round(high("jplag_avg")) == 1
    yield f"the oracle drops to {pct(q['oracle_lexical']['tpr'])}\\%"
    c105 = lambda k: round(q[k]["fpr_leave_one_out"] * ir["n_independent"])
    yield f"OutShine flags {c105('oracle')} of {ir['n_independent']}, Dolos {c105('dolos_sim')} and JPlag {c105('jplag_avg')}"
    yield f"is {r(q['oracle']['auc'], 2)} for OutShine, {r(q['dolos_sim']['auc'], 2)} for Dolos and {r(q['jplag_avg']['auc'], 2)} for JPlag"
    # ---------------------------------------------------------------- growth of the registry
    g6 = load("exp6_scale.json")
    g, c6 = g6["divisions"], g6["config"]
    f = lambda n, k: g[k]["project_fpr"][g[k]["sizes"].index(n)]["mean"]
    det = lambda n, k, q_: g[k]["detected"][q_][g[k]["sizes"].index(n)]["mean"]
    yield (f"averages over {num(g['pooled_fixed']['divisions'])} random divisions of the {c6['calibration_independent'] + c6['test_independent']} independent packages "
           f"into {c6['calibration_independent']} calibration and {c6['test_independent']} test packages")
    yield (f"the FPR rises from {pct(f(25, 'pooled_fixed'))}\\% to {pct(f(400, 'pooled_fixed'))}\\% at 400 packages, and to {pct(f(400, 'file_rule_fixed'))}\\%")
    rec = [f(n, "pooled_recalibrated") for n in g["pooled_recalibrated"]["sizes"]]
    yield f"stays between {pct(min(rec))}\\% and {pct(max(rec))}\\%"
    yield f"At 400 packages it finds only {pct(det(400, 'file_rule_recalibrated', 'heavy edits (T3d)'), 0)}\\% of heavily edited copies"
    yield f"with the {num(c6['registry_files'])} registered files. The pooled score finds {pct(det(400, 'pooled_recalibrated', 'heavy edits (T3d)'), 0)}\\% of them"
    assert all(det(400, "pooled_recalibrated", k) > 0.995 for k in ("re-layout (T1b)", "renaming (T2a)", "whole copy in a host"))
    yield f"detection falls from {pct(det(25, 'pooled_recalibrated', '40% copied into a host'), 0)}\\% to {pct(det(400, 'pooled_recalibrated', '40% copied into a host'), 0)}\\%"
    yield f"of all 400 packages ({r(sum(g6['config']['registry_fingerprints'].values()) / 1e6, 1)} million fingerprints) takes {r(g6['config']['lookup_ms_per_project'])}\\,ms"
    ab = load("exp6_ablation.json")
    share = lambda v, k: pct(v["detected"][k]["mean"], 0)
    T3, EX = "heavy edits (T3d)", "40% copied into a host"
    var = {v["variant"]: v for v in ab["variants"]}
    yield (f"finds only {share(ab['without_rule'], T3)}\\% of the heavily edited copies and {share(ab['without_rule'], EX)}\\% of the excerpts")
    yield f"and even find more excerpts ({share(var['normalised only'], EX)}\\%)"
    assert share(var["complete"], T3) == pct(det(400, "pooled_recalibrated", T3), 0)
    # ---------------------------------------------------------------- natural copies
    n6 = load("exp6_natural.json")
    v = n6["vendored"]
    k = [x[f"flagged@{A}"] for x in v]
    words = {6: "six", 8: "eight"}
    yield f"We found {len(v)} such copies whose original is in the corpus and submitted them against a registry of {n6['config']['registry']} packages. The oracle flags {sum(k)} ({pct(sum(k) / len(v), 0)}\\%)"
    right = sum(x[f"flagged@{A}"] and x["attributed"] for x in v)
    yield f"For {right} of them the closest registered package is the original; the other {words[sum(k) - right]} match"
    yield f"only {words[sum(x['identical_files'] > 0 for x in v)]} copies would share even a single file"
    e = n6["evolution_by_age"]
    fl, idn = [x[f"flagged@{A}"]["rate"] for x in e], [x["any_identical_file"]["rate"] for x in e]
    yield f"the first available yearly release of {n6['config']['histories']} long-lived packages"
    yield f"the oracle recognizes {pct(fl[0], 0)}\\% of the packages, after five to six years {pct(fl[3], 0)}\\%, and after nine to twelve years {pct(fl[5], 0)}\\%"
    yield f"at least one identical file in {pct(idn[0], 0)}\\%, {pct(idn[3], 0)}\\% and {pct(idn[5], 0)}\\% of the cases"
    # ---------------------------------------------------------------- pipeline
    p5 = load("exp5_pipeline.json")
    s5, perf = p5["summary"], p5["perf"]
    ok = lambda *ks: (sum(s5[k]["n"] for k in ks), sum(s5[k]["as_expected"] for k in ks))
    for label, exp, ks in (("Initial registry", "Original", ["genesis"]), ("Independent package", "Original", ["independent package"]),
                           ("Copy: re-laid out, renamed or edited", "Duplicate", ["re-layout (T1b)", "renaming (T2a)", "heavy edits (T3d)"]),
                           ("Whole package hidden in another one", "Duplicate", ["whole copy in a host"]), ("40\\% of the files in another package", "Duplicate", ["40% copied into a host"]),
                           ("Fork, parent not declared", "Duplicate", ["fork, parent not declared"]), ("Fork, parent declared", "Derivative", ["fork, parent declared"]),
                           ("Two forks of the same parent", "Derivative", ["sibling forks, parent declared"]), ("Copy that declares a false parent", "Duplicate", ["copy declaring a false parent"])):
        a, b = ok(*ks)
        yield f"{label} & {a} & {exp} & {b}\\\\"
    a, b = ok(*s5)
    yield f"{b} of {a} ({pct(b / a)}\\%) are as expected"
    yield f"on a stream of {a} submissions"
    yield f"stopped {perf['reviews_genesis']} of the 100 initial packages"
    yield f"and {perf['reviews_stream']} of the {perf['stream']} later submissions. All {perf['registered']} registered projects passed"
    assert perf["files_ok"] and perf["tampered_rejected"]
    yield f"pooling the sketches took {r(perf['roots_and_pooling_ms'])}\\,ms per project, a verdict against 100--{10 * (perf['registered'] // 10)} registered projects {r(perf['verdict_ms'])}\\,ms, five signatures {r(perf['five_signatures_ms'], 1)}\\,ms, and updating the index and the calibration {r(perf['index_and_recalibration_ms'])}\\,ms"
    yield f"Sketching costs {r(code['_timing']['sketch_ms_per_file'])}\\,ms per module"
    # ---------------------------------------------------------------- attacks
    p8 = load("exp8_protocol.json")
    v1, v2 = p8["leak"]["version 1"], p8["leak"]["version 2"]
    assert v1["adversary_registered"] == v1["trials"] == v2["victim_registered"] and v2["adversary_registered"] == 0
    yield f"In {v1['victim_registered']} the victim was registered as well, and in the other {v1['trials'] - v1['victim_registered']} the victim's own project"
    s4, s5_ = p8["split"]
    assert s4["both_registered"] == s4["trials"] == 25 and s5_["both_registered"] == 0
    au = {(x["phi"], x["q"]): x for x in p8["audit"]}
    yield f"{pct(au[0.2, 5]['pass_rate'])}\\% of the forged projects obtained a quorum; the bound \\eqref{{eq:audit}}, evaluated for the actual shares, is {pct(au[0.2, 5]['bound'])}\\%"
    yield f"With $q=10$ it was {pct(au[0.2, 10]['pass_rate'], 2)}\\% (bound {pct(au[0.2, 10]['bound'], 2)}\\%)"
    assert round(au[0.3, 10]["pass_rate"] * 20000) == 1
    p12 = load("exp12_poison.json")
    k = {x["bundled"]: x["detected_without_guard"]["heavy edits (T3d)"] for x in p12["attack"]}
    assert p12["clean"]["heavy edits (T3d)"] == 1 and all(x["noticed"]["rate"] == 1 for x in p12["attack"])
    yield f"renamed copies of $k$ of the {p12['config']['calibration']} calibration packages"
    yield f"from 100\\% to {pct(k[1], 0)}\\%, and two lower it to {pct(k[2])}\\%. The review rule noticed the poisoned project in all {sum(x['noticed']['n'] for x in p12['attack'])} trials. In return, {p12['honest']['reviews']} of {p12['honest']['registrations']} honest registrations ({pct(p12['honest']['reviews'] / p12['honest']['registrations'])}\\%)"
    # ---------------------------------------------------------------- gas
    p4 = load("exp4_contract.json")
    gas, fr = p4["gas"], p4["front_running"]
    assert fr["naive"]["stolen"] == fr["trials"] == 200 and fr["outshine"]["stolen"] == 0
    rv = {k_: x["gas"] for k_, x in gas["reveal_by_threshold"].items()}
    yield f"Deployment & {num(gas['deploy'])}"
    yield f"\\code{{commit}} & {num(gas['commit'])}"
    yield f"{num(rv['5'])} / {num(rv['11'])} / {num(rv['21'])}"
    yield f"derivative (5 of 7) & {num(gas['reveal_derivative'])}"
    total = num(gas["commit"] + rv["5"])
    yield f"costs {total} gas"
    yield f"\\textbf{{{total}}}"
    yield f"{num(gas['challenge'])} / {num(gas['withdraw'])}"
    yield f"{num(gas['resolve_dismissed'])} / {num(gas['resolve_upheld'])}"
    yield f"{num(gas['expire_challenge'])} / {num(gas['rebind'])}"
    vf = {x["depth"]: x["tx_gas"] for x in gas["verify_file"]}
    yield f"{num(vf[0])} / {num(vf[10])} / {num(vf[20])}"
    yield f"needs {num(gas['naive_register'])} gas"
    fee = {(x["network"].split()[0], x["gwei"]): x["usd_per_registration"] for x in p4["fees"]["rows"]}
    yield f"US\\${r(fee['Ethereum', 0.5], 2)} at a gas price of 0.5\\,gwei and US\\${r(fee['Ethereum', 10.0], 2)} at 10\\,gwei"
    q9 = load("exp9_quorum.json")["fits"]
    yield f"costs {num(q9['ecdsa_per_signer_and_base'][0])} gas per signer"
    yield f"costs {num(q9['bls_per_absent_and_base'][1])} gas plus {num(q9['bls_per_absent_and_base'][0])} for each member"
    # ---------------------------------------------------------------- model checking and mutants
    for x in load("tlc.json")["cases"] if isinstance(load("tlc.json"), dict) else load("tlc.json"):
        assert x["result"] == x["expected"], x["case"]
        if x["result"] == "holds" and "liveness" not in x["case"]:
            yield num(x["distinct_states"])
    m = load("contract_mutants.json")
    assert not m["alive"], m["alive"]
    yield f"All {m['mutants']} mutants are detected, {m['killed_by_scenarios']} by the scenario tests and {m['killed_by_foundry']} by the property-based tests"
    # ---------------------------------------------------------------- images and rewriting
    im = load("exp10_geometry.json")
    ph, de, sp = im["results"]["photo"], im["results"]["design"], im["resplit"]
    lo, hi = ph["fused"]["fpr_ci"]
    assert min(ph["fused"]["tpr"].values()) >= 0.98
    yield (f"the oracle finds {pct(ph['fused']['mean_tpr'])}\\% of the transformed photographs, and at least 98\\% for each of the 16 attacks, at an FPR of {pct(ph['fused']['fpr'])}\\% "
           f"(95\\% interval {pct(lo)}\\%--{pct(hi)}\\%; {pct(sp['photo']['fpr_mean'])}\\% on average over {sp['photo']['repeats']} random splits)")
    yield f"alone misses {pct(1 - ph['rpf']['tpr']['I7_rotate5'], 0)}\\% of the photographs that were rotated by $5^\\circ$ and {pct(1 - ph['rpf']['tpr']['I6_crop20_off'], 0)}\\% of the off-center crops"
    crop = {x["value"]: x for x in im["sweeps"]["crop_keep"]["photo"]}
    assert min(x["fused"] for x in im["sweeps"]["rotate"]["photo"]) > 0.95
    yield f"crops that keep 60\\% of each side succeed in {pct(1 - crop[0.6]['fused'], 0)}\\% of the cases"
    d = de["fused"]["tpr"]
    assert d["I6_crop20_off"] == d["I14_screenshot"]
    yield (f"The oracle finds {pct(de['fused']['mean_tpr'], 0)}\\% of their copies, but only {pct(d['I14_screenshot'], 0)}\\% of the off-center crops and framed screenshots, "
           f"at an FPR of {pct(de['fused']['fpr'])}\\% ({pct(sp['design']['fpr_mean'])}\\% over random splits)")
    x = load("exp11_llm.json")
    (st_, cd), (i_s, i_c) = ([next(iter(x[g][k].values())) for k in ("text", "code")] for g in ("results", "info"))
    avg = lambda res, k, a=A: res[k][f"splits@{a}"]["tpr_mean"]
    yield f"it produced {i_s['usable']} stories and {i_c['usable']} usable modules, drawn at random"
    yield f"in the median, {pct(i_s['literal_overlap']['median'], 0)}\\% of the word triples of a story and {pct(i_c['literal_overlap']['median'], 0)}\\% of the lines of a module are unchanged"
    assert avg(cd, "oracle") == avg(cd, "jaccard") == st_["oracle"]["nearest_is_source"] == 1
    yield f"while JPlag misses {pct(1 - avg(cd, 'jplag'), 0)}\\% and Dolos {pct(1 - avg(cd, 'dolos'), 0)}\\% of them"
    yield f"the oracle flags {pct(avg(st_, 'oracle'), 0)}\\%, compared with {pct(avg(st_, 'jaccard'), 0)}\\% for Jaccard similarity and {pct(avg(st_, 'embedding'), 0)}\\% for a dense embedding"
    yield f"and at $\\alpha=5\\%$ it flags {pct(avg(st_, 'oracle', '0.05'), 0)}\\%"
    yield f"without them, only {pct(avg(st_, 'oracle_lexical'), 0)}\\% are flagged"
    yield f"is the true source in all {i_s['usable']} cases"
    (rules,) = x["without_reuse"]["text"].values()
    yield f"If the {w['excluded']} recurring reports are left out, the oracle flags {pct(avg(rules['10 words'], 'oracle'), 0)}\\%"
    yield f"all {i_c['usable']} program modules, but only {pct(avg(st_, 'oracle'), 0)}\\% of {i_s['usable']} news stories, that a language model had rewritten"
    yield f"It also found all program modules, but only {pct(avg(st_, 'oracle'), 0)}\\% of the news stories"
    # ---------------------------------------------------------------- headline numbers
    yield f"the oracle flagged {pct(rec[-1])}\\% of independent packages on average, where fixed thresholds flagged {pct(f(400, 'pooled_fixed'))}\\%"
    yield f"a target of 2\\% turns into {pct(f(400, 'pooled_fixed'), 0)}\\%"
    yield f"where fixed thresholds reached {pct(f(400, 'pooled_fixed'), 0)}\\%"


def supplement():
    """The same for the supplementary material."""
    ab = load("exp6_ablation.json")
    share = lambda v, k: pct(v["detected"][k]["mean"], 0)
    T3, EX = "heavy edits (T3d)", "40% copied into a host"
    var, size = {v["variant"]: v for v in ab["variants"]}, {c["calibration"]: c for c in ab["calibration_size"]}
    a, b = var["complete"], var["no chance correction"]
    yield f"averages over {num(ab['config']['divisions'])} random divisions"
    yield (f"the detection of heavily edited copies falls from {share(a, T3)}\\% to {share(b, T3)}\\% and that of excerpts from {share(a, EX)}\\% to {share(b, EX)}\\%")
    assert share(var["no raw text"], T3) == "100"
    yield f"all heavily edited copies and {share(var['no raw text'], EX)}\\% of the excerpts are found, and with the normalized tokens alone {share(var['normalised only'], EX)}\\% of the excerpts"
    yield f"and {share(size[50], T3)}\\% of the heavily edited copies are found; with 400 packages it is {share(size[400], T3)}\\%"
    c = load("exp2_crypto.json")
    lib, sg, big, tam = c["stdlib_project"], c["signatures"], c["merkle"][-1], c["tamper"]
    speed = [v["MBps"] / 1000 for v in c["sha256"] if v["bytes"] >= 16384]
    yield f"SHA-256 processes {r(min(speed), 1)}--{r(max(speed), 1)}\\,GB/s"
    yield f"({lib['files']} files, {r(lib['bytes'] / 1e6, 1)}\\,MB) take {r(1e3 * (lib['hash_s'] + lib['tree_s']))}\\,ms"
    assert big["n"] == 2 ** 20 and lib["proof_hashes"] == 10 and all(m["all_valid"] for m in c["merkle"])
    yield f"takes {r(big['build_s'], 2)}\\,s and checking a proof {r(big['verify_us'])}\\,\\textmu s"
    yield (f"Ed25519 needs {r(sg['ed25519']['sign_us'])}\\,\\textmu s to sign and {r(sg['ed25519']['verify_us'])}\\,\\textmu s to verify a message, and ECDSA on the curve secp256k1 "
           f"{r(sg['ecdsa_secp256k1']['sign_us'])}\\,\\textmu s and {r(sg['ecdsa_secp256k1']['verify_us'])}\\,\\textmu s")
    assert tam["trials"] == tam["detected"] == tam["localised"] == 10000 and tam["mean_comparisons"] == 8
    assert len(c["ledger"]) == 4 and all(b_["detected_at"] == b_["tampered_block"] for b_ in c["ledger"])
    yield f"any two of $10^9$ distinct sequences collide is {pct(c['birthday'][1]['N=1e+09'])}\\%"
    im, x = load("exp10_geometry.json"), load("exp11_llm.json")
    s, g = im["resplit"], im["results"]
    yield (f"the measured FPR is {pct(s['photo']['fpr_mean'])}\\% on average for photographs (standard deviation {pct(s['photo']['fpr_sd'])} points, {num(s['photo']['independent'])} images) "
           f"and {pct(s['design']['fpr_mean'])}\\% for designs ({pct(s['design']['fpr_sd'])} points, {s['design']['independent']} images)")
    yield f"the geometric test demands {g['photo']['geometry']['threshold']:.0f} matches that agree on one transform for photographs and {g['design']['geometry']['threshold']:.0f} for designs"
    yield f"The index holds {num(im['config']['descriptors'])} descriptors of {num(im['config']['n_registry'])} images"
    crop = {r_["value"]: r_ for r_ in im["sweeps"]["crop_keep"]["photo"]}[0.5]
    yield f"the geometric test alone finds {pct(crop['geometry'], 0)}\\% and the fused rule {pct(crop['fused'], 0)}\\%"
    (i_s,), (i_c,) = (x["info"][k].values() for k in ("text", "code"))
    yield f"{i_s['rewritten']} of the 100 selected stories and {i_c['rewritten']} of the 40 selected modules"
    yield f"a rewritten story has {pct(i_s['length_ratio_median'], 0)}\\% and a rewritten module {pct(i_c['length_ratio_median'], 0)}\\% of the length of its source"
    o, q = i_s["literal_overlap"], i_c["literal_overlap"]
    yield f"Between {pct(o['min'], 0)}\\% and {pct(o['max'], 0)}\\% of the word triples of a story and between {pct(q['min'], 0)}\\% and {pct(q['max'], 0)}\\% of the lines of a module"


def cluster():
    """The version for Cluster Computing: other abstract, and a passage on the latency of a consortium ledger."""
    code = load("exp6_scale.json")["divisions"]
    fpr = lambda k: pct(code[k]["project_fpr"][-1]["mean"])
    x, people = load("exp11_llm.json"), load("exp7_tools.json")["irplag"]["results"]["oracle"]["tpr"]
    (story,) = x["results"]["text"].values()
    yield (f"With 400 registered Python packages and a 2\\% target, it flagged {fpr('pooled_recalibrated')}\\% of independent packages on average; fixed thresholds flagged {fpr('pooled_fixed')}\\%. "
           f"It detected {pct(people, 0)}\\% of 355 programs plagiarized by people, but only {pct(story['oracle']['splits@0.02']['tpr_mean'], 0)}\\% of news stories rewritten by a language model")
    d = load("exp3_consensus.json")
    row = {(r_["dissemination"], r_["n"]): r_ for r_ in d["pbft"] if r_["scenario"] == "global" and r_["block_txs"] == 500}
    ms = lambda k: num(row[k]["latency_ms_p50"])
    yield f"is final after {ms(('direct', 31))}\\,ms if the leader sends it to every validator directly, and after {ms(('gossip', 31))}\\,ms"
    yield f"direct dissemination needs {ms(('direct', 100))}\\,ms and the mesh {ms(('gossip', 100))}\\,ms, at the price of six times the traffic"
    assert round(row["gossip", 100]["megabytes"] / row["direct", 100]["megabytes"]) == 6
    f = {(r_["n"], r_["crashed"]): num(r_["latency_ms_p50"]) for r_ in d["faults"] if r_["committed_fraction"] == 1}
    yield f"If five of 16 validators have crashed, the latency grows from {f[16, 0]}\\,ms to {f[16, 5]}\\,ms"
    abstract = ("the oracle flagged ", "all 21 program modules, but only")
    yield from (e for e in fragments() if not e.startswith(abstract) or "pooled score" in e or "compared with" in e)


def main():
    norm = lambda s: re.sub(r"\s+", " ", s)
    bad = 0
    bcra, springer = ("../submission/" + j + "/latex_source/" for j in ("blockchain-research-and-applications", "cluster-computing"))
    for name, entries in (("outshine_ieee_access.tex", fragments()), ("outshine_supplement.tex", supplement()),
                          (bcra + "manuscript.tex", fragments()), (bcra + "supplement.tex", supplement()),
                          (springer + "manuscript.tex", cluster()), (springer + "supplement.tex", supplement())):
        tex, missing, n = norm((HERE / name).read_text()), 0, 0
        for f in entries:
            n += 1
            if norm(f) not in tex:
                missing += 1
                print("NOT FOUND:", f)
        print(f"{name.removeprefix('../submission/')}: {n - missing} of {n} fragments found")
        bad += missing
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
