"""Model-check formal/Registration.tla with TLC and save a summary to results/tlc.json.

Usage: python formal/run_tlc.py <directory or classpath with the TLC classes>
Every case lists the property, the configuration and whether TLC should find a
violation; removing any one safeguard of the protocol must produce an attack.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "results", "tlc.json")

# name, honest, corrupt, T, Delta, Net, MaxBlock, derived, free, pending check, properties, liveness, expected
NONE = 99       # no bound on message delays
CASES = [
    ("full protocol, m=4, 2 works", 3, 1, 3, 2, 2, 7, 1, 0, True, ["ConflictExclusion", "Priority"], False, "holds"),
    ("full protocol, m=4, liveness", 3, 1, 3, 2, 2, 7, 1, 0, True, ["HonestRegisters"], True, "holds"),
    ("full protocol, m=4, 3 works", 3, 1, 3, 2, 2, 6, 1, 1, True, ["ConflictExclusion", "Priority"], False, "holds"),
    ("full protocol, m=7, 2 works", 5, 2, 5, 2, 2, 6, 1, 0, True, ["ConflictExclusion", "Priority"], False, "holds"),
    ("unbounded message delay", 3, 1, 3, 2, NONE, 7, 1, 0, True, ["ConflictExclusion"], False, "holds"),
    ("unbounded message delay", 3, 1, 3, 2, NONE, 7, 1, 0, True, ["Priority"], False, "violated"),
    ("window one block too short", 3, 1, 3, 1, 2, 7, 1, 0, True, ["Priority"], False, "violated"),
    ("no contest window", 3, 1, 3, 0, 2, 7, 1, 0, True, ["Priority"], False, "violated"),
    ("no pending-submission check", 3, 1, 3, 2, 2, 7, 1, 0, False, ["ConflictExclusion"], False, "violated"),
    ("threshold 2 of 4", 3, 1, 2, 2, 2, 7, 0, 1, True, ["ConflictExclusion"], False, "violated"),
]


def run(case, cp):
    name, h, c, t, d, net, mb, der, free, pend, props, live, expected = case
    tmp = tempfile.mkdtemp(prefix="tlc_")
    for f in ("Registration.tla",):
        open(os.path.join(tmp, f), "w").write(open(os.path.join(HERE, f)).read())
    s = lambda p, n: "{" + ", ".join(f"{p}{i}" for i in range(1, n + 1)) + "}"
    cfg = [f"SPECIFICATION {'FairSpec' if live else 'Spec'}", "CONSTANTS", f"  HonestV = {s('h', h)}",
           f"  CorruptV = {s('c', c)}", "  Honest = P", f"  Derived = {s('x', der)}", f"  Free = {s('y', free)}",
           f"  T = {t}", f"  Delta = {d}", f"  Net = {net}", f"  MaxBlock = {mb}", f"  PendingCheck = {str(pend).upper()}"]
    cfg += ([f"PROPERTY {p}" for p in props] if live else
            ["SYMMETRY Symmetry", "INVARIANT TypeOK"] + [f"INVARIANT {p}" for p in props])
    open(os.path.join(tmp, "Registration.cfg"), "w").write("\n".join(cfg) + "\n")
    env = {k: v for k, v in os.environ.items() if k not in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS")}
    t0 = time.time()
    p = subprocess.run(["java", "-XX:+UseParallelGC", "-Xmx3g", "-cp", cp, "tlc2.TLC", "-workers", "2", "-deadlock",
                        "Registration.tla"], cwd=tmp, env=env, capture_output=True, text=True)
    o = p.stdout
    gen = re.findall(r"([\d,]+) states generated.*?([\d,]+) distinct states found", o)
    depth = re.search(r"depth of the complete state graph search is (\d+)", o)
    viol = re.search(r"Invariant (\w+) is violated|Temporal properties were violated", o)
    ok = "Model checking completed. No error has been found." in o
    trace = [x for x in re.findall(r"State \d+: <(\w+(?:\([^)]*\))?)", o) if x != "Initial"]
    result = "violated" if viol else ("holds" if ok else "error")
    rec = {"case": name, "verifiers": h + c, "corrupt": c, "threshold": t, "contest_window": d, "horizon": mb,
           "derived_works": der, "independent_works": free, "pending_check": pend, "message_delay": net if net < NONE else None,
           "properties": props, "expected": expected, "result": result,
           "violated": viol.group(1) if viol and viol.group(1) else (props[0] if viol else None),
           "states_generated": int(gen[-1][0].replace(",", "")) if gen else None,
           "distinct_states": int(gen[-1][1].replace(",", "")) if gen else None,
           "depth": int(depth.group(1)) if depth else None, "attack_steps": trace, "seconds": round(time.time() - t0, 1)}
    if result == "error":
        rec["output_tail"] = o[-1500:]
    return rec


def main():
    cp = sys.argv[1]
    with ThreadPoolExecutor(2) as ex:
        res = list(ex.map(lambda c: run(c, cp), CASES))
    for r in res:
        print(f"{r['case']:32s} {'+'.join(r['properties']):28s} {r['result']:9s} expected {r['expected']:9s} "
              f"{r['distinct_states'] or 0:>9,} states, depth {r['depth']}, {r['seconds']} s")
        if r["attack_steps"] and r["result"] == "violated":
            print("    attack:", " -> ".join(r["attack_steps"]))
        if r["result"] == "error":
            print(r["output_tail"])
    json.dump(res, open(OUT, "w"), indent=2)
    assert all(r["result"] == r["expected"] for r in res), "unexpected model-checking result"


if __name__ == "__main__":
    main()
