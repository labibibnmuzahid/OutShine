"""Unit, conformance and attack-regression tests for contracts/OutShineRegistry.sol on py-evm.

The tests named test_v1_* run the same attacks against the superseded first
version of the contract, where they succeed; they document why the current
design binds attestations to a single-use commitment and withdraws payments
instead of pushing them.
"""

import hashlib
import secrets
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "contracts"))

from web3.exceptions import ContractCustomError, ContractLogicError  # noqa: E402
from eth_tester.exceptions import TransactionFailed  # noqa: E402

import harness as H  # noqa: E402
from outshine.fingerprint.merkle import MerkleTree, leaf_hash  # noqa: E402
from outshine.oracle import Committee  # noqa: E402

M, T = 5, 4          # smallest quorum allowed for five verifiers (3t > 2m)
ACTIVE, CHALLENGED, REVOKED = 1, 2, 3
REVERTS = (ContractCustomError, ContractLogicError, TransactionFailed)


def _err(reg, name):
    """4-byte selector of a custom error, to match against revert data."""
    for item in reg.abi:
        if item.get("type") == "error" and item["name"] == name:
            sig = name + "(" + ",".join(i["type"] for i in item["inputs"]) + ")"
            return "0x" + reg.w3.keccak(text=sig)[:4].hex().removeprefix("0x")
    raise KeyError(name)


def expect_revert(reg, name, fn, *a, **kw):
    with pytest.raises(REVERTS) as ei:
        fn(*a, **kw)
    data = " ".join(str(x) for x in ei.value.args)
    sel = bytes.fromhex(_err(reg, name)[2:])
    assert sel.hex() in data.lower() or repr(sel)[:-1] in data or name in data, (name, data)


def status(reg, tid):
    return reg.functions.registrations(tid).call()[7]


@pytest.fixture()
def world():
    env = H.new_env()
    gov, alice, bob, mallory = env.accounts[:4]
    probe = Committee.generate(M, env.w3.eth.chain_id, "0x" + "00" * 20, seed=7)
    reg, _ = H.deploy(env, probe.addresses, T, sender=gov)
    return env, reg, Committee(probe.accounts, env.w3.eth.chain_id, reg.address), (gov, alice, bob, mallory)


def _project(n=13, seed=0):
    rng = __import__("random").Random(seed)
    files = {f"src/file_{i:03d}.py": rng.randbytes(200 + i) for i in range(n)}
    return files, MerkleTree.from_files(files.items())


# ------------------------------------------------------------------------------ registration
def test_register_mints_soulbound_token(world):
    env, reg, cm, (gov, alice, bob, _) = world
    _, tree = _project()
    tid, r1, r2 = H.register(env, reg, cm, cm.accounts[:T], alice, tree.root, tree.size)
    assert reg.functions.ownerOf(tid).call() == alice
    assert reg.functions.locked(tid).call() is True
    assert reg.functions.supportsInterface(bytes.fromhex("b45a3c0e")).call()   # IERC5192
    assert reg.functions.supportsInterface(bytes.fromhex("80ac58cd")).call()   # IERC721
    rec = reg.functions.registrations(tid).call()
    root, _, committed, snapshot, registered, size, verdict, st, parent = rec
    assert (root, size, verdict, st, parent) == (tree.root, tree.size, 1, ACTIVE, 0)
    assert committed == r1["blockNumber"] and snapshot >= committed + H.CONTEST_WINDOW and registered > snapshot
    expect_revert(reg, "Soulbound", H.send, env, reg.functions.transferFrom(alice, bob, tid), alice)


def test_duplicate_root_rejected(world):
    env, reg, cm, (_, alice, bob, _) = world
    _, tree = _project()
    H.register(env, reg, cm, cm.accounts[:T], alice, tree.root, tree.size)
    expect_revert(reg, "DuplicateRoot", H.register, env, reg, cm, cm.accounts[:T], bob, tree.root, tree.size)


def test_quorum_rules(world):
    env, reg, cm, (_, alice, _, _) = world
    _, tree = _project(seed=1)
    outsiders = Committee.generate(T, cm.chain_id, reg.address, seed=99)
    for committee, signers in ((cm, cm.accounts[:T - 1]),            # t - 1 signatures
                               (outsiders, outsiders.accounts),       # signatures of non-members
                               (cm, [cm.accounts[0]] * T)):           # one member signing t times
        expect_revert(reg, "InsufficientSignatures", H.register, env, reg, committee, signers, alice,
                      tree.root, tree.size)
    tid, _, _ = H.register(env, reg, cm, cm.accounts[1:1 + T], alice, tree.root, tree.size)
    assert tid == 1


def test_front_running_is_prevented(world):
    """Mallory copies Alice's reveal from the mempool: the commitment is recomputed from her own address,
    and the committee signed Alice's commitment."""
    env, reg, cm, (_, alice, _, mallory) = world
    _, tree = _project(seed=2)
    p = H.prepare(env, reg, cm, cm.accounts[:T], alice, tree.root, tree.size)
    expect_revert(reg, "UnknownCommitment", H.send, env, reg.functions.reveal(p.args, p.sigs), mallory)
    root, sketch, meta, salt = p.args[:4]
    H.send(env, reg.functions.commit(H.commitment(root, sketch, meta, mallory, salt)), mallory)
    env.mine(H.CONTEST_WINDOW + 2)
    late = p.args[:7] + (env.block() - 1,) + p.args[8:]
    expect_revert(reg, "InsufficientSignatures", H.send, env, reg.functions.reveal(late, p.sigs), mallory)
    rc = H.send(env, reg.functions.reveal(p.args, p.sigs), alice)
    assert reg.events.Registered().process_receipt(rc)[0]["args"]["creator"] == alice


def test_contest_window_is_enforced_on_chain(world):
    env, reg, cm, (_, alice, _, _) = world
    _, tree = _project(seed=3)
    # attested by a full quorum, but one block before the window closes
    early = H.prepare(env, reg, cm, cm.accounts, alice, tree.root, tree.size, wait=H.CONTEST_WINDOW - 1)
    env.mine(3)
    expect_revert(reg, "ContestWindowOpen", H.send, env, reg.functions.reveal(early.args, early.sigs), alice)
    # commit and reveal in one transaction
    helper, _ = H.deploy_plain(env, "SameBlockReveal", "test/SameBlockReveal.sol")
    salt, meta, sketch = (secrets.token_bytes(32) for _ in range(3))
    c = H.commitment(tree.root, sketch, meta, helper.address, salt)
    snap = env.block() + 1
    sigs = cm.attest(cm.accounts, commitment=c, verdict=1, parent=0, tree_size=tree.size, snapshot=snap, oracle_config=H.CONFIG)
    args = H.reveal_args(tree.root, sketch, meta, salt, tree.size, 1, 0, snap, "ipfs://x")
    expect_revert(reg, "ContestWindowOpen", helper.functions.run(reg.address, c, args, sigs).call, {"from": alice})


def test_snapshot_must_be_past_and_fresh(world):
    env, reg, cm, (_, alice, _, _) = world
    _, tree = _project(seed=4)
    p = H.prepare(env, reg, cm, cm.accounts[:T], alice, tree.root, tree.size)
    future = env.block() + 50
    sigs = cm.attest(cm.accounts[:T], commitment=p.commitment, verdict=1, parent=0, tree_size=tree.size,
                     snapshot=future, oracle_config=H.CONFIG)
    expect_revert(reg, "SnapshotNotPast", H.send, env,
                  reg.functions.reveal(p.args[:7] + (future,) + p.args[8:], sigs), alice)
    env.mine(H.VALIDITY + 1)
    expect_revert(reg, "AttestationExpired", H.send, env, reg.functions.reveal(p.args, p.sigs), alice)


def test_oracle_configuration_is_pinned(world):
    env, reg, cm, (gov, alice, _, _) = world
    _, tree = _project(seed=5)
    p = H.prepare(env, reg, cm, cm.accounts[:T], alice, tree.root, tree.size)
    H.send(env, reg.functions.setOracleConfig(hashlib.sha256(b"recalibrated").digest()), gov)
    expect_revert(reg, "InsufficientSignatures", H.send, env, reg.functions.reveal(p.args, p.sigs), alice)


def test_derivative_requires_active_parent(world):
    env, reg, cm, (_, alice, bob, _) = world
    (_, t1), (_, t2), (_, t3) = (_project(seed=s) for s in (6, 7, 8))
    expect_revert(reg, "BadParent", H.register, env, reg, cm, cm.accounts[:T], bob, t2.root, t2.size, 2, 42)
    expect_revert(reg, "BadParent", H.register, env, reg, cm, cm.accounts[:T], bob, t2.root, t2.size, 1, 1)
    expect_revert(reg, "BadVerdict", H.register, env, reg, cm, cm.accounts[:T], bob, t2.root, t2.size, 0, 0)
    p, _, _ = H.register(env, reg, cm, cm.accounts[:T], alice, t1.root, t1.size)
    d, _, _ = H.register(env, reg, cm, cm.accounts[:T], bob, t2.root, t2.size, 2, p)
    assert reg.functions.registrations(d).call()[8] == p
    expect_revert(reg, "EmptyProject", H.register, env, reg, cm, cm.accounts[:T], bob, t3.root, 0)


# ------------------------------------------------------------------------- file verification
def test_file_inclusion_on_chain_matches_python(world):
    env, reg, cm, (_, alice, _, _) = world
    files, tree = _project(n=13, seed=9)
    tid, _, _ = H.register(env, reg, cm, cm.accounts[:T], alice, tree.root, tree.size)
    paths = sorted(files)
    for i, p in enumerate(paths):
        dig, size = hashlib.sha256(files[p]).digest(), len(files[p])
        assert reg.functions.fileLeaf(p, size, dig).call() == tree.leaves[i]
        assert reg.functions.verifyFile(tid, p, size, dig, i, tree.proof(i)).call()
        assert not reg.functions.verifyFile(tid, p, size - 1, dig, i, tree.proof(i)).call()   # false size
    p0 = paths[0]
    good, bad = hashlib.sha256(files[p0]).digest(), hashlib.sha256(files[p0] + b"x").digest()
    assert not reg.functions.verifyFile(tid, p0, len(files[p0]), bad, 0, tree.proof(0)).call()
    assert not reg.functions.verifyFile(tid, p0, len(files[p0]), good, 1, tree.proof(0)).call()


@pytest.mark.parametrize("n", list(range(1, 34)) + [64, 100, 257])
def test_rfc9162_verifier_conformance(world, n):
    """Python Merkle proofs verify under the Solidity RFC 9162 verifier for every index."""
    _, reg, _, _ = world
    tree = MerkleTree([leaf_hash(hashlib.sha256(i.to_bytes(4, "big")).digest()) for i in range(n)])
    for i in range(n):
        assert reg.functions.verifyInclusion(tree.leaves[i], i, n, tree.proof(i), tree.root).call()
        if n > 1:
            assert not reg.functions.verifyInclusion(tree.leaves[i], (i + 1) % n, n, tree.proof(i), tree.root).call()


# -------------------------------------------------------------------------------- disputes
def _resolve(env, reg, cm, tid, upheld, ev, round_, sender):
    dl = env.now() + 10 ** 6
    sigs = cm.resolution(cm.accounts[:T], token_id=tid, upheld=upheld, evidence=ev, round_=round_, deadline=dl)
    return dl, sigs, (lambda: H.send(env, reg.functions.resolve(tid, upheld, dl, sigs), sender))


def test_challenge_and_resolution(world):
    env, reg, cm, (gov, alice, bob, _) = world
    files, t1 = _project(seed=10)
    tid, _, _ = H.register(env, reg, cm, cm.accounts[:T], alice, t1.root, t1.size)
    p0 = sorted(files)[0]
    genuine = lambda: reg.functions.verifyFile(tid, p0, len(files[p0]), hashlib.sha256(files[p0]).digest(), 0, t1.proof(0)).call()
    assert genuine()
    ev = secrets.token_bytes(32)
    expect_revert(reg, "WrongStake", H.send, env, reg.functions.challenge(tid, ev), bob, value=H.STAKE - 1)
    H.send(env, reg.functions.challenge(tid, ev), bob, value=H.STAKE)
    assert status(reg, tid) == CHALLENGED and not genuine()        # suspended while the dispute is open
    dl, sigs, go = _resolve(env, reg, cm, tid, False, ev, 0, alice)
    go()
    assert status(reg, tid) == ACTIVE and genuine()
    assert reg.functions.credits(gov).call() == H.STAKE            # frivolous stake forfeited
    # the same evidence is re-submitted: the old dismissal cannot be replayed
    H.send(env, reg.functions.challenge(tid, ev), bob, value=H.STAKE)
    expect_revert(reg, "InsufficientSignatures", H.send, env, reg.functions.resolve(tid, False, dl, sigs), alice)
    _resolve(env, reg, cm, tid, True, ev, 1, alice)[2]()
    assert status(reg, tid) == REVOKED and not genuine()
    expect_revert(reg, "NotActive", H.send, env, reg.functions.challenge(tid, ev), bob, value=H.STAKE)


def test_resolution_needs_an_open_dispute_and_fresh_signatures(world):
    env, reg, cm, (_, alice, bob, _) = world
    _, t1 = _project(seed=17)
    tid, _, _ = H.register(env, reg, cm, cm.accounts[:T], alice, t1.root, t1.size)
    # even a quorum cannot decide a dispute that does not exist (its evidence would read as zero)
    expect_revert(reg, "NotChallenged", _resolve(env, reg, cm, tid, True, b"\x00" * 32, 0, alice)[2])
    ev = secrets.token_bytes(32)
    H.send(env, reg.functions.challenge(tid, ev), bob, value=H.STAKE)
    old = env.now() - 1
    sigs = cm.resolution(cm.accounts[:T], token_id=tid, upheld=True, evidence=ev, round_=0, deadline=old)
    expect_revert(reg, "AttestationExpired", H.send, env, reg.functions.resolve(tid, True, old, sigs), alice)
    assert status(reg, tid) == CHALLENGED


def test_payments_are_withdrawn_not_pushed(world):
    env, reg, cm, (gov, alice, bob, _) = world
    _, t1 = _project(seed=11)
    tid, _, _ = H.register(env, reg, cm, cm.accounts[:T], alice, t1.root, t1.size)
    ev = secrets.token_bytes(32)
    H.send(env, reg.functions.challenge(tid, ev), bob, value=H.STAKE)
    _resolve(env, reg, cm, tid, True, ev, 0, alice)[2]()
    assert env.w3.eth.get_balance(reg.address) == H.STAKE == reg.functions.credits(bob).call()
    H.send(env, reg.functions.withdraw(), bob)
    assert env.w3.eth.get_balance(reg.address) == 0
    expect_revert(reg, "NothingToWithdraw", H.send, env, reg.functions.withdraw(), bob)


def test_upheld_dispute_burns_token_and_frees_root(world):
    """Prior theft: Mallory registers Bob's project first; Bob wins the dispute with external evidence.
    Her credential disappears from her wallet and Bob can register the very same Merkle root."""
    env, reg, cm, (gov, alice, bob, mallory) = world
    _, t1 = _project(seed=12)
    stolen, _, _ = H.register(env, reg, cm, cm.accounts[:T], mallory, t1.root, t1.size)
    expect_revert(reg, "DuplicateRoot", H.register, env, reg, cm, cm.accounts[:T], bob, t1.root, t1.size)
    ev = secrets.token_bytes(32)                                  # e.g. digest of Bob's git history
    H.send(env, reg.functions.challenge(stolen, ev), bob, value=H.STAKE)
    _resolve(env, reg, cm, stolen, True, ev, 0, bob)[2]()
    assert status(reg, stolen) == REVOKED and reg.functions.balanceOf(mallory).call() == 0
    with pytest.raises(REVERTS):
        reg.functions.ownerOf(stolen).call()
    mine, _, _ = H.register(env, reg, cm, cm.accounts[:T], bob, t1.root, t1.size)
    assert reg.functions.ownerOf(mine).call() == bob and reg.functions.tokenOfRoot(t1.root).call() == mine
    assert reg.functions.registrations(stolen).call()[0] == t1.root   # the audit trail survives
    assert reg.functions.metadataOf(stolen).call().startswith("ipfs://")


def test_unresolved_dispute_expires(world):
    env, reg, cm, (gov, alice, bob, mallory) = world
    _, t1 = _project(seed=13)
    tid, _, _ = H.register(env, reg, cm, cm.accounts[:T], alice, t1.root, t1.size)
    ev = secrets.token_bytes(32)
    H.send(env, reg.functions.challenge(tid, ev), bob, value=H.STAKE)
    dl, sigs, _ = _resolve(env, reg, cm, tid, True, ev, 0, bob)       # signed, but not submitted in time
    expect_revert(reg, "ChallengeStillOpen", H.send, env, reg.functions.expireChallenge(tid), mallory)
    env.mine(H.RESOLUTION + 1)
    H.send(env, reg.functions.expireChallenge(tid), mallory)          # anyone may close it
    assert status(reg, tid) == ACTIVE and reg.functions.credits(bob).call() == H.STAKE
    expect_revert(reg, "NotChallenged", H.send, env, reg.functions.expireChallenge(tid), mallory)
    # signatures of the expired round cannot settle a later dispute
    H.send(env, reg.functions.challenge(tid, ev), bob, value=H.STAKE)
    expect_revert(reg, "InsufficientSignatures", H.send, env, reg.functions.resolve(tid, True, dl, sigs), bob)


# ------------------------------------------------------------------- attacks on version 1 and 2
def test_attestation_cannot_be_replayed_after_revocation(world):
    env, reg, cm, (gov, alice, bob, mallory) = world
    _, t1 = _project(seed=14)
    p = H.prepare(env, reg, cm, cm.accounts[:T], mallory, t1.root, t1.size)
    H.send(env, reg.functions.reveal(p.args, p.sigs), mallory)
    ev = secrets.token_bytes(32)
    H.send(env, reg.functions.challenge(1, ev), bob, value=H.STAKE)
    _resolve(env, reg, cm, 1, True, ev, 0, bob)[2]()
    # the commitment is spent ...
    expect_revert(reg, "AlreadyCommitted", H.send, env, reg.functions.commit(p.commitment), mallory)
    expect_revert(reg, "CommitmentUsed", H.send, env, reg.functions.reveal(p.args, p.sigs), mallory)
    # ... and a new commitment is not covered by the old signatures
    salt = secrets.token_bytes(32)
    root, sketch, meta = p.args[:3]
    H.send(env, reg.functions.commit(H.commitment(root, sketch, meta, mallory, salt)), mallory)
    env.mine(H.CONTEST_WINDOW + 2)
    args = (root, sketch, meta, salt) + p.args[4:7] + (env.block() - 1,) + p.args[8:]
    expect_revert(reg, "InsufficientSignatures", H.send, env, reg.functions.reveal(args, p.sigs), mallory)


def _v1_registration(env, seed):
    gov, bob, mallory = env.accounts[0], env.accounts[2], env.accounts[3]
    cm = Committee.generate(M, env.w3.eth.chain_id, "0x" + "00" * 20, seed=7)
    reg, _ = H.deploy_v1(env, cm.addresses, 3, sender=gov)
    _, tree = _project(seed=seed)
    salt, meta, sketch = (secrets.token_bytes(32) for _ in range(3))
    c = H.commitment_v1(tree.root, meta, mallory, salt)
    H.send(env, reg.functions.commit(c), mallory)
    dl = env.now() + 3600
    sigs = H.attest_v1(cm.accounts[:3], env.w3.eth.chain_id, reg.address, {
        "root": tree.root, "sketchDigest": sketch, "metaHash": meta, "creator": mallory, "verdict": 1, "parent": 0,
        "treeSize": tree.size, "deadline": dl})
    args = (tree.root, sketch, meta, salt, tree.size, 1, 0, dl, "ipfs://x")
    H.send(env, reg.functions.reveal(args, sigs), mallory)
    return cm, reg, c, args, sigs, bob, mallory


def test_v1_attestation_replay_after_revocation_succeeds():
    """Version 1 released both the root and the commitment, so revoked signatures worked again."""
    env = H.new_env()
    cm, reg, c, args, sigs, bob, mallory = _v1_registration(env, 15)
    ev, dl = secrets.token_bytes(32), env.now() + 3600
    H.send(env, reg.functions.challenge(1, ev), bob, value=H.STAKE)
    rs = H.resolution_v1(cm.accounts[:3], env.w3.eth.chain_id, reg.address, tokenId=1, upheld=True, evidence=ev,
                         round=0, deadline=dl)
    H.send(env, reg.functions.resolve(1, True, dl, rs), bob)
    H.send(env, reg.functions.commit(c), mallory)
    H.send(env, reg.functions.reveal(args, sigs), mallory)           # revoked work registered again
    assert reg.functions.ownerOf(2).call() == mallory and reg.functions.registrations(2).call()[6] == ACTIVE


def test_v1_self_challenge_shield_blocks_revocation():
    """Version 1 pushed the refund to the challenger, who could refuse it and block an upheld verdict forever."""
    env = H.new_env()
    cm, reg, c, args, sigs, bob, mallory = _v1_registration(env, 16)
    shield, _ = H.deploy_plain(env, "RejectingChallenger", "test/RejectingChallenger.sol")
    ev, dl = secrets.token_bytes(32), env.now() + 3600
    H.send(env, shield.functions.attack(reg.address, 1, ev), mallory, value=H.STAKE)
    rs = H.resolution_v1(cm.accounts[:3], env.w3.eth.chain_id, reg.address, tokenId=1, upheld=True, evidence=ev,
                         round=0, deadline=dl)
    with pytest.raises(REVERTS):
        H.send(env, reg.functions.resolve(1, True, dl, rs), bob)
    assert reg.functions.registrations(1).call()[6] == CHALLENGED    # and nobody else can open a dispute


def test_self_challenge_shield_does_not_block_revocation(world):
    env, reg, cm, (gov, alice, bob, mallory) = world
    _, t1 = _project(seed=17)
    tid, _, _ = H.register(env, reg, cm, cm.accounts[:T], mallory, t1.root, t1.size)
    shield, _ = H.deploy_plain(env, "RejectingChallenger", "test/RejectingChallenger.sol")
    ev = secrets.token_bytes(32)
    H.send(env, shield.functions.attack(reg.address, tid, ev), mallory, value=H.STAKE)
    _resolve(env, reg, cm, tid, True, ev, 0, bob)[2]()
    assert status(reg, tid) == REVOKED


# ---------------------------------------------------------------------- recovery and governance
def test_rebind_after_key_loss(world):
    env, reg, cm, (_, alice, bob, mallory) = world
    _, t1 = _project(seed=18)
    tid, _, _ = H.register(env, reg, cm, cm.accounts[:T], alice, t1.root, t1.size)
    dl = env.now() + 10 ** 6
    sigs = cm.rebind(cm.accounts[:T], token_id=tid, new_owner=bob, nonce=0, deadline=dl)
    expect_revert(reg, "InsufficientSignatures", H.send, env,
                  reg.functions.rebind(tid, bob, dl, sigs[:T - 1]), mallory)
    old = env.now() - 1
    late = cm.rebind(cm.accounts[:T], token_id=tid, new_owner=bob, nonce=0, deadline=old)
    expect_revert(reg, "AttestationExpired", H.send, env, reg.functions.rebind(tid, bob, old, late), mallory)
    H.send(env, reg.functions.rebind(tid, bob, dl, sigs), mallory)   # anyone may relay
    assert reg.functions.ownerOf(tid).call() == bob
    expect_revert(reg, "InsufficientSignatures", H.send, env, reg.functions.rebind(tid, bob, dl, sigs), mallory)
    expect_revert(reg, "Soulbound", H.send, env, reg.functions.transferFrom(bob, alice, tid), bob)


def test_quorum_rule_is_enforced(world):
    env, reg, cm, (gov, alice, _, _) = world
    probe = Committee.generate(M, env.w3.eth.chain_id, "0x" + "00" * 20, seed=8)
    for t in (0, 3, 6):                                              # 3-of-5 lets two quorums share no honest member
        with pytest.raises(REVERTS):
            H.deploy(env, probe.addresses, t, sender=gov)
    expect_revert(reg, "QuorumRule", H.send, env, reg.functions.setThreshold(3), gov)
    new = Committee.generate(1, env.w3.eth.chain_id, reg.address, seed=5).addresses[0]
    expect_revert(reg, "QuorumRule", H.send, env, reg.functions.setVerifier(new, True), gov)   # 4 of 6
    H.send(env, reg.functions.setThreshold(5), gov)
    H.send(env, reg.functions.setVerifier(new, True), gov)                                      # 5 of 6
    assert reg.functions.verifierCount().call() == 6
    expect_revert(reg, "NoChange", H.send, env, reg.functions.setVerifier(new, True), gov)
    expect_revert(reg, "ZeroAddress", H.send, env, reg.functions.setVerifier("0x" + "00" * 20, True), gov)


def test_governance_only(world):
    env, reg, cm, (gov, alice, _, _) = world
    for fn in (reg.functions.setThreshold(5), reg.functions.setVerifier(alice, True), reg.functions.setGovernance(alice),
               reg.functions.setOracleConfig(b"\x01" * 32)):
        expect_revert(reg, "NotGovernance", H.send, env, fn, alice)
    expect_revert(reg, "ZeroAddress", H.send, env, reg.functions.setGovernance("0x" + "00" * 20), gov)
    H.send(env, reg.functions.setGovernance(alice), gov)
    H.send(env, reg.functions.setThreshold(5), alice)
    assert reg.functions.threshold().call() == 5
