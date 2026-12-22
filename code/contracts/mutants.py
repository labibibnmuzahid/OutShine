"""Mutation testing of OutShineRegistry.

Every mutant removes or weakens one security-relevant statement of the
contract.  A mutant is killed if the scenario tests (tests/test_contract.py) or
the property-based tests (foundry/Registry.t.sol) fail.

    python mutants.py FORGE SOLC [WORKDIR]     # paths of the two executables
"""

from __future__ import annotations

import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MUTANTS = [
    ("commitment is not consumed", "        commitments[c] = CONSUMED;\n", ""),
    ("creator is not bound to the commitment", "a.metaHash, msg.sender, a.salt);\n        uint64 at", "a.metaHash, address(0), a.salt);\n        uint64 at"),
    ("contest window is not enforced", "        if (a.snapshot < at + contestWindow) revert ContestWindowOpen();\n", ""),
    ("contest window is one block short", "a.snapshot < at + contestWindow)", "a.snapshot + 1 < at + contestWindow)"),
    ("snapshot may lie in the future", "        if (a.snapshot >= block.number) revert SnapshotNotPast();\n", ""),
    ("attestations never expire", "        if (block.number > a.snapshot + attestationValidity) revert AttestationExpired();\n", ""),
    ("a root can be registered twice", "        if (existing != 0) revert DuplicateRoot(existing);\n", ""),
    ("empty project accepted", "        if (a.treeSize == 0) revert EmptyProject();\n", ""),
    ("missing verdict accepted", "        if (a.verdict == Verdict.NONE) revert BadVerdict();\n", ""),
    ("inactive parent accepted", "            if (registrations[a.parent].status != Status.ACTIVE) revert BadParent();\n", ""),
    ("oracle configuration is not signed", "a.treeSize, a.snapshot, cfg))), sigs);", "a.treeSize, a.snapshot, oracleConfig_()))), sigs);"),
    ("repeated signatures count", "            if (s <= last) continue;   // enforce strictly increasing signers\n", ""),
    ("outsiders' signatures count", "            if (isVerifier[s]) valid++;\n", "            valid++;\n"),
    ("one signature too few suffices", "        if (valid < threshold) revert", "        if (valid + 1 < threshold) revert"),
    ("quorum rule is t > m/2", "3 * t <= 2 * m", "2 * t <= m"),
    ("threshold change is not checked", "        threshold = t;\n        _checkQuorumRule();\n", "        threshold = t;\n"),
    ("committee change is not checked", "        _setVerifier(v, enabled);\n        _checkQuorumRule();\n", "        _setVerifier(v, enabled);\n"),
    ("any stake accepted", "        if (msg.value != challengeStake) revert WrongStake();\n", ""),
    ("inactive tokens can be challenged", "        if (r.status != Status.ACTIVE) revert NotActive();\n", ""),
    ("resolutions can be replayed", "uint256 round = challengeRound[tokenId]++;", "uint256 round = challengeRound[tokenId];"),
    ("resolution without a dispute", "        if (r.status != Status.CHALLENGED) revert NotChallenged();\n        if (block.timestamp", "        if (block.timestamp"),
    ("old resolutions stay valid", "        if (block.timestamp > deadline) revert AttestationExpired();\n        Challenge memory ch", "        Challenge memory ch"),
    ("revoked root stays blocked", "            delete tokenOfRoot[r.root];\n", ""),
    ("revoked token is not burned", "            _burn(tokenId);\n", ""),
    ("successful challenger is not refunded", "            credits[ch.challenger] += challengeStake;\n            _burn", "            _burn"),
    ("dismissed stake is lost", "            credits[governance] += challengeStake;\n", ""),
    ("disputes expire at once", "        if (block.number <= ch.openedAt + resolutionWindow) revert ChallengeStillOpen();\n", ""),
    ("expired dispute is not refunded", "        credits[ch.challenger] += challengeStake;\n        emit ChallengeExpired", "        emit ChallengeExpired"),
    ("credits can be withdrawn twice", "        credits[msg.sender] = 0;\n", ""),
    ("old re-bindings stay valid", "        if (block.timestamp > deadline) revert AttestationExpired();\n        uint256 nonce", "        uint256 nonce"),
    ("re-binding can be replayed", "uint256 nonce = rebindNonce[tokenId]++;", "uint256 nonce = rebindNonce[tokenId];"),
    ("token is transferable", "        if (from != address(0) && to != address(0) && !_rebinding) revert Soulbound();\n", ""),
    ("files of revoked projects verify", "        if (r.status != Status.ACTIVE) return false;\n", ""),
    ("path length is not hashed", "uint16(p.length), p, size", "uint16(0), p, size"),
    ("anyone governs", "        if (msg.sender != governance) revert NotGovernance();\n", ""),
]


def apply(src: str, old: str, new: str) -> str:
    assert src.count(old) == 1, (src.count(old), old)
    out = src.replace(old, new)
    if "oracleConfig_()" in out:            # helper for the mutant that signs a constant instead of the pinned configuration
        out = out.replace("    // -------------------------------------------------------------- internals\n",
                          "    // -------------------------------------------------------------- internals\n"
                          "    function oracleConfig_() private pure returns (bytes32) { return bytes32(0); }\n")
    return out


def run(job):
    i, (name, old, new), forge, solc, work = job
    d = Path(tempfile.mkdtemp(prefix=f"mutant{i:02d}_", dir=work))
    src = (HERE / "OutShineRegistry.sol").read_text()
    (d / "OutShineRegistry.sol").write_text(apply(src, old, new) if old else src)
    for x in ("foundry", "test", "quorum", "foundry.toml", "build.json"):
        (shutil.copytree if (HERE / x).is_dir() else shutil.copy)(HERE / x, d / x)
    os.symlink(HERE / "node_modules", d / "node_modules")
    env = {**os.environ, "FOUNDRY_SOLC": solc, "FOUNDRY_INVARIANT_RUNS": "40", "FOUNDRY_FUZZ_RUNS": "50",
           "FOUNDRY_INVARIANT_SHRINK_RUN_LIMIT": "0"}
    f = subprocess.run([forge, "test", "--offline"], cwd=d, env=env, capture_output=True, text=True)
    failed = sorted(set(re.findall(r"\[FAIL.*?(\w+)\([^()]*\) \(runs:", f.stdout, flags=re.S)))
    b = subprocess.run([solc, "--base-path", ".", "--include-path", "node_modules", "--allow-paths", str(HERE), "--standard-json", "build.json"],
                       cwd=d, capture_output=True, text=True)
    (d / "build_out.json").write_text(b.stdout)
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-k", "not conformance", "-p", "no:cacheprovider", str(HERE.parent / "tests" / "test_contract.py")],
                       env={**os.environ, "OUTSHINE_BUILD": str(d / "build_out.json")}, capture_output=True, text=True)
    first = re.search(r"^FAILED \S+::(\w+)", p.stdout, flags=re.M)
    shutil.rmtree(d)
    if (f.returncode == 0) != (not failed):
        raise RuntimeError(f"{name}: unexpected output of forge\n" + (f.stdout + f.stderr)[-1500:])
    return {"mutant": name, "foundry": failed, "scenario": first.group(1) if first else None,
            "scenario_ok": p.returncode == 0}


def main():
    forge, solc = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    work = sys.argv[3] if len(sys.argv) > 3 else tempfile.gettempdir()
    t0, workers = time.time(), int(os.environ.get("WORKERS", "1"))
    jobs = [(i, m, forge, solc, work) for i, m in enumerate([("unchanged contract", "", "")] + MUTANTS)]
    with cf.ThreadPoolExecutor(workers) as ex:
        rows = []
        for r in ex.map(run, jobs):
            rows.append(r)
            print(f"{r['mutant']:42s} foundry: {', '.join(r['foundry']) or '-':60s} scenario: {r['scenario'] or ('-' if r['scenario_ok'] else 'error')}", flush=True)
    base, rows = rows[0], rows[1:]
    assert not base["foundry"] and base["scenario_ok"], "the unchanged contract must pass"
    alive = [r["mutant"] for r in rows if not r["foundry"] and r["scenario_ok"]]
    out = {"mutants": len(rows), "killed": len(rows) - len(alive), "killed_by_foundry": sum(bool(r["foundry"]) for r in rows),
           "killed_by_scenarios": sum(not r["scenario_ok"] for r in rows), "alive": alive, "rows": rows, "runtime_s": time.time() - t0}
    (HERE.parents[1] / "results" / "contract_mutants.json").write_text(json.dumps(out, indent=1))
    print({k: v for k, v in out.items() if k != "rows"})


if __name__ == "__main__":
    main()
