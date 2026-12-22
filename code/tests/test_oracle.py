"""Unit tests of the verification oracle: calibration, engine, verifier rules, sketch audit, anchors.

The small corpus consists of modules of the Python standard library, so the
tests need no downloads.
"""

import itertools
import os
import random
import sys
import sysconfig

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from outshine.fingerprint import CodeFingerprinter  # noqa: E402
from outshine.fingerprint.anchors import code_anchors  # noqa: E402
from outshine.oracle import (Background, Calibration, OracleConfig, ProjectIndex, RankFusion, Registry, Sketcher,  # noqa: E402
                             Submission, Verdict, VerifierNode, audit, check_records, conformal_threshold, pool,
                             quorum_miss_bound, sketch_tree)
from outshine.fingerprint.merkle import MerkleTree  # noqa: E402

VIEWS = ("normalised", "raw", "anchors")


# ---------------------------------------------------------------- conformal p-values
def brute_force_p(cal: np.ndarray, x: np.ndarray) -> float:
    """The definition in the paper, literally: ranks among the other n values, linear beyond their maximum."""
    n, k = cal.shape
    Z = np.vstack([cal, x])
    G = np.empty(n + 1)
    for i in range(n + 1):
        g = []
        for v in range(k):
            others, s = np.delete(Z[:, v], i), np.sort(Z[:, v])
            scale = max(s[int(0.9 * (n + 1))] - s[(n + 1) // 2], 1e-9)
            g.append(1 + (Z[i, v] - others.max()) / scale if Z[i, v] > others.max() else (others < Z[i, v]).mean())
        G[i] = max(g)
    return (1 + (G[:n] >= G[n]).sum()) / (n + 1)


@pytest.mark.parametrize("ties", [False, True])
def test_p_value_matches_definition(ties):
    rng = np.random.default_rng(3)
    for n, k in itertools.product((5, 30), (1, 3)):
        cal, new = np.exp(rng.standard_normal((n, k))), np.exp(1.5 * rng.standard_normal((40, k)))
        if ties:
            cal, new = np.round(cal), np.round(new)
        f = RankFusion({v: cal[:, v] for v in range(k)})
        p = f.p_value({v: new[:, v] for v in range(k)})
        assert np.allclose(p, [brute_force_p(cal, x) for x in new], atol=1e-12)


def test_p_value_is_valid_for_dependent_views():
    rng = np.random.default_rng(4)
    rates = []
    for _ in range(300):
        z = rng.standard_normal((160, 1))
        s = np.exp(0.6 * z + rng.standard_normal((160, 3)))
        f = RankFusion({v: s[:60, v] for v in range(3)})
        rates.append((f.p_value({v: s[60:, v] for v in range(3)}) <= 0.05 + 1e-12).mean())
    assert np.mean(rates) <= 3 / 61 + 3 * np.std(rates) / np.sqrt(len(rates))


def test_conformal_threshold_keeps_the_level_in_sample():
    rng = np.random.default_rng(5)
    for _ in range(50):
        c = np.round(rng.random(97), 2)
        t = conformal_threshold(c, 0.05)
        assert (c >= t).sum() <= 4


# --------------------------------------------------------------------------- engine
@pytest.fixture(scope="module")
def corpus():
    lib = sysconfig.get_paths()["stdlib"]
    names = sorted(f for f in os.listdir(lib) if f.endswith(".py") and not f.startswith("_") and 6_000 < os.path.getsize(os.path.join(lib, f)) < 90_000)
    random.Random(1).shuffle(names)
    sk = Sketcher()
    src = {n: open(os.path.join(lib, n), encoding="utf-8").read() for n in names[:110]}
    return src, {n: sk.project([(n, s)]) for n, s in src.items()}


@pytest.fixture(scope="module")
def world(corpus):
    src, sk = corpus
    names = list(src)
    P = {n: pool(sk[n]) for n in names}
    B = Background([P[n] for n in names[:30]])
    return src, sk, names, P, B


def fresh(world, n_reg=12, alpha=0.05):
    src, sk, names, P, B = world
    C = Calibration(B, [P[n] for n in names[30:80]], alpha=alpha)
    reg = names[80:80 + n_reg]
    return ProjectIndex(B, C, [P[n] for n in reg], merge_every=5), reg, names[80 + n_reg:]


def test_chance_shares_leave_the_project_out(world):
    """Pinned chance shares equal a direct computation in which every background project is held out."""
    *_, names, P, B = world
    q = P[names[90]]
    for v in VIEWS:
        shares = []
        for b in names[:30]:
            others = [P[n][v] for n in names[:30] if n != b]
            df = lambda a: sum(np.isin(a, o, assume_unique=True).astype(float) for o in others)
            w = np.log(30 / (df(P[b][v]) + 1))
            shares.append(w[np.isin(P[b][v], q[v])].sum() / max(w.sum(), 1e-9))
        assert B.chance(q)[v] == pytest.approx(np.mean(shares), rel=1e-9)


def test_scores_do_not_depend_on_segments_or_order(world):
    ix, reg, rest = fresh(world)
    P, B = world[3], world[4]
    one_by_one, _, _ = fresh(world, n_reg=0)
    for n in reg:
        one_by_one.add(P[n])
    for n in rest[:4]:
        a, b, pair = ix.scores(P[n]), one_by_one.scores(P[n]), [B.pair(P[n], P[r]) for r in reg]
        for v in VIEWS:
            assert np.allclose(a[v], b[v]) and np.allclose(a[v], [p[v] for p in pair])
        assert ix.evaluate(P[n]).p_value == one_by_one.evaluate(P[n]).p_value
    assert B.pair(P[reg[0]], P[rest[0]]) == B.pair(P[rest[0]], P[reg[0]])


def test_pending_works_count_as_registered(world):
    ix, _, rest = fresh(world)
    P = world[3]
    x, others = P[rest[0]], [P[rest[1]], P[rest[2]]]
    before = ix.evaluate(x, others)
    for o in others:
        ix.add(o)
    after = ix.evaluate(x)
    assert before.p_value == after.p_value and before.scores == pytest.approx(after.scores)
    assert fresh(world, n_reg=0)[0].evaluate(x).p_value == 1.0            # nothing to compare with


def test_copies_are_flagged_and_attributed(world):
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "experiments"))
    import code_transforms as ct
    ix, reg, rest = fresh(world)
    src, _, _, P, _ = world
    sk = Sketcher()
    for i, n in enumerate(reg[:6]):
        for t in ("T0_exact", "T1b_relayout", "T2a_rename", "T3a_insert"):
            m = ix.evaluate(pool(sk.project([("copied.py", ct.apply(t, src[n], random.Random(i)))])))
            assert ix.flagged(m) and m.project == i, (n, t, m)
    assert sum(ix.flagged(ix.evaluate(P[n])) for n in rest) <= 4          # of 18 unrelated modules, at alpha = 5 %


def test_oracle_config_digest_covers_every_field():
    base = OracleConfig()
    changed = [OracleConfig(k=13), OracleConfig(w=9), OracleConfig(raw_k=6), OracleConfig(mu=51.0), OracleConfig(alpha=0.04),
               OracleConfig(floor=0.06), OracleConfig(views=VIEWS[:2]), OracleConfig(background="x"), OracleConfig(calibration="x"), OracleConfig(version="3")]
    assert len({c.digest() for c in changed + [base]}) == len(changed) + 1 and base.digest() == OracleConfig().digest()


def test_boundary_moves_only_if_a_calibration_project_is_lifted(world):
    """Registrations that lift no calibration project leave every verdict unchanged; bundles of calibration projects are noticed."""
    P, names = world[3], world[2]
    ix, _, rest = fresh(world, alpha=0.1)
    C, quiet = ix.calibration, 0
    probes = [ix.scores(P[n]) for n in names[:30] + rest]
    verdicts = lambda: [bool(C.beyond({v: np.array([s[v].max()]) for v in VIEWS})[0]) for s in probes]
    for n in rest:
        before, lifts = verdicts(), len(C.lifted(P[n]))
        C.register([P[n]])
        if lifts == 0:
            quiet += 1
            assert verdicts() == before
    assert quiet > 0
    bundle = {v: np.unique(np.concatenate([P[n][v] for n in names[30:40]])) for v in VIEWS}
    assert len(C.lifted(bundle)) >= 5
    x = P[rest[0]]
    assert ix.evaluate(x, [bundle]).p_value == ix.evaluate(x, []).p_value or ix.evaluate(x, [bundle]).other == 0     # does not blind the test


# -------------------------------------------------------------------------- verifier
def node_for(world, **kw):
    ix, reg, rest = fresh(world)
    blocks = {}
    node = VerifierNode(Registry(ix, {bytes([i]) * 32: i for i in range(len(reg))}), 5, lambda c: blocks.get(c, 0), **kw)
    node.cleared.update(bytes([tag]) * 32 for tag in range(10))          # reviews are tested separately
    return node, blocks, reg, rest


def sub(world, blocks, name, block, tag, parent=None, extra=()):
    P = world[3]
    s = P[name] if not extra else {v: np.unique(np.concatenate([P[n][v] for n in (name, *extra)])) for v in VIEWS}
    c = bytes([tag]) * 32
    blocks[c] = block
    return Submission(c, f"0x{tag:040x}", bytes([255 - tag]) * 32, s, parent)


def test_verifier_waits_for_the_contest_window(world):
    node, blocks, _, rest = node_for(world)
    a = sub(world, blocks, rest[0], 10, 1)
    assert node.receive(a)
    assert node.sign(a, 14).verdict == Verdict.NONE and not node.signed
    assert node.sign(a, 15).verdict == Verdict.ORIGINAL and a.commitment in node.signed
    assert not node.receive(Submission(b"\x09" * 32, "0x0", b"\x01" * 32, a.sketch))        # not committed on the ledger


def test_earlier_commitment_wins(world):
    node, blocks, _, rest = node_for(world)
    first, copy, other = (sub(world, blocks, n, b, t) for n, b, t in ((rest[0], 10, 1), (rest[0], 11, 2), (rest[1], 9, 3)))
    for s in (copy, first, other):
        node.receive(s)
    d = node.sign(copy, 20)
    assert d.verdict == Verdict.DUPLICATE and "earlier" in d.reason and copy.commitment not in node.pending
    assert node.sign(first, 20).verdict == Verdict.ORIGINAL
    assert node.sign(other, 20).verdict == Verdict.ORIGINAL
    old_rules, blocks, _, rest = node_for(world, check_pending=False)
    first, copy = sub(world, blocks, rest[0], 10, 1), sub(world, blocks, rest[0], 11, 2)
    old_rules.receive(first); old_rules.receive(copy)
    assert old_rules.sign(copy, 20).verdict == Verdict.ORIGINAL                               # the flaw of version 1


def test_verifier_never_signs_two_conflicting_works(world):
    node, blocks, _, rest = node_for(world, validity=50)
    late, early = sub(world, blocks, rest[0], 12, 1), sub(world, blocks, rest[0], 10, 2)
    node.receive(late)
    assert node.sign(late, 17).verdict == Verdict.ORIGINAL                                    # the earlier work has not arrived
    node.receive(early)
    assert node.sign(early, 20).verdict == Verdict.DUPLICATE
    again = sub(world, blocks, rest[0], 60, 3)
    node.receive(again)
    assert node.sign(again, 66).verdict == Verdict.DUPLICATE                                  # attestation usable until block 67
    node.receive(again)
    assert node.sign(again, 68).verdict == Verdict.ORIGINAL                                   # expired and never registered


def test_poisonous_work_needs_a_review(world):
    node, blocks, reg, rest = node_for(world)
    names = world[2]
    ix = node.registry.index
    bundles = (names[i:i + 5] for i in range(30, 75, 3))                     # five calibration projects each
    pick = next(b for b in bundles if not ix.flagged(ix.evaluate(sub(world, blocks, b[0], 10, 11, extra=b[1:]).sketch)))
    bad = sub(world, blocks, pick[0], 10, 11, extra=pick[1:])
    node.receive(bad)
    d = node.sign(bad, 20)
    assert d.verdict == Verdict.NONE and d.reason == "needs a review" and len(d.review) >= 3 and not node.signed
    node.cleared.add(bad.commitment)
    assert node.sign(bad, 20).verdict == Verdict.ORIGINAL


def test_declared_parents(world):
    node, blocks, reg, rest = node_for(world)
    fork1 = sub(world, blocks, reg[2], 10, 1, parent=2, extra=(rest[0], rest[1]))
    fork2 = sub(world, blocks, reg[2], 10, 2, parent=2, extra=(rest[2], rest[3]))
    undeclared = sub(world, blocks, reg[2], 10, 3, extra=(rest[4], rest[5]))
    lying = sub(world, blocks, reg[3], 10, 4, parent=2, extra=(rest[6],))
    for s in (fork1, fork2, undeclared, lying):
        node.receive(s)
    assert node.sign(fork1, 20).verdict == Verdict.DERIVATIVE
    assert node.sign(fork2, 20).verdict == Verdict.DERIVATIVE                                 # siblings do not conflict
    assert node.sign(undeclared, 20).verdict == Verdict.DUPLICATE
    d = node.sign(lying, 20)
    assert d.verdict == Verdict.DUPLICATE and d.match.project == 3                            # copies another registered work


# ----------------------------------------------------------------------- sketch audit
def test_audit_accepts_honest_and_rejects_false_records(world):
    src, sk, names, *_ = world
    files = {n: src[n] for n in names[:8]}
    s = Sketcher()
    records = s.project(files.items())
    root = MerkleTree.from_digests([(r.path, r.size, r.digest) for r in records]).root
    digest, rng = sketch_tree(records).root, np.random.default_rng(1)
    opened = lambda p: files[p].encode()
    assert check_records(records, root, digest) and audit(records, opened, 6, rng, s)
    false = [s.file(r.path, src[names[20 + i]]) for i, r in enumerate(records)]
    assert not check_records(false, root, digest)                                             # does not match the project root
    forged = [type(r)(r.path, r.size, r.digest, f.canonical, f.n_tokens, f.normalised, f.raw, f.anchors) for r, f in zip(records, false)]
    assert not check_records(forged, root, digest)                                            # does not match the committed sketches
    assert check_records(forged, root, sketch_tree(forged).root)                              # consistent lies pass this step ...
    assert not audit(forged, opened, 6, rng, s)                                               # ... and are caught by opening files


def test_quorum_miss_bound_holds():
    rng = np.random.default_rng(2)
    for phi, q, m, t, f in ((0.2, 5, 7, 5, 2), (0.3, 4, 7, 5, 2), (0.1, 10, 4, 3, 1)):
        missed = ~(rng.random((200_000, m - f, q)) < phi).any(axis=2)
        assert (missed.sum(axis=1) >= t - f).mean() <= quorum_miss_bound(phi, q, m, t, f)


# ---------------------------------------------------------------------------- anchors and lexers
def test_anchors_survive_renaming_and_ignore_tables():
    a = "import json\ndef load(path):\n    data = json.loads(open(path).read())\n    return data.get('user-id', 4711)\n"
    b = "import json\ndef fetch(where):\n    blob = json.loads(open(where).read())\n    answer = blob.get('user-id', 4711)\n    return answer\n"
    assert np.array_equal(code_anchors(a), code_anchors(b))
    table = "T = [" + ", ".join(repr(f"entry{i}") for i in range(60)) + "]\n"
    assert len(code_anchors(table)) == 1


def test_java_fingerprints_ignore_layout_and_names():
    a = "public class A { int total(int[] xs) { int s = 0; for (int x : xs) { s += x * 3; } return s; } }"
    b = "public class Sum\n{\n    int add(int[] values)\n    {\n        int r = 0; // sum\n        for (int v : values)\n        {\n            r += v * 7;\n        }\n        return r;\n    }\n}\n"
    fp = CodeFingerprinter(5, 3, "java")
    assert np.array_equal(fp.fingerprint(a).fingerprints, fp.fingerprint(b).fingerprints)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
