"""Experiment 3 - validator network: gossip mesh, PBFT finality, faults.

  (a) dissemination over a GossipSub-style mesh (degree D) vs direct broadcast
  (b) PBFT finality latency, messages and bytes vs committee size N, block size
      and geography (regional South-Asian consortium vs global deployment)
  (c) crash faults up to and beyond f = floor((N-1)/3), and leader failure with
      view change
  (d) uplink bandwidth sensitivity
CPU costs (signature verification/signing) are the values measured in
Experiment 2 on the evaluation machine (results/crypto_costs.json).
"""

from __future__ import annotations

import json
import os
import random
import statistics
import sys

import numpy as np

from common import RESULTS, SEED, env_info, save_json
from outshine.ledger.netsim import GossipMesh, LatencyModel, PBFTParams, PBFTSimulation, direct_broadcast

REGIONAL = (0, 1, 2)          # Dhaka, Mumbai, Singapore
GLOBAL = (0, 1, 2, 3, 4, 5)   # + Tokyo, Frankfurt, Virginia


def costs():
    try:
        c = json.load(open(os.path.join(RESULTS, "crypto_costs.json")))
        return c["ed25519"]["verify_us"] * 1e-6, c["ed25519"]["sign_us"] * 1e-6
    except (OSError, KeyError):
        return 100e-6, 60e-6


def q(v, p):
    v = [x for x in v if np.isfinite(x)]
    return float(np.quantile(v, p)) if v else float("inf")


def gossip_experiment(seeds=20):
    ver, _ = costs()
    rows = []
    for n in (16, 64, 256, 1024):
        for size in (1024, 256 * 1024):
            for mode in ("direct", 4, 6, 8, 12):
                t50, t90, t100, dup = [], [], [], []
                for s in range(seeds):
                    lat = LatencyModel(n, GLOBAL, seed=SEED + s)
                    src = random.Random(s).randrange(n)
                    r = (direct_broadcast(lat, src, size, ver) if mode == "direct"
                         else GossipMesh(lat, mode, seed=SEED + s, verify_s=ver).disseminate(src, size))
                    t50.append(r["t50"]); t90.append(r["t90"]); t100.append(r["t100"]); dup.append(r["dup_per_node"])
                rows.append({"n": n, "bytes": size, "mode": str(mode), "t50_ms": 1e3 * statistics.median(t50),
                             "t90_ms": 1e3 * statistics.median(t90), "t100_ms": 1e3 * statistics.median(t100),
                             "dup_per_node": statistics.median(dup)})
    return rows


def pbft_scaling(seeds=10):
    ver, sig = costs()
    rows = []
    for scen, regions in (("regional", REGIONAL), ("global", GLOBAL)):
        for diss in ("direct", "gossip"):
            for B in (100, 500, 2000):
                for n in (4, 7, 10, 16, 22, 31, 46, 64, 100):
                    lats, msgs, byts = [], [], []
                    for s in range(seeds):
                        lat = LatencyModel(n, regions, seed=SEED + 31 * s + n)
                        p = PBFTParams(n=n, block_txs=B, verify_s=ver, sign_s=sig, dissemination=diss)
                        r = PBFTSimulation(p, lat, seed=SEED + s).run()
                        lats.append(r["latency_quorum_s"]); msgs.append(r["messages"]); byts.append(r["bytes"])
                    med = q(lats, 0.5)
                    rows.append({"scenario": scen, "dissemination": diss, "block_txs": B, "n": n, "f": (n - 1) // 3,
                                 "latency_ms_p50": 1e3 * med, "latency_ms_p95": 1e3 * q(lats, 0.95),
                                 "messages": statistics.median(msgs), "megabytes": statistics.median(byts) / 1e6,
                                 "throughput_tps": B / med if med > 0 else 0.0})
    return rows


def faults(seeds=10):
    ver, sig = costs()
    rows = []
    for n in (16, 31):
        f = (n - 1) // 3
        for k in list(range(0, f + 1)) + [f + 1]:
            lats, committed = [], []
            for s in range(seeds):
                rng = random.Random(SEED + s)
                crashed = rng.sample(range(1, n), k)  # leader (0) stays correct
                p = PBFTParams(n=n, block_txs=500, verify_s=ver, sign_s=sig, crashed=crashed)
                r = PBFTSimulation(p, LatencyModel(n, GLOBAL, seed=SEED + s), seed=SEED + s).run(horizon_s=30)
                lats.append(r["latency_quorum_s"]); committed.append(r["committed_nodes"])
            rows.append({"n": n, "f": f, "crashed": k, "latency_ms_p50": 1e3 * q(lats, 0.5),
                         "latency_ms_p95": 1e3 * q(lats, 0.95),
                         "committed_fraction": float(np.mean([c > 0 for c in committed]))})
        for tvc in (0.5, 1.0, 2.0):
            lats = []
            for s in range(seeds):
                p = PBFTParams(n=n, block_txs=500, verify_s=ver, sign_s=sig, leader_crashed=True,
                               view_change_timeout_s=tvc)
                r = PBFTSimulation(p, LatencyModel(n, GLOBAL, seed=SEED + s), seed=SEED + s).run(horizon_s=30)
                lats.append(r["latency_quorum_s"])
            rows.append({"n": n, "f": f, "crashed": "leader", "view_change_timeout_s": tvc,
                         "latency_ms_p50": 1e3 * q(lats, 0.5), "latency_ms_p95": 1e3 * q(lats, 0.95),
                         "committed_fraction": float(np.mean([np.isfinite(x) for x in lats]))})
    return rows


def bandwidth(seeds=10):
    ver, sig = costs()
    rows = []
    for bw in (50, 100, 1000):
        for n in (16, 31, 64):
            lats = []
            for s in range(seeds):
                lat = LatencyModel(n, GLOBAL, bandwidth_mbps=bw, seed=SEED + s)
                p = PBFTParams(n=n, block_txs=2000, verify_s=ver, sign_s=sig)
                lats.append(PBFTSimulation(p, lat, seed=SEED + s).run()["latency_quorum_s"])
            rows.append({"bandwidth_mbps": bw, "n": n, "latency_ms_p50": 1e3 * q(lats, 0.5),
                         "throughput_tps": 2000 / q(lats, 0.5)})
    return rows


def run():
    ver, sig = costs()
    out = {"env": env_info(), "cpu_costs": {"verify_us": ver * 1e6, "sign_us": sig * 1e6},
           "gossip": gossip_experiment(), "pbft": pbft_scaling(), "faults": faults(), "bandwidth": bandwidth()}
    save_json("exp3_consensus.json", out)
    return out


if __name__ == "__main__":
    o = run()
    for r in o["gossip"]:
        if r["n"] in (256, 1024):
            print("gossip", r)
    for r in o["pbft"]:
        if r["block_txs"] == 500:
            print("pbft", r)
    for r in o["faults"]:
        print("fault", r)
    for r in o["bandwidth"]:
        print("bw", r)
