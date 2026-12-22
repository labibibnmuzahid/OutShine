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
from concurrent.futures import ProcessPoolExecutor

warnings.filterwarnings("ignore")

from common import CODE, RESULTS, SEED, env_info, save_json  # noqa: E402

sys.path.insert(0, os.path.join(CODE, "contracts"))
import harness as H  # noqa: E402
from eth_account import Account  # noqa: E402
from outshine.fingerprint.merkle import MerkleTree, leaf_data, leaf_hash  # noqa: E402
from outshine.oracle import Committee  # noqa: E402
from scipy.stats import hypergeom  # noqa: E402

M, T = 7, 5  # committee of the gas profile and the front-running experiment


def fresh_account(env, funder, eth=10):
    acct = Account.create()
    env.tester.add_account(acct.key.hex())
    env.w3.eth.send_transaction({"from": funder, "to": acct.address, "value": eth * 10 ** 18})
    return acct.address


def random_tree(n, rng):
    return MerkleTree([leaf_hash(rng.randbytes(32)) for _ in range(n)])


def deploy_committee(env, m, t, seed):
    chain_id = env.w3.eth.chain_id
    probe = Committee.generate(m, chain_id, "0x" + "00" * 20, seed=seed)
    reg, dep = H.deploy(env, probe.addresses, t, sender=env.accounts[0])
    return reg, Committee(probe.accounts, chain_id, reg.address), dep["gasUsed"]


def gas_profile():
    env = H.new_env()
    gov = env.accounts[0]
    rng = random.Random(SEED)
    out = {"committee_size": M, "threshold": T}

    # reveal vs threshold: for every t the largest committee allowed by 3t > 2m
    # (each registration by a fresh creator: worst case, balance 0 -> 1)
    rev, com = {}, []
    for t in (1, 2, 3, 4, 5, 6, 7, 11, 21):
        m = -(-3 * t // 2) - 1
        reg, cm, dep = deploy_committee(env, m, t, 11 + t)
        g = []
        for _ in range(3):
            tree = random_tree(16, rng)
            _, r1, r2 = H.register(env, reg, cm, cm.accounts[:t], fresh_account(env, gov), tree.root, tree.size)
            com.append(r1["gasUsed"])
            g.append(r2["gasUsed"])
        rev[t] = {"m": m, "gas": st.mean(g)}
    out["commit"] = st.mean(com)
    out["reveal_by_threshold"] = rev

    reg, cm, out["deploy"] = deploy_committee(env, M, T, 21)
    signers = cm.accounts[:T]
    tokens = []
    for _ in range(3):
        creator = fresh_account(env, gov)
        tree = random_tree(16, rng)
        tid, _, _ = H.register(env, reg, cm, signers, creator, tree.root, tree.size)
        tokens.append((tid, creator))
    print("deploy", out["deploy"], "commit", out["commit"], "reveal", rev, flush=True)
    # second registration by the same creator (balance 1 -> 2)
    tree = random_tree(16, rng)
    _, _, r2 = H.register(env, reg, cm, signers, tokens[-1][1], tree.root, tree.size)
    out["reveal_returning_creator"] = r2["gasUsed"]
    # derivative with a declared parent
    tree = random_tree(16, rng)
    _, _, r2 = H.register(env, reg, cm, signers, fresh_account(env, gov), tree.root, tree.size, verdict=2,
                          parent=tokens[0][0])
    out["reveal_derivative"] = r2["gasUsed"]

    # file verification vs Merkle depth (gas of a transaction calling verifyFile)
    vf = []
    path, content = "src/main.py", b"print('hello')\n"
    dig = hashlib.sha256(content).digest()
    for d in range(0, 21, 2):
        n = 2 ** d
        leaves = list(random_tree(n, rng).leaves)
        leaves[-1] = leaf_hash(leaf_data(path, len(content), dig))     # a real file leaf at index n - 1
        tree = MerkleTree(leaves)
        tid, _, _ = H.register(env, reg, cm, signers, fresh_account(env, gov), tree.root, tree.size)
        proof = tree.proof(n - 1)
        fn = reg.functions.verifyFile(tid, path, len(content), dig, n - 1, proof)
        used = H.send(env, fn, gov, gas=1_000_000)["gasUsed"]          # executed as a transaction
        vf.append({"depth": d, "leaves": n, "proof_len": len(proof), "valid": fn.call(), "tx_gas": used})
    out["verify_file"] = vf
    print("verifyFile", [(v["depth"], v["tx_gas"], v["valid"]) for v in vf], flush=True)

    # disputes and key recovery
    stake = reg.functions.challengeStake().call()
    challenger = fresh_account(env, gov)
    tid, _ = tokens[1]
    ev = secrets.token_bytes(32)
    out["challenge"] = H.send(env, reg.functions.challenge(tid, ev), challenger, value=stake)["gasUsed"]
    dl = env.now() + 10 ** 6
    sigs = cm.resolution(signers, token_id=tid, upheld=False, evidence=ev, round_=0, deadline=dl)
    out["resolve_dismissed"] = H.send(env, reg.functions.resolve(tid, False, dl, sigs), gov)["gasUsed"]
    H.send(env, reg.functions.challenge(tid, ev), challenger, value=stake)
    sigs = cm.resolution(signers, token_id=tid, upheld=True, evidence=ev, round_=1, deadline=dl)
    out["resolve_upheld"] = H.send(env, reg.functions.resolve(tid, True, dl, sigs), gov)["gasUsed"]
    out["withdraw"] = H.send(env, reg.functions.withdraw(), challenger)["gasUsed"]
    tid, _ = tokens[0]
    H.send(env, reg.functions.challenge(tid, ev), challenger, value=stake)
    env.mine(H.RESOLUTION + 1)
    out["expire_challenge"] = H.send(env, reg.functions.expireChallenge(tid), gov)["gasUsed"]
    tid, _ = tokens[2]
    new_owner = fresh_account(env, gov)
    dl = env.now() + 10 ** 6
    sigs = cm.rebind(signers, token_id=tid, new_owner=new_owner, nonce=0, deadline=dl)
    out["rebind"] = H.send(env, reg.functions.rebind(tid, new_owner, dl, sigs), gov)["gasUsed"]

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
    reg, cm, _ = deploy_committee(env, M, T, 12)
    naive, _ = H.deploy_plain(env, "NaiveRegistry", "test/NaiveRegistry.sol")
    rng = random.Random(SEED + 1)
    res = {"trials": trials, "naive": {"stolen": 0, "victim_owns": 0},
           "outshine": {"replay_reverted": 0, "own_commit_reverted": 0, "stolen": 0, "victim_owns": 0}}
    victims = [fresh_account(env, gov) for _ in range(8)]

    def reverted(fn, sender):
        try:
            H.send(env, fn, sender)
            return False
        except Exception:
            return True

    for i in range(trials):
        alice = victims[i % len(victims)]
        tree = random_tree(rng.randint(2, 64), rng)
        # --- naive registry: Mallory copies register(root) with a higher fee and is mined first
        for who in (mallory, alice):
            reverted(naive.functions.register(tree.root), who)
        own = naive.functions.ownerOf(tree.root).call()
        res["naive"]["stolen"] += own == mallory
        res["naive"]["victim_owns"] += own == alice
        # --- OutShine: Mallory sees the pending reveal, including the salt and all signatures
        p = H.prepare(env, reg, cm, cm.accounts[:T], alice, tree.root, tree.size)
        # attack 1: verbatim replay of Alice's reveal, ordered first
        res["outshine"]["replay_reverted"] += reverted(reg.functions.reveal(p.args, p.sigs), mallory)
        # attack 2: her own commitment to the same project, revealed with the copied signatures
        root, sketch, meta, salt = p.args[:4]
        H.send(env, reg.functions.commit(H.commitment(root, sketch, meta, mallory, salt)), mallory)
        env.mine(H.CONTEST_WINDOW + 1)
        late = p.args[:7] + (env.block() - 1,) + p.args[8:]
        res["outshine"]["own_commit_reverted"] += reverted(reg.functions.reveal(late, p.sigs), mallory)
        H.send(env, reg.functions.reveal(p.args, p.sigs), alice)
        o = reg.functions.ownerOf(reg.functions.tokenOfRoot(tree.root).call()).call()
        res["outshine"]["stolen"] += o == mallory
        res["outshine"]["victim_owns"] += o == alice
    print("front-running", res, flush=True)
    return res


def committee_capture():
    pool = 100
    configs = [(4, 3), (7, 5), (10, 7), (16, 11), (31, 21), (7, 4), (16, 9)]   # the last two violate 3t > 2m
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
    reg_gas = g["commit"] + g["reveal_by_threshold"][5]["gas"]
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
    with ProcessPoolExecutor(2) as ex:
        jobs = [ex.submit(gas_profile), ex.submit(front_running)]
        g, fr = (j.result() for j in jobs)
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
