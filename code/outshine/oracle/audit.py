"""Private submissions: committed sketches checked by opening a few random files.

A creator who does not want to hand over a confidential project sends only the
file sketches.  Nothing then stops the creator from sending made-up sketches
for stolen files, unless the sketches are committed and spot-checked:

1. The sketch digest s stored in the registry is the Merkle root over the
   digests of the per-file sketch records, in the order of the project tree,
   and the commitment c binds it together with the project root R.
2. After receiving all records, every verifier privately draws q files with
   probability proportional to their size.  Sizes are part of the project
   leaves, so a creator who understates the size of a file can never verify
   that file against R later.
3. The creator opens the drawn files.  The verifier recomputes their digests
   and sketches and refuses to sign if any record differs.

If the records of files holding a fraction phi of the bytes are false, one
verifier misses them with probability (1 - phi)^q.  A quorum of t signatures
needs at least t - f honest signers, hence at most

    C(m - f, t - f) * (1 - phi)^(q (t - f)).
"""

from __future__ import annotations

import hashlib
from math import comb
from typing import Callable, Sequence

import numpy as np

from ..fingerprint.merkle import MerkleTree, leaf_hash
from .engine import FileSketch, Sketcher


def sketch_tree(records: Sequence[FileSketch]) -> MerkleTree:
    return MerkleTree([leaf_hash(hashlib.sha256(r.record()).digest()) for r in records])


def draw(sizes: Sequence[int], q: int, rng: np.random.Generator) -> np.ndarray:
    """Indices of the distinct files hit by q size-proportional draws."""
    p = np.maximum(np.asarray(sizes, dtype=float), 1.0)
    return np.unique(rng.choice(len(p), size=q, p=p / p.sum()))


def check_records(records: Sequence[FileSketch], root: bytes, sketch_digest: bytes) -> bool:
    """The records are consistent with both committed roots."""
    tree = MerkleTree.from_digests([(r.path, r.size, r.digest) for r in records])
    return tree.root == root and sketch_tree(records).root == sketch_digest


def audit(records: Sequence[FileSketch], open_file: Callable[[str], bytes], q: int, rng: np.random.Generator,
          sketcher: Sketcher) -> bool:
    """Open q size-proportional draws and recompute their records from the content."""
    for i in draw([r.size for r in records], q, rng):
        r = records[int(i)]
        if sketcher.file(r.path, open_file(r.path)).record() != r.record():
            return False
    return True


def quorum_miss_bound(phi: float, q: int, m: int, t: int, f: int) -> float:
    """Upper bound on the probability that false records covering a fraction phi of the bytes pass a quorum."""
    return min(1.0, comb(m - f, t - f) * (1.0 - phi) ** (q * (t - f)))
