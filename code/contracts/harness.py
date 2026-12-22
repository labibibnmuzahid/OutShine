"""Deploy and drive OutShineRegistry on an in-process EVM (py-evm via eth-tester).

The harness is shared by the unit tests (tests/test_contract.py), the gas
experiment (experiments/exp4_contract.py), the attack simulations and the
end-to-end pipeline.  Contracts are compiled with solc 0.8.30 (standard JSON in
build.json, optimizer 200 runs, EVM cancun); the bytecode is read from
build_out.json.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence

from web3 import Web3, EthereumTesterProvider
from eth_tester import EthereumTester, PyEVMBackend

HERE = Path(__file__).resolve().parent
BUILD = Path(os.environ.get("OUTSHINE_BUILD", HERE / "build_out.json"))
CONTEST_WINDOW = 5          # blocks; short in the tests, gas costs do not depend on it
VALIDITY, RESOLUTION = 200, 300
STAKE = 10 ** 16
CONFIG = hashlib.sha256(b"outshine-oracle-test-config").digest()


def load_artifact(name: str = "OutShineRegistry", source: Optional[str] = None):
    out = json.loads(BUILD.read_text())
    c = out["contracts"][source or f"{name}.sol"][name]
    return c["abi"], "0x" + c["evm"]["bytecode"]["object"]


@dataclass
class Env:
    w3: Web3
    tester: EthereumTester
    accounts: List[str]

    def mine(self, n: int = 1):
        self.tester.mine_blocks(n)

    def now(self) -> int:
        return self.w3.eth.get_block("latest")["timestamp"]

    def block(self) -> int:
        return self.w3.eth.block_number


def new_env() -> Env:
    tester = EthereumTester(PyEVMBackend())
    w3 = Web3(EthereumTesterProvider(tester))
    return Env(w3, tester, list(w3.eth.accounts))


def deploy_plain(env: Env, name: str, source: str, *args, sender=None):
    abi, bytecode = load_artifact(name, source)
    C = env.w3.eth.contract(abi=abi, bytecode=bytecode)
    rcpt = env.w3.eth.wait_for_transaction_receipt(C.constructor(*args).transact({"from": sender or env.accounts[0]}))
    return env.w3.eth.contract(address=rcpt.contractAddress, abi=abi), rcpt


def deploy(env: Env, verifiers: Sequence[str], threshold: int, sender=None, contest_window: int = CONTEST_WINDOW,
           validity: int = VALIDITY, resolution: int = RESOLUTION, stake_wei: int = STAKE, config: bytes = CONFIG):
    cfg = (threshold, contest_window, validity, resolution, stake_wei, config)
    return deploy_plain(env, "OutShineRegistry", "OutShineRegistry.sol", list(verifiers), cfg, sender=sender)


def commitment(root: bytes, sketch: bytes, meta_hash: bytes, creator: str, salt: bytes) -> bytes:
    return hashlib.sha256(root + sketch + meta_hash + bytes.fromhex(creator[2:]) + salt).digest()


def send(env: Env, fn, sender: str, value: int = 0, gas: Optional[int] = None):
    """Transact and return the receipt (raises on revert)."""
    params = {"from": sender, "value": value}
    if gas is not None:
        params["gas"] = gas
    tx = fn.transact(params)
    rcpt = env.w3.eth.wait_for_transaction_receipt(tx)
    if rcpt["status"] != 1:
        raise RuntimeError(f"transaction reverted: {tx.hex()}")
    return rcpt


def reveal_args(root, sketch, meta, salt, tree_size, verdict, parent, snapshot, uri):
    return (root, sketch, meta, salt, tree_size, verdict, parent, snapshot, uri)


@dataclass
class Prepared:
    """A committed project whose contest window has passed and that the committee has attested."""
    commitment: bytes
    args: tuple
    sigs: List[bytes]
    snapshot: int
    commit_receipt: dict


def prepare(env: Env, reg, committee, signers, creator: str, root: bytes, tree_size: int, verdict: int = 1,
            parent: int = 0, uri: Optional[str] = None, sketch: Optional[bytes] = None, meta: Optional[bytes] = None,
            wait: Optional[int] = None, config: Optional[bytes] = None) -> Prepared:
    from outshine.oracle import cid_v1_raw
    salt = secrets.token_bytes(32)
    meta = meta or secrets.token_bytes(32)
    sketch = sketch or secrets.token_bytes(32)
    c = commitment(root, sketch, meta, creator, salt)
    r1 = send(env, reg.functions.commit(c), creator)
    window = reg.functions.contestWindow().call() if wait is None else wait
    snapshot = r1["blockNumber"] + window
    while env.block() <= snapshot:            # the reveal must be mined after the snapshot block
        env.mine(1)
    sigs = committee.attest(signers, commitment=c, verdict=verdict, parent=parent, tree_size=tree_size,
                            snapshot=snapshot, oracle_config=config or reg.functions.oracleConfig().call())
    args = reveal_args(root, sketch, meta, salt, tree_size, verdict, parent, snapshot, uri or "ipfs://" + cid_v1_raw(meta))
    return Prepared(c, args, sigs, snapshot, r1)


def register(env: Env, reg, committee, signers, creator: str, root: bytes, tree_size: int, verdict: int = 1,
             parent: int = 0, **kw):
    """Full commit -> contest window -> attest -> reveal flow. Returns (token_id, commit_rcpt, reveal_rcpt)."""
    p = prepare(env, reg, committee, signers, creator, root, tree_size, verdict, parent, **kw)
    r2 = send(env, reg.functions.reveal(p.args, p.sigs), creator)
    logs = reg.events.Registered().process_receipt(r2)
    return logs[0]["args"]["tokenId"], p.commit_receipt, r2


# --------------------------------------------------------------------------- superseded v1 contract
def deploy_v1(env: Env, verifiers: Sequence[str], threshold: int, stake_wei: int = STAKE, sender=None):
    return deploy_plain(env, "OutShineRegistryV1", "test/OutShineRegistryV1.sol", list(verifiers), threshold, stake_wei,
                        sender=sender)


def commitment_v1(root: bytes, meta_hash: bytes, creator: str, salt: bytes) -> bytes:
    return hashlib.sha256(root + meta_hash + bytes.fromhex(creator[2:]) + salt).digest()


V1_TYPES = {"Attestation": [{"name": n, "type": t} for n, t in (
    ("root", "bytes32"), ("sketchDigest", "bytes32"), ("metaHash", "bytes32"), ("creator", "address"),
    ("verdict", "uint8"), ("parent", "uint256"), ("treeSize", "uint32"), ("deadline", "uint64"))]}


def attest_v1(accounts, chain_id: int, contract: str, message: dict) -> List[bytes]:
    from eth_account.messages import encode_typed_data
    dom = {"name": "OutShineRegistry", "version": "1", "chainId": chain_id, "verifyingContract": contract}
    msg = encode_typed_data(domain_data=dom, message_types=V1_TYPES, message_data=message)
    return [s for _, s in sorted((int(a.address, 16), a.sign_message(msg).signature) for a in accounts)]


def resolution_v1(accounts, chain_id: int, contract: str, **m) -> List[bytes]:
    from eth_account.messages import encode_typed_data
    from outshine.oracle.attestation import RESOLUTION_TYPES
    dom = {"name": "OutShineRegistry", "version": "1", "chainId": chain_id, "verifyingContract": contract}
    msg = encode_typed_data(domain_data=dom, message_types=RESOLUTION_TYPES, message_data=m)
    return [s for _, s in sorted((int(a.address, 16), a.sign_message(msg).signature) for a in accounts)]
