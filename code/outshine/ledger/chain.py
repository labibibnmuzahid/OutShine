"""A minimal permissioned ledger for OutShine registrations.

Block hash   : SHA-256 over the canonical header encoding
Header       : height || prev_hash || tx_root || timestamp || proposer || view
tx_root      : RFC 6962 Merkle root over the transactions' SHA-256 ids
Transactions : registration records signed with Ed25519 by the creator
Finality     : a block is final once it carries a quorum certificate (QC)
               of 2f+1 validator signatures over its hash (PBFT commit phase)

The ledger can be fully audited: every block hash, Merkle root, transaction
signature and QC is recomputed and checked.  Changing any byte of any stored
transaction changes its id, hence the block's tx_root, hence the block hash,
which then no longer matches the ``prev_hash`` of the successor block.
"""

from __future__ import annotations

import hashlib
import json
import struct
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from ..fingerprint.merkle import MerkleTree, leaf_hash


def _sha(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def pub_bytes(pk: Ed25519PublicKey) -> bytes:
    return pk.public_bytes(Encoding.Raw, PublicFormat.Raw)


@dataclass
class Transaction:
    body: Dict
    creator_pk: bytes
    signature: bytes

    def payload(self) -> bytes:
        return json.dumps(self.body, sort_keys=True, separators=(",", ":")).encode()

    @property
    def txid(self) -> bytes:
        return _sha(self.payload() + self.creator_pk + self.signature)

    def verify(self) -> bool:
        try:
            Ed25519PublicKey.from_public_bytes(self.creator_pk).verify(self.signature, self.payload())
            return True
        except InvalidSignature:
            return False

    def size(self) -> int:
        return len(self.payload()) + len(self.creator_pk) + len(self.signature)


def make_registration(sk: Ed25519PrivateKey, project_root: bytes, meta_cid: str, verdict: str = "ORIGINAL",
                      parent: Optional[str] = None, nonce: int = 0) -> Transaction:
    body = {"type": "REGISTER", "root": project_root.hex(), "meta": meta_cid, "verdict": verdict,
            "parent": parent, "nonce": nonce}
    payload = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    return Transaction(body, pub_bytes(sk.public_key()), sk.sign(payload))


@dataclass
class Block:
    height: int
    prev_hash: bytes
    txs: List[Transaction]
    timestamp: float
    proposer: int
    view: int = 0
    tx_root: bytes = b""
    qc: Dict[int, bytes] = field(default_factory=dict)  # validator id -> signature over block hash

    def __post_init__(self):
        if not self.tx_root:
            self.tx_root = self.compute_tx_root()

    def compute_tx_root(self) -> bytes:
        if not self.txs:
            return _sha(b"")
        return MerkleTree([leaf_hash(t.txid) for t in self.txs]).root

    def header(self) -> bytes:
        return (struct.pack(">Q", self.height) + self.prev_hash + self.tx_root +
                struct.pack(">dII", self.timestamp, self.proposer, self.view))

    @property
    def hash(self) -> bytes:
        return _sha(self.header())


class Ledger:
    def __init__(self, validators: Dict[int, Ed25519PublicKey], f: int):
        self.validators = validators
        self.f = f
        self.blocks: List[Block] = []
        self.root_index: Dict[str, tuple] = {}  # project root -> (height, tx position)

    @property
    def head_hash(self) -> bytes:
        return self.blocks[-1].hash if self.blocks else b"\x00" * 32

    def quorum(self) -> int:
        return 2 * self.f + 1

    def verify_qc(self, b: Block) -> bool:
        h = b.hash
        ok = 0
        for vid, sig in b.qc.items():
            pk = self.validators.get(vid)
            if pk is None:
                continue
            try:
                pk.verify(sig, h)
                ok += 1
            except InvalidSignature:
                pass
        return ok >= self.quorum()

    def append(self, b: Block, check_sigs: bool = True) -> None:
        if b.height != len(self.blocks):
            raise ValueError("bad height")
        if b.prev_hash != self.head_hash:
            raise ValueError("broken hash link")
        if b.tx_root != b.compute_tx_root():
            raise ValueError("bad tx root")
        if check_sigs:
            if not all(t.verify() for t in b.txs):
                raise ValueError("bad transaction signature")
            if not self.verify_qc(b):
                raise ValueError("missing quorum certificate")
        for i, t in enumerate(b.txs):
            r = t.body.get("root")
            if r in self.root_index:
                raise ValueError("duplicate project root")
            self.root_index[r] = (b.height, i)
        self.blocks.append(b)

    def audit(self, check_sigs: bool = True) -> Optional[int]:
        """Return the height of the first invalid block, or None if the chain is intact."""
        prev = b"\x00" * 32
        for b in self.blocks:
            if b.prev_hash != prev or b.tx_root != b.compute_tx_root():
                return b.height
            if check_sigs and (not all(t.verify() for t in b.txs) or not self.verify_qc(b)):
                return b.height
            prev = b.hash
        return None


def sign_block(b: Block, keys: Dict[int, Ed25519PrivateKey], signers: List[int]) -> None:
    h = b.hash
    for v in signers:
        b.qc[v] = keys[v].sign(h)


def now() -> float:
    return time.time()
