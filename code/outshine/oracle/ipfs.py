"""Content identifiers compatible with IPFS (CIDv1, raw codec, sha2-256 multihash).

For a single-block file added with ``--cid-version=1 --raw-leaves`` the CID is

    'b' + base32lower( 0x01 || 0x55 || 0x12 || 0x20 || SHA-256(bytes) )

so the metadata JSON and the similarity sketch published by OutShine are
addressed by their SHA-256 digests, exactly like the on-chain records.
"""

from __future__ import annotations

import base64
import hashlib

CIDV1, RAW, SHA2_256, LEN32 = 0x01, 0x55, 0x12, 0x20


def cid_v1_raw(data: bytes) -> str:
    mh = bytes([SHA2_256, LEN32]) + hashlib.sha256(data).digest()
    cid = bytes([CIDV1, RAW]) + mh
    return "b" + base64.b32encode(cid).decode().lower().rstrip("=")


def digest_from_cid(cid: str) -> bytes:
    raw = cid[1:].upper()
    raw += "=" * (-len(raw) % 8)
    b = base64.b32decode(raw)
    assert b[:4] == bytes([CIDV1, RAW, SHA2_256, LEN32]), "not a CIDv1 raw sha2-256"
    return b[4:]
