"""Discrete-event simulation of OutShine's validator network.

Components
----------
LatencyModel   - nodes are placed in geographic regions; one-way delay is half
                 the inter-region round-trip time (RTT) with log-normal jitter,
                 plus serialisation on the sender's uplink (bandwidth-limited).
GossipMesh     - GossipSub-style eager-push dissemination over a random
                 D-regular mesh: a node forwards a message to all its mesh
                 peers (except the sender) the first time it receives it.
PBFTSimulation - the normal case of PBFT (PRE-PREPARE, PREPARE, COMMIT) with
                 per-node CPU queues (signature verification), crash faults
                 and a leader failure followed by a view change.

Each node owns two FIFO resources: its uplink (messages leave one after the
other at the link rate) and its CPU (messages are verified one at a time;
the transactions of a block are verified in parallel on ``cores`` cores).
"""

from __future__ import annotations

import heapq
import math
import random
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

import networkx as nx
import numpy as np

REGIONS = ["Dhaka", "Mumbai", "Singapore", "Tokyo", "Frankfurt", "Virginia"]
# Representative inter-region round-trip times in milliseconds (assumed values of
# the order reported by public cloud latency monitors; diagonal = intra-region).
RTT_MS = np.array([
    #  DAC   BOM   SIN   NRT   FRA   IAD
    [  5.0, 50.0, 60.0, 120.0, 165.0, 240.0],   # Dhaka
    [ 50.0,  2.0, 60.0, 125.0, 115.0, 190.0],   # Mumbai
    [ 60.0, 60.0,  2.0,  70.0, 160.0, 220.0],   # Singapore
    [120.0, 125.0, 70.0,  2.0, 230.0, 150.0],   # Tokyo
    [165.0, 115.0, 160.0, 230.0,  2.0,  90.0],  # Frankfurt
    [240.0, 190.0, 220.0, 150.0,  90.0,  2.0],  # Virginia
])


@dataclass
class LatencyModel:
    n: int
    regions: Sequence[int] = (0, 1, 2, 3, 4, 5)
    bandwidth_mbps: float = 100.0
    jitter_sigma: float = 0.10
    seed: int = 0
    node_region: List[int] = field(default_factory=list)

    def __post_init__(self):
        rng = random.Random(self.seed)
        self._rng = rng
        self.node_region = [self.regions[i % len(self.regions)] for i in range(self.n)]
        rng.shuffle(self.node_region)

    def one_way_s(self, i: int, j: int) -> float:
        base = RTT_MS[self.node_region[i], self.node_region[j]] / 2.0 / 1000.0
        return base * math.exp(self._rng.gauss(0.0, self.jitter_sigma))

    def tx_s(self, size_bytes: int) -> float:
        return size_bytes * 8.0 / (self.bandwidth_mbps * 1e6)


class EventLoop:
    def __init__(self):
        self.q: list = []
        self.now = 0.0
        self._seq = 0

    def at(self, t: float, fn: Callable, *args) -> None:
        self._seq += 1
        heapq.heappush(self.q, (t, self._seq, fn, args))

    def run(self, until: float = math.inf) -> None:
        while self.q and self.q[0][0] <= until:
            t, _, fn, args = heapq.heappop(self.q)
            self.now = t
            fn(*args)


class Network:
    """Point-to-point messaging with uplink serialisation and CPU queues."""

    def __init__(self, loop: EventLoop, lat: LatencyModel, alive: Optional[set] = None):
        self.loop, self.lat = loop, lat
        self.uplink_free = [0.0] * lat.n
        self.cpu_free = [0.0] * lat.n
        self.alive = alive if alive is not None else set(range(lat.n))
        self.msgs = 0
        self.bytes = 0

    def send(self, i: int, j: int, size: int, cpu_cost_s: float, handler: Callable, *payload) -> None:
        if i not in self.alive:
            return
        start = max(self.loop.now, self.uplink_free[i])
        done = start + self.lat.tx_s(size)
        self.uplink_free[i] = done
        self.msgs += 1
        self.bytes += size
        arrive = done + self.lat.one_way_s(i, j)
        self.loop.at(arrive, self._deliver, j, cpu_cost_s, handler, payload)

    def _deliver(self, j: int, cost, handler: Callable, payload) -> None:
        if j not in self.alive:
            return
        if callable(cost):  # e.g. seen-cache: full validation only for the first copy
            cost = cost(j)
        start = max(self.loop.now, self.cpu_free[j])
        self.cpu_free[j] = start + cost
        self.loop.at(start + cost, handler, j, *payload)


# --------------------------------------------------------------------- gossip
def mesh_graph(n: int, d: int, seed: int) -> nx.Graph:
    if d >= n - 1:
        return nx.complete_graph(n)
    if (n * d) % 2:
        d += 1
    for k in range(100):
        g = nx.random_regular_graph(d, n, seed=seed + k)
        if nx.is_connected(g):
            return g
    raise RuntimeError("could not build a connected mesh")


DEDUP_S = 5e-6  # message-id lookup in the seen-cache


class GossipMesh:
    """Eager-push dissemination of one message over a D-regular mesh."""

    def __init__(self, lat: LatencyModel, degree: int, seed: int = 0, verify_s: float = 100e-6):
        self.lat, self.degree, self.verify_s = lat, degree, verify_s
        self.graph = mesh_graph(lat.n, degree, seed)

    def disseminate(self, source: int, size: int) -> Dict[str, float]:
        loop = EventLoop()
        net = Network(loop, self.lat)
        first = [math.inf] * self.lat.n
        first[source] = 0.0
        received = [0] * self.lat.n
        pending = [False] * self.lat.n
        pending[source] = True

        def cost(j: int) -> float:
            if pending[j]:
                return DEDUP_S
            pending[j] = True
            return self.verify_s

        def on_msg(j: int, frm: int):
            received[j] += 1
            if first[j] < math.inf:
                return  # duplicate: dropped after the seen-cache check
            first[j] = loop.now
            for k in self.graph.neighbors(j):
                if k != frm:
                    net.send(j, k, size, cost, on_msg, j)

        for k in self.graph.neighbors(source):
            net.send(source, k, size, cost, on_msg, source)
        loop.run()
        t = np.array(first)
        return {"t50": float(np.quantile(t, 0.5)), "t90": float(np.quantile(t, 0.9)), "t100": float(t.max()),
                "messages": net.msgs, "dup_per_node": (net.msgs - (self.lat.n - 1)) / self.lat.n,
                "bytes": net.bytes}


def direct_broadcast(lat: LatencyModel, source: int, size: int, verify_s: float = 100e-6) -> Dict[str, float]:
    loop = EventLoop()
    net = Network(loop, lat)
    first = [math.inf] * lat.n
    first[source] = 0.0

    def on_msg(j: int):
        first[j] = loop.now

    for k in range(lat.n):
        if k != source:
            net.send(source, k, size, verify_s, on_msg)
    loop.run()
    t = np.array(first)
    return {"t50": float(np.quantile(t, 0.5)), "t90": float(np.quantile(t, 0.9)), "t100": float(t.max()),
            "messages": net.msgs, "dup_per_node": 0.0, "bytes": net.bytes}


# ----------------------------------------------------------------------- PBFT
@dataclass
class PBFTParams:
    n: int
    block_txs: int = 500
    tx_bytes: int = 320
    header_bytes: int = 256
    vote_bytes: int = 160
    viewchange_bytes: int = 600
    verify_s: float = 100e-6         # one signature verification
    sign_s: float = 60e-6            # one signature
    hash_s_per_tx: float = 1.0e-6    # SHA-256 of a transaction + Merkle work
    cores: int = 4                   # parallel transaction verification
    dissemination: str = "direct"    # "direct" or "gossip"
    gossip_degree: int = 8
    crashed: Sequence[int] = ()
    leader_crashed: bool = False
    view_change_timeout_s: float = 1.0

    @property
    def f(self) -> int:
        return (self.n - 1) // 3

    @property
    def block_bytes(self) -> int:
        return self.header_bytes + self.block_txs * self.tx_bytes


class PBFTSimulation:
    def __init__(self, p: PBFTParams, lat: LatencyModel, seed: int = 0):
        self.p, self.lat, self.seed = p, lat, seed

    def run(self, horizon_s: float = 60.0) -> Dict[str, float]:
        p = self.p
        n, f, q = p.n, p.f, 2 * p.f + 1
        loop = EventLoop()
        crashed = set(p.crashed)
        leader = 0
        if p.leader_crashed:
            crashed.add(leader)
        alive = set(range(n)) - crashed
        net = Network(loop, self.lat, alive)
        state = {i: {"pp": False, "prep": set(), "com": set(), "prepared": False, "committed": math.inf,
                     "vc": set(), "view": 0} for i in range(n)}
        block_cost = p.verify_s + p.block_txs * (p.verify_s / p.cores + p.hash_s_per_tx)
        graph = mesh_graph(n, p.gossip_degree, self.seed) if p.dissemination == "gossip" else None
        seen_block = [False] * n
        pending = [False] * n

        def block_cost_once(j: int) -> float:
            if pending[j]:
                return DEDUP_S
            pending[j] = True
            return block_cost

        def broadcast(i, size, cost, handler, *payload):
            signed = max(loop.now, net.cpu_free[i]) + p.sign_s   # sign once, then transmit
            net.cpu_free[i] = signed
            net.uplink_free[i] = max(net.uplink_free[i], signed)
            for k in range(n):
                if k != i:
                    net.send(i, k, size, cost, handler, *payload)

        # -------------------------------------------------- normal case
        def on_preprepare(j, view, frm=None):
            if state[j]["view"] != view or state[j]["pp"]:
                return
            state[j]["pp"] = True
            if graph is not None:  # relay the block to mesh peers
                for k in graph.neighbors(j):
                    if frm is None or k != frm:
                        net.send(j, k, p.block_bytes, block_cost_once, on_block_gossip, view, j)
            broadcast(j, p.vote_bytes, p.verify_s, on_prepare, view, j)
            state[j]["prep"].add(j)  # a backup's own PREPARE is part of its log
            check_prepared(j, view)

        def on_block_gossip(j, view, frm):
            if seen_block[j]:
                return
            seen_block[j] = True
            on_preprepare(j, view, frm)

        def on_prepare(j, view, frm):
            if state[j]["view"] != view:
                return
            state[j]["prep"].add(frm)
            check_prepared(j, view)

        def check_prepared(j, view):
            s = state[j]
            # prepared: pre-prepare + 2f matching PREPAREs from distinct backups
            if s["pp"] and not s["prepared"] and len(s["prep"]) >= 2 * f:
                s["prepared"] = True
                s["com"].add(j)
                broadcast(j, p.vote_bytes, p.verify_s, on_commit, view, j)
                check_committed(j)

        def on_commit(j, view, frm):
            if state[j]["view"] != view:
                return
            state[j]["com"].add(frm)
            check_committed(j)

        def check_committed(j):
            s = state[j]
            if s["prepared"] and s["committed"] == math.inf and len(s["com"]) >= q:
                s["committed"] = loop.now

        def propose(ldr, view):
            if ldr not in alive:
                return
            state[ldr]["pp"] = True
            seen_block[ldr] = True
            if graph is None:
                for k in range(n):
                    if k != ldr:
                        net.send(ldr, k, p.block_bytes, block_cost, on_preprepare, view)
            else:
                pending[ldr] = True
                for k in graph.neighbors(ldr):
                    net.send(ldr, k, p.block_bytes, block_cost_once, on_block_gossip, view, ldr)
            # the primary does not send PREPARE in PBFT; it already "prepared" its own proposal
            check_prepared(ldr, view)

        # -------------------------------------------------- view change
        def timeout(j):
            s = state[j]
            if s["committed"] < math.inf or j not in alive:
                return
            new_view = s["view"] + 1
            s["view"] = new_view
            s.update({"pp": False, "prep": set(), "com": set(), "prepared": False})
            broadcast(j, p.viewchange_bytes, p.verify_s, on_viewchange, new_view, j)
            on_viewchange(j, new_view, j)

        def on_viewchange(j, view, frm):
            new_leader = view % n
            if j != new_leader:
                return
            s = state[j]
            s["vc"].add(frm)
            if len(s["vc"]) == q:  # NEW-VIEW then re-propose
                broadcast(j, p.viewchange_bytes * q // 2, p.verify_s * q, on_newview, view)
                propose(j, view)

        def on_newview(j, view):
            s = state[j]
            if s["view"] < view:
                s["view"] = view
                s.update({"pp": False, "prep": set(), "com": set(), "prepared": False})

        loop.at(0.0, propose, leader, 0)
        if p.leader_crashed:
            for j in alive:
                loop.at(p.view_change_timeout_s, timeout, j)
        loop.run(until=horizon_s)

        honest = sorted(state[j]["committed"] for j in alive)
        quorum_t = honest[q - 1] if len(honest) >= q else math.inf
        return {"latency_quorum_s": quorum_t,
                "latency_all_honest_s": honest[-1] if honest else math.inf,
                "committed_nodes": int(sum(1 for t in honest if t < math.inf)),
                "messages": net.msgs, "bytes": net.bytes, "f": f, "n": n,
                "block_bytes": p.block_bytes}
