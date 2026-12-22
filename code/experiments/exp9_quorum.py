"""Experiment 9 - what does a committee quorum cost on chain?

Three ways to prove that t of m verifiers approved a message, measured as
transactions on py-evm (Prague rules, EIP-2537 precompiles):

  ECDSA    t individual secp256k1 signatures (what OutShineRegistry uses);
           the signers are identified by their recovered addresses.
  BLS      one aggregated BLS12-381 signature plus a bitmap of absent members;
           the signers remain identifiable.  Best case: every member signs;
           worst case: exactly t members sign.
  Schnorr  one threshold Schnorr signature (as produced by FROST); constant
           cost, but nobody can tell which members signed.

Committees use the smallest threshold that the registry accepts, t = floor(2m/3) + 1.
"""

from __future__ import annotations

import os
import sys
import warnings

warnings.filterwarnings("ignore")
from common import CODE, SEED, env_info, save_json  # noqa: E402

sys.path.insert(0, os.path.join(CODE, "contracts"))
import harness as H  # noqa: E402
from eth_account import Account  # noqa: E402
from eth_utils import keccak  # noqa: E402
from hashlib import sha256  # noqa: E402
from py_ecc.bls.hash_to_curve import hash_to_G2  # noqa: E402
from py_ecc.optimized_bls12_381 import G1, curve_order, field_modulus, multiply, neg, normalize  # noqa: E402
from py_ecc.secp256k1 import secp256k1 as K  # noqa: E402

DST = b"OUTSHINE_BLS12381G2_XMD:SHA-256_SSWU_RO_V1"
SIZES = (4, 7, 10, 16, 31, 64, 100, 130, 200)
rng = __import__("random").Random(SEED + 9)


def fp(x) -> bytes:
    return int(x).to_bytes(64, "big")


def g1_key(p) -> tuple[bytes, bytes, bytes]:
    """Packed storage form of a G1 point: (x[0:16] || y[0:16], x[16:48], y[16:48])."""
    x, y = (int(c).to_bytes(48, "big") for c in normalize(p))
    return x[:16] + y[:16], x[16:], y[16:]


def g2_bytes(p) -> bytes:
    x, y = normalize(p)
    return b"".join(fp(c) for c in (*x.coeffs, *y.coeffs))


def gas(env, fn) -> int:
    return H.send(env, fn, env.accounts[0], gas=12_000_000)["gasUsed"] - 21_000


def reverts(fn) -> bool:
    try:
        fn.call({"gas": 12_000_000})
        return False
    except Exception:
        return True


def schnorr_sign(x: int, digest: bytes) -> tuple[int, int, int, int]:
    px, py = K.privtopub(x.to_bytes(32, "big"))
    parity = 27 + (py & 1)
    k = rng.randrange(1, K.N)
    rx, ry = K.multiply(K.G, k)
    r_addr = keccak(rx.to_bytes(32, "big") + ry.to_bytes(32, "big"))[12:]
    e = int.from_bytes(keccak(r_addr + px.to_bytes(32, "big") + bytes([parity]) + digest), "big") % K.N
    return px, parity, e, (k + e * x) % K.N


def main():
    env = H.new_env()
    digest = sha256(b"attestation").digest()
    h = hash_to_G2(digest, DST, sha256)
    rows, checks = [], {}
    for m in SIZES:
        t = 2 * m // 3 + 1
        row = {"m": m, "t": t}
        # --- ECDSA
        accts = sorted((Account.from_key(rng.randrange(1, 2 ** 255).to_bytes(32, "big")) for _ in range(m)), key=lambda a: int(a.address, 16))
        c, _ = H.deploy_plain(env, "QuorumECDSA", "quorum/QuorumECDSA.sol", [a.address for a in accts], t)
        sigs = [a.unsafe_sign_hash(digest).signature for a in accts[:t]]
        row["ecdsa"] = gas(env, c.functions.check(digest, sigs))
        assert reverts(c.functions.check(digest, sigs[:-1])) and reverts(c.functions.check(sha256(b"x").digest(), sigs))
        # --- BLS: the aggregate of signatures sk_i * H(m) equals (sum of sk_i) * H(m)
        sk = [rng.randrange(1, curve_order) for _ in range(m)]
        pk = [multiply(G1, s) for s in sk]
        total = multiply(G1, sum(sk) % curve_order)
        b, dep = H.deploy_plain(env, "QuorumBLS", "quorum/QuorumBLS.sol", g1_key(total), [g1_key(neg(p)) for p in pk], t)
        row["bls_deploy"] = dep["gasUsed"]
        sig_all = g2_bytes(multiply(h, sum(sk) % curve_order))
        row["bls_all_sign"] = gas(env, b.functions.check(digest, 0, sig_all))
        absent = sum(1 << i for i in range(m - t))
        sig_t = g2_bytes(multiply(h, sum(sk[m - t:]) % curve_order))
        row["bls_t_sign"] = gas(env, b.functions.check(digest, absent, sig_t))
        assert reverts(b.functions.check(digest, 0, sig_t))                       # claims signers who did not sign
        assert reverts(b.functions.check(sha256(b"x").digest(), absent, sig_t))   # other message
        more = absent | (1 << (m - 1))
        assert reverts(b.functions.check(digest, more, g2_bytes(multiply(h, sum(sk[m - t:-1]) % curve_order))))   # t - 1 signers
        if m == SIZES[0]:
            on_chain = b"".join(b.functions.hashToG2(digest).call({"gas": 5_000_000}))
            checks["hash_to_G2_matches_py_ecc"] = on_chain == g2_bytes(h)
            x, y = (int(v) for v in normalize(neg(G1)))
            src = open(os.path.join(CODE, "contracts", "quorum", "QuorumBLS.sol")).read().replace("0x", "")
            checks["generator_constants"] = all(v.to_bytes(64, "big")[i:i + 32].hex() in src for v in (x, y, field_modulus) for i in (0, 32))
        # --- threshold Schnorr
        px, parity, e, s = schnorr_sign(rng.randrange(1, K.N), digest)
        sc, _ = H.deploy_plain(env, "QuorumSchnorr", "quorum/QuorumSchnorr.sol", px, parity)
        row["schnorr"] = gas(env, sc.functions.check(digest, e, s))
        assert reverts(sc.functions.check(digest, e, (s + 1) % K.N)) and reverts(sc.functions.check(sha256(b"x").digest(), e, s))
        rows.append(row)
        print(row, flush=True)
    assert all(checks.values()), checks
    def slope(key, x):
        import numpy as np
        return [float(v) for v in np.polyfit([r[x] for r in rows], [r[key] for r in rows], 1)]
    fits = {"ecdsa_per_signer_and_base": slope("ecdsa", "t"),
            "bls_per_absent_and_base": [float(v) for v in __import__("numpy").polyfit([r["m"] - r["t"] for r in rows], [r["bls_t_sign"] for r in rows], 1)]}
    print(fits, checks)
    save_json("exp9_quorum.json", {"env": env_info(), "rows": rows, "fits": fits, "checks": checks,
                                   "note": "gas of a verification transaction minus the 21,000 base cost"})


if __name__ == "__main__":
    main()
