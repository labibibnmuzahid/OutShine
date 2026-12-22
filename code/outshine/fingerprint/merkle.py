"""RFC 6962 / RFC 9162 Merkle tree over SHA-256 with inclusion proofs.

A project is a set of files.  Each file contributes one *leaf*:

    leaf_data = uint16_be(len(path)) || utf8(path) || uint64_be(size) || SHA-256(file bytes)
    leaf_hash = SHA-256(0x00 || leaf_data)
    node_hash = SHA-256(0x01 || left || right)

The 0x00 / 0x01 prefixes provide domain separation between leaves and
interior nodes, which prevents the classic second-pre-image attack in
which an interior node is presented as a leaf (RFC 6962, Sec. 2.1).
Leaves are sorted by path so that the root (the *project digest*) is
independent of file-system enumeration order.  The file size is part of the
leaf so that verifiers can sample files in proportion to their size when they
audit sketches (outshine.oracle.audit) without trusting the creator: a file
registered with a false size can never be verified against the root.

The tree shape is the left-balanced tree of RFC 6962: it is built bottom-up
and an unpaired last node is promoted unchanged to the next level.  Proofs
are therefore identical to Certificate-Transparency audit paths and can be
checked with the RFC 9162 algorithm, which the Solidity registry also
implements on-chain.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Iterable, List, Sequence, Tuple

LEAF_PREFIX = b"\x00"
NODE_PREFIX = b"\x01"


def _h(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def leaf_data(path: str, size: int, file_digest: bytes) -> bytes:
    p = path.encode("utf-8")
    if len(p) > 0xFFFF:
        raise ValueError("path too long")
    if len(file_digest) != 32:
        raise ValueError("file digest must be 32 bytes")
    return len(p).to_bytes(2, "big") + p + size.to_bytes(8, "big") + file_digest


def leaf_hash(data: bytes) -> bytes:
    return _h(LEAF_PREFIX + data)


def node_hash(left: bytes, right: bytes) -> bytes:
    return _h(NODE_PREFIX + left + right)


@dataclass
class MerkleTree:
    """Left-balanced (RFC 6962) Merkle tree built from leaf hashes."""

    leaves: List[bytes]
    levels: List[List[bytes]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.leaves:
            raise ValueError("a Merkle tree needs at least one leaf")
        self.levels = [list(self.leaves)]
        cur = self.levels[0]
        while len(cur) > 1:
            nxt = [node_hash(cur[i], cur[i + 1]) for i in range(0, len(cur) - 1, 2)]
            if len(cur) % 2 == 1:
                nxt.append(cur[-1])  # promote unpaired node unchanged
            self.levels.append(nxt)
            cur = nxt

    # ------------------------------------------------------------------ build
    @classmethod
    def from_files(cls, files: Iterable[Tuple[str, bytes]]) -> "MerkleTree":
        """Build the project tree from ``(path, content_bytes)`` pairs."""
        entries = sorted(((p, len(c), _h(c)) for p, c in files), key=lambda e: e[0])
        return cls([leaf_hash(leaf_data(p, n, d)) for p, n, d in entries])

    @classmethod
    def from_digests(cls, entries: Iterable[Tuple[str, int, bytes]]) -> "MerkleTree":
        """Build from ``(path, size, sha256_digest)`` triples (content already hashed)."""
        entries = sorted(entries, key=lambda e: e[0])
        return cls([leaf_hash(leaf_data(p, n, d)) for p, n, d in entries])

    # ------------------------------------------------------------- accessors
    @property
    def root(self) -> bytes:
        return self.levels[-1][0]

    @property
    def size(self) -> int:
        return len(self.leaves)

    def proof(self, index: int) -> List[bytes]:
        """Audit path for leaf ``index`` (RFC 6962 PATH(m, D[n]))."""
        if not 0 <= index < self.size:
            raise IndexError(index)
        path: List[bytes] = []
        i = index
        for level in self.levels[:-1]:
            if i % 2 == 1:
                path.append(level[i - 1])
            elif i + 1 < len(level):
                path.append(level[i + 1])
            # else: node was promoted, no sibling at this level
            i //= 2
        return path


def verify_inclusion(leaf: bytes, index: int, tree_size: int,
                     path: Sequence[bytes], root: bytes) -> bool:
    """RFC 9162 Sec. 2.1.3.2 inclusion-proof verification."""
    if index >= tree_size:
        return False
    fn, sn, r = index, tree_size - 1, leaf
    for p in path:
        if sn == 0:
            return False
        if (fn & 1) or fn == sn:
            r = node_hash(p, r)
            if not (fn & 1):
                while fn != 0 and not (fn & 1):
                    fn >>= 1
                    sn >>= 1
        else:
            r = node_hash(r, p)
        fn >>= 1
        sn >>= 1
    return sn == 0 and r == root


def mth(leaves: Sequence[bytes]) -> bytes:
    """Recursive RFC 6962 Merkle Tree Hash (reference implementation, for tests)."""
    n = len(leaves)
    if n == 1:
        return leaves[0]
    k = 1
    while k * 2 < n:
        k *= 2
    return node_hash(mth(leaves[:k]), mth(leaves[k:]))
