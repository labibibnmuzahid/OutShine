"""Unit and conformance tests for contracts/OutShineRegistry.sol on py-evm."""

import hashlib
import os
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

M, T = 5, 3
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


@pytest.fixture()
def world():
    env = H.new_env()
    gov, alice, bob, mallory = env.accounts[:4]
    chain_id = env.w3.eth.chain_id
    # deploy with a placeholder committee first to learn the address, then build the committee
    probe = Committee.generate(M, chain_id, "0x" + "00" * 20, seed=7)
    reg, _ = H.deploy(env, probe.addresses, T, sender=gov)
    committee = Committee(probe.accounts, chain_id, reg.address)
    return env, reg, committee, (gov, alice, bob, mallory)


def _project(n=13, seed=0):
    rng = __import__("random").Random(seed)
    files = {f"src/file_{i:03d}.py": rng.randbytes(200 + i) for i in range(n)}
    return files, MerkleTree.from_files(files.items())


def test_register_mints_soulbound_token(world):
    env, reg, cm, (gov, alice, bob, _) = world
    files, tree = _project()
    tid, _, _ = H.register(env, reg, cm, cm.accounts[:T], alice, tree.root, tree.size)
    assert reg.functions.ownerOf(tid).call() == alice
    assert reg.functions.locked(tid).call() is True
    assert reg.functions.supportsInterface(bytes.fromhex("b45a3c0e")).call()   # IERC5192
    assert reg.functions.supportsInterface(bytes.fromhex("80ac58cd")).call()   # IERC721
    rec = reg.functions.registrations(tid).call()
    assert rec[0] == tree.root and rec[4] == tree.size and rec[6] == 1          # ACTIVE
    expect_revert(reg, "Soulbound", H.send, env, reg.functions.transferFrom(alice, bob, tid), alice)


def test_duplicate_root_rejected(world):
    env, reg, cm, (_, alice, bob, _) = world
    _, tree = _project()
    tid, _, _ = H.register(env, reg, cm, cm.accounts[:T], alice, tree.root, tree.size)
    expect_revert(reg, "DuplicateRoot", H.register, env, reg, cm, cm.accounts[:T], bob, tree.root, tree.size)


def test_quorum_rules(world):
    env, reg, cm, (_, alice, _, _) = world
    _, tree = _project(seed=1)
    # t-1 signatures
    expect_revert(reg, "InsufficientSignatures", H.register, env, reg, cm, cm.accounts[:T - 1], alice,
                  tree.root, tree.size)
    # signatures from non-members do not count
    outsiders = Committee.generate(T, cm.chain_id, reg.address, seed=99)
    expect_revert(reg, "InsufficientSignatures", H.register, env, reg, outsiders, outsiders.accounts, alice,
                  tree.root, tree.size)
    # the same member signing three times counts once
    expect_revert(reg, "InsufficientSignatures", H.register, env, reg, cm, [cm.accounts[0]] * T, alice,
                  tree.root, tree.size)
    tid, _, _ = H.register(env, reg, cm, cm.accounts[1:1 + T], alice, tree.root, tree.size)
    assert tid == 1


def test_front_running_is_prevented(world):
    """Mallory copies Alice's reveal from the mempool: her commitment does not exist and the
    committee attestation is bound to Alice's address."""
    env, reg, cm, (_, alice, _, mallory) = world
    _, tree = _project(seed=2)
    salt, meta, sketch = (secrets.token_bytes(32) for _ in range(3))
    H.send(env, reg.functions.commit(H.commitment(tree.root, meta, alice, salt)), alice)
    deadline = env.now() + 3600
    sigs = cm.attest(cm.accounts[:T], root=tree.root, sketch_digest=sketch, meta_hash=meta, creator=alice,
                     verdict=1, parent=0, tree_size=tree.size, deadline=deadline)
    args = H.reveal_args(tree.root, sketch, meta, salt, tree.size, 1, 0, deadline, "ipfs://x")
    # 1) verbatim replay of the pending transaction
    expect_revert(reg, "UnknownCommitment", H.send, env, reg.functions.reveal(args, sigs), mallory)
    # 2) Mallory also commits to the same root with her own address
    H.send(env, reg.functions.commit(H.commitment(tree.root, meta, mallory, salt)), mallory)
    env.mine(1)
    expect_revert(reg, "InsufficientSignatures", H.send, env, reg.functions.reveal(args, sigs), mallory)
    # Alice's reveal still succeeds
    rc = H.send(env, reg.functions.reveal(args, sigs), alice)
    assert reg.events.Registered().process_receipt(rc)[0]["args"]["creator"] == alice


def test_reveal_window(world):
    env, reg, cm, (_, alice, _, _) = world
    _, tree = _project(seed=3)
    salt, meta, sketch = (secrets.token_bytes(32) for _ in range(3))
    deadline = env.now() + 10 ** 6
    # (a) commit and reveal in the same block (atomic bundle through a helper contract)
    helper, _ = H.deploy_plain(env, "SameBlockReveal", "test/SameBlockReveal.sol")
    sigs_h = cm.attest(cm.accounts[:T], root=tree.root, sketch_digest=sketch, meta_hash=meta,
                       creator=helper.address, verdict=1, parent=0, tree_size=tree.size, deadline=deadline)
    args = H.reveal_args(tree.root, sketch, meta, salt, tree.size, 1, 0, deadline, "ipfs://x")
    c_h = H.commitment(tree.root, meta, helper.address, salt)
    expect_revert(reg, "RevealTooEarly", helper.functions.run(reg.address, c_h, args, sigs_h).call, {"from": alice})
    # (b) expiry after MAX_REVEAL_DELAY blocks
    H.send(env, reg.functions.commit(H.commitment(tree.root, meta, alice, salt)), alice)
    sigs = cm.attest(cm.accounts[:T], root=tree.root, sketch_digest=sketch, meta_hash=meta, creator=alice,
                     verdict=1, parent=0, tree_size=tree.size, deadline=deadline)
    env.mine(7201)
    expect_revert(reg, "CommitmentExpired", H.send, env, reg.functions.reveal(args, sigs), alice)


def test_attestation_deadline(world):
    env, reg, cm, (_, alice, _, _) = world
    _, tree = _project(seed=4)
    salt, meta, sketch = (secrets.token_bytes(32) for _ in range(3))
    H.send(env, reg.functions.commit(H.commitment(tree.root, meta, alice, salt)), alice)
    deadline = env.now() + 60
    sigs = cm.attest(cm.accounts[:T], root=tree.root, sketch_digest=sketch, meta_hash=meta, creator=alice,
                     verdict=1, parent=0, tree_size=tree.size, deadline=deadline)
    env.tester.time_travel(deadline + 120)
    args = H.reveal_args(tree.root, sketch, meta, salt, tree.size, 1, 0, deadline, "ipfs://x")
    expect_revert(reg, "AttestationExpired", H.send, env, reg.functions.reveal(args, sigs), alice)


def test_derivative_requires_active_parent(world):
    env, reg, cm, (_, alice, bob, _) = world
    _, t1 = _project(seed=5)
    _, t2 = _project(seed=6)
    _, t3 = _project(seed=7)
    expect_revert(reg, "BadParent", H.register, env, reg, cm, cm.accounts[:T], bob, t2.root, t2.size, 2, 42)
    expect_revert(reg, "BadParent", H.register, env, reg, cm, cm.accounts[:T], bob, t2.root, t2.size, 1, 1)
    p, _, _ = H.register(env, reg, cm, cm.accounts[:T], alice, t1.root, t1.size)
    d, _, _ = H.register(env, reg, cm, cm.accounts[:T], bob, t2.root, t2.size, 2, p)
    assert reg.functions.registrations(d).call()[7] == p
    expect_revert(reg, "EmptyProject", H.register, env, reg, cm, cm.accounts[:T], bob, t3.root, 0)


def test_file_inclusion_on_chain_matches_python(world):
    env, reg, cm, (_, alice, _, _) = world
    files, tree = _project(n=13, seed=8)
    tid, _, _ = H.register(env, reg, cm, cm.accounts[:T], alice, tree.root, tree.size)
    paths = sorted(files)
    for i, p in enumerate(paths):
        dig = hashlib.sha256(files[p]).digest()
        assert reg.functions.fileLeaf(p, dig).call() == tree.leaves[i]
        assert reg.functions.verifyFile(tid, p, dig, i, tree.proof(i)).call()
    p0 = paths[0]
    bad = hashlib.sha256(files[p0] + b"x").digest()
    assert not reg.functions.verifyFile(tid, p0, bad, 0, tree.proof(0)).call()
    assert not reg.functions.verifyFile(tid, p0, hashlib.sha256(files[p0]).digest(), 1, tree.proof(0)).call()


@pytest.mark.parametrize("n", list(range(1, 34)) + [64, 100, 257])
def test_rfc9162_verifier_conformance(world, n):
    """Python Merkle proofs verify under the Solidity RFC 9162 verifier for every index."""
    env, reg, _, _ = world
    digests = [hashlib.sha256(i.to_bytes(4, "big")).digest() for i in range(n)]
    tree = MerkleTree([leaf_hash(d) for d in digests])
    leaves = tree.leaves
    for i in range(n):
        assert reg.functions.verifyInclusion(leaves[i], i, n, tree.proof(i), tree.root).call()
        if n > 1:
            assert not reg.functions.verifyInclusion(leaves[i], (i + 1) % n, n, tree.proof(i), tree.root).call()


def test_challenge_and_resolution(world):
    env, reg, cm, (gov, alice, bob, _) = world
    stake = reg.functions.challengeStake().call()
    _, t1 = _project(seed=9)
    tid, _, _ = H.register(env, reg, cm, cm.accounts[:T], alice, t1.root, t1.size)
    ev = secrets.token_bytes(32)
    expect_revert(reg, "WrongStake", H.send, env, reg.functions.challenge(tid, ev), bob, value=stake - 1)
    H.send(env, reg.functions.challenge(tid, ev), bob, value=stake)
    assert reg.functions.registrations(tid).call()[6] == 2       # CHALLENGED
    dl = env.now() + 3600
    sigs = cm.resolution(cm.accounts[:T], token_id=tid, upheld=False, evidence=ev, round_=0, deadline=dl)
    g0 = env.w3.eth.get_balance(gov)
    H.send(env, reg.functions.resolve(tid, False, dl, sigs), alice)
    assert reg.functions.registrations(tid).call()[6] == 1       # ACTIVE again
    assert env.w3.eth.get_balance(gov) == g0 + stake            # frivolous stake forfeited
    # the same evidence is re-submitted: the old dismissal cannot be replayed
    H.send(env, reg.functions.challenge(tid, ev), bob, value=stake)
    expect_revert(reg, "InsufficientSignatures", H.send, env, reg.functions.resolve(tid, False, dl, sigs), alice)
    sigs2 = cm.resolution(cm.accounts[:T], token_id=tid, upheld=True, evidence=ev, round_=1, deadline=dl)
    H.send(env, reg.functions.resolve(tid, True, dl, sigs2), alice)
    assert reg.functions.registrations(tid).call()[6] == 3       # REVOKED
    assert not reg.functions.verifyFile(tid, "x", b"\x00" * 32, 0, []).call()


def test_upheld_dispute_frees_root_for_rightful_author(world):
    """Prior theft: Mallory registers Bob's project first; Bob wins the dispute
    with external evidence and can then register the very same Merkle root."""
    env, reg, cm, (gov, alice, bob, mallory) = world
    stake = reg.functions.challengeStake().call()
    _, t1 = _project(seed=11)
    stolen, _, _ = H.register(env, reg, cm, cm.accounts[:T], mallory, t1.root, t1.size)
    expect_revert(reg, "DuplicateRoot", H.register, env, reg, cm, cm.accounts[:T], bob, t1.root, t1.size)
    ev = secrets.token_bytes(32)                                  # e.g. digest of Bob's git history
    H.send(env, reg.functions.challenge(stolen, ev), bob, value=stake)
    dl = env.now() + 3600
    sigs = cm.resolution(cm.accounts[:T], token_id=stolen, upheld=True, evidence=ev, round_=0, deadline=dl)
    H.send(env, reg.functions.resolve(stolen, True, dl, sigs), bob)
    assert reg.functions.registrations(stolen).call()[6] == 3    # REVOKED, record kept
    assert reg.functions.tokenOfRoot(t1.root).call() == 0
    mine, _, _ = H.register(env, reg, cm, cm.accounts[:T], bob, t1.root, t1.size)
    assert reg.functions.ownerOf(mine).call() == bob
    assert reg.functions.tokenOfRoot(t1.root).call() == mine
    assert reg.functions.registrations(stolen).call()[0] == t1.root   # audit trail survives


def test_rebind_after_key_loss(world):
    env, reg, cm, (_, alice, bob, mallory) = world
    _, t1 = _project(seed=10)
    tid, _, _ = H.register(env, reg, cm, cm.accounts[:T], alice, t1.root, t1.size)
    dl = env.now() + 3600
    sigs = cm.rebind(cm.accounts[:T], token_id=tid, new_owner=bob, nonce=0, deadline=dl)
    expect_revert(reg, "InsufficientSignatures", H.send, env,
                  reg.functions.rebind(tid, bob, dl, sigs[:T - 1]), mallory)
    H.send(env, reg.functions.rebind(tid, bob, dl, sigs), mallory)   # anyone may relay
    assert reg.functions.ownerOf(tid).call() == bob
    expect_revert(reg, "InsufficientSignatures", H.send, env, reg.functions.rebind(tid, bob, dl, sigs), mallory)
    expect_revert(reg, "Soulbound", H.send, env, reg.functions.transferFrom(bob, alice, tid), bob)


def test_governance_only(world):
    env, reg, cm, (gov, alice, _, _) = world
    expect_revert(reg, "NotGovernance", H.send, env, reg.functions.setThreshold(1), alice)
    H.send(env, reg.functions.setThreshold(4), gov)
    assert reg.functions.threshold().call() == 4
