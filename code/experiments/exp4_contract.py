"""Experiment 4 - on-chain cost and security of the OutShine registry.

(a) Gas profile of every operation on py-evm (Prague rules), compiled with
    solc 0.8.30 (optimizer 200 runs): deployment, commit, reveal as a function
    of the committee threshold t, derivative reveal, file verification as a
    function of Merkle depth, challenge / resolve / rebind, and the hash-only
    baseline of the original white paper.
(b) Front-running experiment: an adversary who always wins transaction
    ordering copies every registration it sees in the mempool.  Measured on the
    real contracts for the naive (hash-only) registry and for OutShine.
(c) Committee-capture analysis (hypergeometric): probability that a randomly
    sampled t-of-m committee can forge an attestation (>= t malicious) or can
    censor an honest creator (< t honest), for a pool with malicious fraction beta.
(d) Fee model: registration cost for parametric gas and token prices.
"""

from __future__ import annotations

import hashlib
import os
import random
import secrets
import statistics as st
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

from common import CODE, RESULTS, SEED, env_info, save_json  # noqa: E402

sys.path.insert(0, os.path.join(CODE, "contracts"))
import harness as H  # noqa: E402
from eth_account import Account  # noqa: E402
from outshine.fingerprint.merkle import MerkleTree, leaf_hash  # noqa: E402
from outshine.oracle import Committee, cid_v1_raw  # noqa: E402
from scipy.stats import hypergeom  # noqa: E402

M = 7  # committee size used for the gas profile


def fresh_account(env, funder, eth=10):
    acct = Account.create()
    env.tester.add_account(acct.key.hex())
    env.w3.eth.send_transaction({"from": funder, "to": acct.address, "value": eth * 10 ** 18})
    return acct.address


def random_tree(n, rng):
    return MerkleTree([leaf_hash(rng.randbytes(32)) for _ in range(n)])


def gas_profile():
    env = H.new_env()
    gov = env.accounts[0]
    chain_id = env.w3.eth.chain_id
    probe = Committee.generate(M, chain_id, "0x" + "00" * 20, seed=11)
    reg, dep = H.deploy(env, probe.addresses, 1, sender=gov)
    cm = Committee(probe.accounts, chain_id, reg.address)
    rng = random.Random(SEED)
    out = {"deploy": dep["gasUsed"], "committee_size": M}

    # reveal vs threshold (each registration by a fresh creator: worst case, balance 0 -> 1)
    rev, com = {}, []
    tokens = []
    for t in (1, 2, 3, 4, 5, 6, 7):
        H.send(env, reg.functions.setThreshold(t), gov)
        g = []
        for _ in range(5):
            creator = fresh_account(env, gov)
            tree = random_tree(16, rng)
            tid, r1, r2 = H.register(env, reg, cm, cm.accounts[:t], creator, tree.root, tree.size)
            com.append(r1["gasUsed"])
            g.append(r2["gasUsed"])
            tokens.append((tid, creator))
        rev[t] = st.mean(g)
    out["commit"] = st.mean(com)
    out["reveal_by_threshold"] = rev
    print("deploy", out["deploy"], "commit", out["commit"], "reveal", rev, flush=True)

    # second registration by the same creator (balance 1 -> 2)
    H.send(env, reg.functions.setThreshold(5), gov)
    creator = tokens[-1][1]
    tree = random_tree(16, rng)
    _, _, r2 = H.register(env, reg, cm, cm.accounts[:5], creator, tree.root, tree.size)
    out["reveal_t5_returning_creator"] = r2["gasUsed"]
    # derivative with a declared parent
    parent = tokens[0][0]
    tree = random_tree(16, rng)
    _, _, r2 = H.register(env, reg, cm, cm.accounts[:5], fresh_account(env, gov), tree.root, tree.size,
                          verdict=2, parent=parent)
    out["reveal_t5_derivative"] = r2["gasUsed"]

    # file verification vs Merkle depth (gas of a transaction calling verifyFile)
    vf = []
    for d in range(0, 21):
        n = 2 ** d
        tree = random_tree(n, rng)
        creator = fresh_account(env, gov)
        # use a real file leaf at index n-1 so fileLeaf() is exercised
        path, content = "src/main.py", b"print('hello')\n"
        dig = hashlib.sha256(content).digest()
        leaves = list(tree.leaves)
        leaves[-1] = leaf_hash(len(path.encode()).to_bytes(2, "big") + path.encode() + dig)
        tree = MerkleTree(leaves)
        tid, _, _ = H.register(env, reg, cm, cm.accounts[:5], creator, tree.root, tree.size)
        proof = tree.proof(n - 1)
        ok = reg.functions.verifyFile(tid, path, dig, n - 1, proof).call()
        fn = reg.functions.verifyFile(tid, path, dig, n - 1, proof)
        est = fn.estimate_gas({"from": gov})
        used = H.send(env, fn, gov, gas=1_000_000)["gasUsed"]   # executed as a transaction
        raw = bytes.fromhex(fn._encode_transaction_data()[2:])
        zero = raw.count(0)
        calldata_gas = 4 * zero + 16 * (len(raw) - zero)
        vf.append({"depth": d, "leaves": n, "proof_len": len(proof), "valid": ok, "tx_gas": used,
                   "estimate_gas": est, "calldata_bytes": len(raw), "calldata_gas": calldata_gas,
                   "execution_gas": used - 21000 - calldata_gas})
    out["verify_file"] = vf
    print("verifyFile", [(v["depth"], v["tx_gas"]) for v in vf], flush=True)

    # disputes and key recovery
    stake = reg.functions.challengeStake().call()
    tid, owner = tokens[1]
    ev = secrets.token_bytes(32)
    out["challenge"] = H.send(env, reg.functions.challenge(tid, ev), gov, value=stake)["gasUsed"]
    dl = env.now() + 3600
    sigs = cm.resolution(cm.accounts[:5], token_id=tid, upheld=False, evidence=ev, round_=0, deadline=dl)
    out["resolve_dismissed_t5"] = H.send(env, reg.functions.resolve(tid, False, dl, sigs), gov)["gasUsed"]
    H.send(env, reg.functions.challenge(tid, ev), gov, value=stake)
    sigs = cm.resolution(cm.accounts[:5], token_id=tid, upheld=True, evidence=ev, round_=1, deadline=dl)
    out["resolve_upheld_t5"] = H.send(env, reg.functions.resolve(tid, True, dl, sigs), gov)["gasUsed"]
    tid, owner = tokens[2]
    new_owner = fresh_account(env, gov)
    sigs = cm.rebind(cm.accounts[:5], token_id=tid, new_owner=new_owner, nonce=0, deadline=dl)
    out["rebind_t5"] = H.send(env, reg.functions.rebind(tid, new_owner, dl, sigs), gov)["gasUsed"]

    # hash-only baseline (white paper design)
    naive, ndep = H.deploy_plain(env, "NaiveRegistry", "test/NaiveRegistry.sol")
    out["naive_deploy"] = ndep["gasUsed"]
    out["naive_register"] = H.send(env, naive.functions.register(secrets.token_bytes(32)), gov)["gasUsed"]
    print({k: v for k, v in out.items() if k not in ("verify_file", "reveal_by_threshold")}, flush=True)
    return out


def front_running(trials=200):
    """An adversary that always wins ordering copies every registration it observes."""
    env = H.new_env()
    gov, mallory = env.accounts[0], env.accounts[9]
    chain_id = env.w3.eth.chain_id
    probe = Committee.generate(5, chain_id, "0x" + "00" * 20, seed=12)
    reg, _ = H.deploy(env, probe.addresses, 3, sender=gov)
    cm = Committee(probe.accounts, chain_id, reg.address)
    naive, _ = H.deploy_plain(env, "NaiveRegistry", "test/NaiveRegistry.sol")
    rng = random.Random(SEED + 1)
    res = {"trials": trials, "naive": {"stolen": 0, "victim_owns": 0},
           "outshine": {"replay_reverted": 0, "own_commit_reverted": 0, "stolen": 0, "victim_owns": 0}}
    victims = [fresh_account(env, gov) for _ in range(8)]
    for i in range(trials):
        alice = victims[i % len(victims)]
        tree = random_tree(rng.randint(2, 64), rng)
        # --- naive registry: Mallory copies register(root) with a higher fee and is mined first
        try:
            H.send(env, naive.functions.register(tree.root), mallory)
        except Exception:
            pass
        try:
            H.send(env, naive.functions.register(tree.root), alice)
        except Exception:
            pass
        own = naive.functions.ownerOf(tree.root).call()
        res["naive"]["stolen"] += own == mallory
        res["naive"]["victim_owns"] += own == alice
        # --- OutShine: commit (hiding) -> reveal; Mallory sees the reveal in the mempool
        salt, meta, sketch = (secrets.token_bytes(32) for _ in range(3))
        H.send(env, reg.functions.commit(H.commitment(tree.root, meta, alice, salt)), alice)
        dl = env.now() + 3600
        sigs = cm.attest(cm.accounts[:3], root=tree.root, sketch_digest=sketch, meta_hash=meta, creator=alice,
                         verdict=1, parent=0, tree_size=tree.size, deadline=dl)
        args = H.reveal_args(tree.root, sketch, meta, salt, tree.size, 1, 0, dl, "ipfs://" + cid_v1_raw(meta))
        try:   # attack 1: verbatim replay of Alice's reveal, ordered first
            H.send(env, reg.functions.reveal(args, sigs), mallory)
        except Exception:
            res["outshine"]["replay_reverted"] += 1
        try:   # attack 2: commit to the same root under Mallory's address, then reveal with the copied sigs
            H.send(env, reg.functions.commit(H.commitment(tree.root, meta, mallory, salt)), mallory)
            H.send(env, reg.functions.reveal(args, sigs), mallory)
        except Exception:
            res["outshine"]["own_commit_reverted"] += 1
        H.send(env, reg.functions.reveal(args, sigs), alice)
        tid = reg.functions.tokenOfRoot(tree.root).call()
        o = reg.functions.ownerOf(tid).call()
        res["outshine"]["stolen"] += o == mallory
        res["outshine"]["victim_owns"] += o == alice
    print("front-running", res, flush=True)
    return res


def committee_capture():
    pool = 100
    configs = [(4, 3), (7, 5), (10, 7), (16, 11), (31, 21), (7, 4), (16, 9)]
    betas = [round(0.05 * i, 2) for i in range(0, 11)]
    rows = []
    for m, t in configs:
        for b in betas:
            K = int(round(b * pool))
            safety = float(hypergeom.sf(t - 1, pool, K, m))          # P[X >= t]
            liveness = float(hypergeom.sf(m - t, pool, K, m))        # P[m - X < t] = P[X > m - t]
            rows.append({"m": m, "t": t, "beta": b, "p_forge": safety, "p_censor": liveness})
    return {"pool": pool, "rows": rows}


def fee_model(g):
    reg_gas = g["commit"] + g["reveal_by_threshold"][5]
    scenarios = {
        "Ethereum L1": {"token_usd": 3000.0, "gwei": [0.5, 2.0, 10.0]},
        "Polygon PoS": {"token_usd": 0.25, "gwei": [30.0, 100.0, 300.0]},
        "Optimistic L2 (execution only)": {"token_usd": 3000.0, "gwei": [0.005, 0.02, 0.1]},
    }
    rows = []
    for name, s in scenarios.items():
        for gw in s["gwei"]:
            usd = reg_gas * gw * 1e-9 * s["token_usd"]
            rows.append({"network": name, "gwei": gw, "token_usd": s["token_usd"], "gas": reg_gas,
                         "usd_per_registration": usd})
    return {"registration_gas_t5": reg_gas, "rows": rows,
            "note": "illustrative prices; cost = gas x gas price x token price"}


def main():
    t0 = time.time()
    g = gas_profile()
    fr = front_running()
    cc = committee_capture()
    fm = fee_model(g)
    for r in fm["rows"]:
        print(f"{r['network']:32s} {r['gwei']:>7} gwei  ${r['usd_per_registration']:.4f}")
    for r in cc["rows"]:
        if r["beta"] in (0.1, 0.2, 0.3, 0.33):
            print(r)
    save_json(os.path.join(RESULTS, "exp4_contract.json"), {"env": env_info(), "gas": g, "front_running": fr,
                                               "committee": cc, "fees": fm, "runtime_s": time.time() - t0})


if __name__ == "__main__":
    main()
