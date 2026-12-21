"""Deploy and drive OutShineRegistry on an in-process EVM (py-evm via eth-tester).

The harness is shared by the unit tests (tests/test_contract.py) and the gas
experiment (experiments/exp4_contract.py).  Contracts are compiled with
solc 0.8.30 (standard JSON in build.json, optimizer 200 runs, EVM cancun); the
bytecode is read from build_out.json.
"""

from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence

from eth_account import Account
from web3 import Web3, EthereumTesterProvider
from eth_tester import EthereumTester, PyEVMBackend

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build_out.json"


def load_artifact(name: str = "OutShineRegistry", source: Optional[str] = None):
    out = json.loads(BUILD.read_text())
    c = out["contracts"][source or f"{name}.sol"][name]
    return c["abi"], "0x" + c["evm"]["bytecode"]["object"]


def deploy_plain(env: "Env", name: str, source: str, *args, sender=None):
    abi, bytecode = load_artifact(name, source)
    C = env.w3.eth.contract(abi=abi, bytecode=bytecode)
    rcpt = env.w3.eth.wait_for_transaction_receipt(C.constructor(*args).transact({"from": sender or env.accounts[0]}))
    return env.w3.eth.contract(address=rcpt.contractAddress, abi=abi), rcpt


@dataclass
class Env:
    w3: Web3
    tester: EthereumTester
    accounts: List[str]

    def mine(self, n: int = 1):
        self.tester.mine_blocks(n)

    def now(self) -> int:
        return self.w3.eth.get_block("latest")["timestamp"]


def new_env() -> Env:
    backend = PyEVMBackend()
    tester = EthereumTester(backend)
    w3 = Web3(EthereumTesterProvider(tester))
    return Env(w3, tester, list(w3.eth.accounts))


def deploy(env: Env, verifiers: Sequence[str], threshold: int, stake_wei: int = 10 ** 16, sender=None):
    abi, bytecode = load_artifact()
    C = env.w3.eth.contract(abi=abi, bytecode=bytecode)
    tx = C.constructor(list(verifiers), threshold, stake_wei).transact({"from": sender or env.accounts[0]})
    rcpt = env.w3.eth.wait_for_transaction_receipt(tx)
    return env.w3.eth.contract(address=rcpt.contractAddress, abi=abi), rcpt


def commitment(root: bytes, meta_hash: bytes, creator: str, salt: bytes) -> bytes:
    import hashlib
    return hashlib.sha256(root + meta_hash + bytes.fromhex(creator[2:]) + salt).digest()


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


def reveal_args(root, sketch, meta, salt, tree_size, verdict, parent, deadline, uri):
    return (root, sketch, meta, salt, tree_size, verdict, parent, deadline, uri)


def register(env: Env, reg, committee, signers, creator: str, root: bytes, tree_size: int,
             verdict: int = 1, parent: int = 0, uri: Optional[str] = None, sketch: Optional[bytes] = None,
             meta: Optional[bytes] = None):
    """Full commit -> (mine) -> attest -> reveal flow. Returns (token_id, commit_rcpt, reveal_rcpt)."""
    from outshine.oracle import cid_v1_raw
    salt = secrets.token_bytes(32)
    meta = meta or secrets.token_bytes(32)
    sketch = sketch or secrets.token_bytes(32)
    uri = uri or "ipfs://" + cid_v1_raw(meta)
    c = commitment(root, meta, creator, salt)
    r1 = send(env, reg.functions.commit(c), creator)
    deadline = env.now() + 3600
    sigs = committee.attest(signers, root=root, sketch_digest=sketch, meta_hash=meta, creator=creator,
                            verdict=verdict, parent=parent, tree_size=tree_size, deadline=deadline)
    args = reveal_args(root, sketch, meta, salt, tree_size, verdict, parent, deadline, uri)
    r2 = send(env, reg.functions.reveal(args, sigs), creator)
    logs = reg.events.Registered().process_receipt(r2)
    return logs[0]["args"]["tokenId"], r1, r2
