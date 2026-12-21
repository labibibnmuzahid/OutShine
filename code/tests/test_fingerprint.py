"""Unit tests for the OutShine fingerprinting layer (run: python -m pytest -q)."""

import hashlib
import io
import os
import random
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from outshine.fingerprint import (CodeFingerprinter, ImageFingerprinter, MerkleTree,
                                  MinHasher, MinHashLSH, HammingIndex, TextFingerprinter,
                                  jaccard, verify_inclusion)
from outshine.fingerprint.merkle import mth, leaf_hash
from outshine.fingerprint.image_fp import phash, dhash, ahash


def test_merkle_matches_rfc6962_reference_and_all_proofs_verify():
    rng = random.Random(1)
    for n in list(range(1, 70)) + [127, 128, 129, 1000]:
        leaves = [leaf_hash(rng.randbytes(40)) for _ in range(n)]
        t = MerkleTree(leaves)
        assert t.root == mth(leaves)
        for i in range(n) if n <= 129 else rng.sample(range(n), 50):
            p = t.proof(i)
            assert verify_inclusion(leaves[i], i, n, p, t.root)
            # wrong index or wrong leaf must fail
            if n > 1:
                assert not verify_inclusion(leaves[i], (i + 1) % n, n, p, t.root)
            assert not verify_inclusion(hashlib.sha256(b"x").digest(), i, n, p, t.root)


def test_merkle_root_is_order_independent_and_tamper_evident():
    files = [(f"src/f{i}.py", f"print({i})\n".encode()) for i in range(10)]
    r1 = MerkleTree.from_files(files).root
    r2 = MerkleTree.from_files(list(reversed(files))).root
    assert r1 == r2
    tampered = list(files)
    tampered[3] = (tampered[3][0], b"print(999)\n")
    assert MerkleTree.from_files(tampered).root != r1
    renamed = list(files)
    renamed[0] = ("src/other.py", renamed[0][1])
    assert MerkleTree.from_files(renamed).root != r1


SRC = '''
def mean(values):
    """Average."""
    total = 0
    for v in values:   # accumulate
        total += v
    return total / len(values)

class Stack:
    def __init__(self):
        self.items = []
    def push(self, item):
        self.items.append(item)
    def pop(self):
        return self.items.pop()
'''

RENAMED = '''
def avg(xs):
    s = 0
    for q in xs:
        s += q
    return s / len(xs)
class Pile:
    def __init__(self):
        self.data = []
    def push(self, e):
        self.data.append(e)
    def pop(self):
        return self.data.pop()
'''


def test_code_canonical_digest_is_rename_and_layout_invariant():
    fp = CodeFingerprinter(k=5, w=4)
    a, b = fp.fingerprint(SRC), fp.fingerprint(RENAMED)
    assert a.digest_raw != b.digest_raw
    assert a.digest_canonical == b.digest_canonical
    assert jaccard(a.fingerprints, b.fingerprints) == 1.0


def test_winnowing_guarantee_shared_run_detected():
    fp = CodeFingerprinter(k=5, w=4)
    rng = np.random.default_rng(0)
    for _ in range(200):
        n = 60
        a = rng.integers(0, 2**63, size=n, dtype=np.uint64)
        b = rng.integers(0, 2**63, size=n, dtype=np.uint64)
        L = 4 + 5 - 1  # w + k - 1 in units of k-gram hashes -> w hashes
        start_a, start_b = 10, 30
        b[start_b:start_b + 4] = a[start_a:start_a + 4]  # w shared consecutive hashes
        fa, fb = fp.winnow(a, 4), fp.winnow(b, 4)
        assert np.intersect1d(fa, fb).size >= 1, L


def test_minhash_estimate_is_unbiased():
    mh = MinHasher(num_perm=256, seed=7)
    rng = np.random.default_rng(3)
    errs = []
    for s in (0.2, 0.5, 0.8):
        base = rng.integers(0, 2**62, size=2000, dtype=np.uint64)
        k = int(2000 * s / (1 + s) * 2)  # choose overlap to get approx s
        a = base[:1000 + k // 2]
        b = base[1000 - k // 2:]
        true = jaccard(a, b)
        est = MinHasher.estimate(mh.signature(a), mh.signature(b))
        errs.append(abs(true - est))
    assert max(errs) < 0.08


def test_lsh_and_hamming_index():
    mh = MinHasher(128, seed=1)
    lsh = MinHashLSH(128, bands=32)
    rng = np.random.default_rng(5)
    base = rng.integers(0, 2**62, size=500, dtype=np.uint64)
    lsh.insert("orig", mh.signature(base))
    for i in range(50):
        lsh.insert(f"noise{i}", mh.signature(rng.integers(0, 2**62, size=500, dtype=np.uint64)))
    near = base.copy()
    near[:50] = rng.integers(0, 2**62, size=50, dtype=np.uint64)  # J ~ 0.82
    assert "orig" in lsh.query(mh.signature(near))
    hi = HammingIndex(chunks=4)
    codes = [int(rng.integers(0, 2**63)) for _ in range(2000)]
    for i, c in enumerate(codes):
        hi.insert(i, c)
    q = codes[17] ^ (1 << 3) ^ (1 << 40) ^ (1 << 60)  # distance 3
    for radius in (3, 8, 12):
        assert sorted(hi.query(q, radius)) == sorted(hi.scan(q, radius))
    assert (17, 3) in hi.query(q, 8)


def test_text_canonicalisation():
    tf = TextFingerprinter(k=3)
    a = tf.fingerprint("Blockchain  makes records TAMPER-evident.\n")
    b = tf.fingerprint("blockchain makes records tamper evident")
    assert a.digest_raw != b.digest_raw and a.digest_canonical == b.digest_canonical


def test_image_hashes_match_reference_library_and_survive_jpeg():
    import imagehash
    from PIL import Image, ImageOps
    rng = np.random.default_rng(11)
    arr = (rng.random((240, 320, 3)) * 255).astype(np.uint8)
    # smooth it so the image has low-frequency structure
    from scipy.ndimage import gaussian_filter
    arr = np.stack([gaussian_filter(arr[..., c], 12) for c in range(3)], -1)
    arr = ((arr - arr.min()) / (np.ptp(arr) + 1e-9) * 255).astype(np.uint8)
    img = Image.fromarray(arr)
    ref = imagehash.phash(img)
    ours = phash(img)
    ref_int = int(str(ref), 16)
    # imagehash packs bits MSB-first row-major; compare as bit multisets via distance
    ref_bits = np.array(ref.hash, dtype=bool).ravel()
    our_bits = np.array([(ours >> i) & 1 for i in range(64)], dtype=bool)
    assert (ref_bits != our_bits).sum() <= 2, (ref_int, ours)
    buf = io.BytesIO(); img.save(buf, "PNG")
    jb = io.BytesIO(); img.save(jb, "JPEG", quality=60)
    fpr = ImageFingerprinter()
    a, b = fpr.fingerprint(buf.getvalue()), fpr.fingerprint(jb.getvalue())
    assert a.digest_raw != b.digest_raw
    assert (a.phash ^ b.phash).bit_count() <= 6
    assert ImageFingerprinter.rpf_distance(b, a) <= 6
    # RPF-256 (the evaluated detector): JPEG copy close, mirrored copy found via the mirror hash
    assert ImageFingerprinter.rpf256_distance(b, a) <= 24
    mb = io.BytesIO(); ImageOps.mirror(img).save(mb, "PNG")
    m = fpr.fingerprint(mb.getvalue())
    assert ImageFingerprinter.rpf256_distance(m, a) <= 24 < (m.phash256 ^ a.phash256).bit_count()
