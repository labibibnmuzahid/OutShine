"""Experiment 2 - cost and tamper-evidence of the cryptographic layer.

  (a) SHA-256 throughput vs input size
  (b) signature costs (Ed25519, ECDSA P-256, ECDSA secp256k1)
  (c) RFC 9162 Merkle tree: build time, proof size, verification time vs n
  (d) tamper detection and O(log n) localisation on a 256-file project
  (e) real-project registration cost: Merkle root of the whole CPython stdlib
  (f) ledger append / audit throughput and tamper detection
  (g) birthday-bound collision probabilities
"""

from __future__ import annotations

import hashlib
import math
import os
import random
import statistics
import time

import numpy as np
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

from common import SEED, env_info, save_json
from outshine.fingerprint.merkle import MerkleTree, verify_inclusion
from outshine.ledger.chain import Block, Ledger, make_registration, sign_block


def timeit(fn, n: int, reps: int = 5) -> float:
    """Median over ``reps`` of the mean time per call (seconds)."""
    out = []
    for _ in range(reps):
        t = time.perf_counter()
        for _ in range(n):
            fn()
        out.append((time.perf_counter() - t) / n)
    return statistics.median(out)


def sha_throughput():
    res = []
    for size in (64, 1024, 16 * 1024, 256 * 1024, 1 << 20, 16 << 20):
        b = os.urandom(size)
        n = max(3, int(5e7 // size))
        t = timeit(lambda: hashlib.sha256(b).digest(), n)
        res.append({"bytes": size, "us": t * 1e6, "MBps": size / t / 1e6})
    return res


def signature_costs():
    msg = os.urandom(320)
    out = {}
    sk = ed25519.Ed25519PrivateKey.generate()
    pk, sig = sk.public_key(), sk.sign(msg)
    out["ed25519"] = {"sign_us": 1e6 * timeit(lambda: sk.sign(msg), 2000),
                      "verify_us": 1e6 * timeit(lambda: pk.verify(sig, msg), 2000)}
    for name, curve in (("ecdsa_p256", ec.SECP256R1()), ("ecdsa_secp256k1", ec.SECP256K1())):
        k = ec.generate_private_key(curve)
        p = k.public_key()
        s = k.sign(msg, ec.ECDSA(hashes.SHA256()))
        out[name] = {"sign_us": 1e6 * timeit(lambda: k.sign(msg, ec.ECDSA(hashes.SHA256())), 1000),
                     "verify_us": 1e6 * timeit(lambda: p.verify(s, msg, ec.ECDSA(hashes.SHA256())), 1000)}
    return out


def merkle_scaling():
    res = []
    rng = random.Random(SEED)
    for k in range(4, 21, 2):
        n = 1 << k
        leaves = [hashlib.sha256(rng.randbytes(32)).digest() for _ in range(n)]
        t0 = time.perf_counter()
        tree = MerkleTree(leaves)
        build = time.perf_counter() - t0
        idx = [rng.randrange(n) for _ in range(200)]
        proofs = [(i, tree.proof(i)) for i in idx]
        t0 = time.perf_counter()
        ok = all(verify_inclusion(leaves[i], i, n, p, tree.root) for i, p in proofs)
        ver = (time.perf_counter() - t0) / len(proofs)
        res.append({"n": n, "build_s": build, "proof_hashes": len(proofs[0][1]),
                    "proof_bytes": 32 * len(proofs[0][1]), "verify_us": ver * 1e6, "all_valid": ok})
    return res


def tamper_detection(trials: int = 10_000, n_files: int = 256):
    rng = random.Random(SEED + 1)
    files = [(f"src/module_{i:03d}.py", rng.randbytes(rng.randint(1_000, 50_000))) for i in range(n_files)]
    entry = lambda path, data: (path, len(data), hashlib.sha256(data).digest())
    entries = [entry(*f) for f in files]
    honest = MerkleTree.from_digests(entries)
    assert honest.root == MerkleTree.from_files(files).root
    detected, comparisons, located = 0, [], 0
    order = sorted(range(n_files), key=lambda i: files[i][0])
    for _ in range(trials):
        i = rng.randrange(n_files)
        path, data = files[i]
        pos = rng.randrange(len(data))
        bad = bytearray(data)
        bad[pos] ^= 1 << rng.randrange(8)
        t = MerkleTree.from_digests(entries[:i] + [entry(path, bytes(bad))] + entries[i + 1:])
        if t.root != honest.root:
            detected += 1
        # top-down localisation: follow the mismatching child at each level
        lvl = len(t.levels) - 1
        node, cmp = 0, 0
        while lvl > 0:
            below_h, below_t = honest.levels[lvl - 1], t.levels[lvl - 1]
            left = 2 * node
            cmp += 1
            if left < len(below_h) and below_h[left] != below_t[left]:
                node = left
            else:
                node = left + 1 if left + 1 < len(below_h) else left
            lvl -= 1
        comparisons.append(cmp)
        if order[node] == i:
            located += 1
    return {"trials": trials, "files": n_files, "detected": detected, "detection_rate": detected / trials,
            "localised": located, "mean_comparisons": float(np.mean(comparisons)),
            "log2_n": math.log2(n_files)}


def stdlib_project():
    root = os.path.dirname(os.__file__)
    files = []
    for dp, _, fns in os.walk(root):
        if "site-packages" in dp or "dist-packages" in dp or "__pycache__" in dp:
            continue
        for fn in fns:
            p = os.path.join(dp, fn)
            try:
                with open(p, "rb") as fh:
                    files.append((os.path.relpath(p, root), fh.read()))
            except OSError:
                pass
    total = sum(len(c) for _, c in files)
    t0 = time.perf_counter()
    digests = [(p, len(c), hashlib.sha256(c).digest()) for p, c in files]
    t_hash = time.perf_counter() - t0
    t0 = time.perf_counter()
    tree = MerkleTree.from_digests(digests)
    t_tree = time.perf_counter() - t0
    return {"files": len(files), "bytes": total, "hash_s": t_hash, "tree_s": t_tree,
            "root": tree.root.hex(), "proof_hashes": len(tree.proof(0))}


def ledger_bench():
    rng = random.Random(SEED + 2)
    n_val, f = 4, 1
    vkeys = {i: ed25519.Ed25519PrivateKey.generate() for i in range(n_val)}
    users = [ed25519.Ed25519PrivateKey.generate() for _ in range(50)]
    out = []
    for blocks in (50, 100, 200, 400):
        led = Ledger({i: k.public_key() for i, k in vkeys.items()}, f)
        B = 100
        t_append = 0.0
        for h in range(blocks):
            txs = [make_registration(rng.choice(users), rng.randbytes(32), f"bafy{rng.getrandbits(64):x}",
                                     nonce=h * B + j) for j in range(B)]
            b = Block(h, led.head_hash, txs, 1.7e9 + h, h % n_val)
            sign_block(b, vkeys, list(range(2 * f + 1)))
            t0 = time.perf_counter()
            led.append(b)
            t_append += time.perf_counter() - t0
        t0 = time.perf_counter()
        ok = led.audit(check_sigs=True)
        t_audit_sig = time.perf_counter() - t0
        t0 = time.perf_counter()
        led.audit(check_sigs=False)
        t_audit_hash = time.perf_counter() - t0
        # tamper with one stored transaction and re-audit
        hb = rng.randrange(blocks)
        victim = led.blocks[hb].txs[rng.randrange(B)]
        victim.body["meta"] = "bafyTAMPERED"
        found = led.audit(check_sigs=False)
        out.append({"blocks": blocks, "txs": blocks * B, "append_tx_per_s": blocks * B / t_append,
                    "audit_with_sigs_s": t_audit_sig, "audit_hash_only_s": t_audit_hash,
                    "intact_before": ok is None, "tampered_block": hb, "detected_at": found})
    return out


def birthday():
    rows = []
    for bits in (32, 64, 128, 160, 256):
        row = {"bits": bits}
        for n in (1e6, 1e9, 1e12):
            x = n * (n - 1) / 2 / 2.0 ** bits
            p = -math.expm1(-x) if x < 700 else 1.0
            row[f"N={n:.0e}"] = p
        rows.append(row)
    return rows


def run():
    out = {"env": env_info(), "sha256": sha_throughput(), "signatures": signature_costs(),
           "merkle": merkle_scaling(), "tamper": tamper_detection(), "stdlib_project": stdlib_project(),
           "ledger": ledger_bench(), "birthday": birthday()}
    save_json("exp2_crypto.json", out)
    return out


if __name__ == "__main__":
    o = run()
    for k in ("sha256", "signatures", "merkle", "tamper", "stdlib_project", "ledger", "birthday"):
        print(k, o[k])
