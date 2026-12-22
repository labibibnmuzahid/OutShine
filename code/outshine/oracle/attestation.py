"""EIP-712 attestations signed by the t-of-m verifier committee.

Every committee member re-runs the deterministic fingerprinting and
similarity check and signs the same typed-data message; the registry contract
recovers the signers with ``ecrecover`` and requires at least ``threshold``
distinct members (signatures are submitted in increasing signer order).

An attestation covers the commitment c = SHA-256(root || sketch digest ||
metadata digest || creator || salt) rather than its parts, so it can be used
once, by one account, for one project.  It also names the block at which the
oracle evaluated the project and the digest of the oracle configuration, so
the verdict can be recomputed by anyone who holds the sketches.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Sequence

from eth_account import Account
from eth_account.messages import encode_typed_data

DOMAIN_NAME, DOMAIN_VERSION = "OutShineRegistry", "2"

ATTESTATION_TYPES = {
    "Attestation": [
        {"name": "commitment", "type": "bytes32"},
        {"name": "verdict", "type": "uint8"},
        {"name": "parent", "type": "uint256"},
        {"name": "treeSize", "type": "uint32"},
        {"name": "snapshot", "type": "uint64"},
        {"name": "oracleConfig", "type": "bytes32"},
    ]
}
RESOLUTION_TYPES = {
    "Resolution": [
        {"name": "tokenId", "type": "uint256"},
        {"name": "upheld", "type": "bool"},
        {"name": "evidence", "type": "bytes32"},
        {"name": "round", "type": "uint256"},
        {"name": "deadline", "type": "uint64"},
    ]
}
REBIND_TYPES = {
    "Rebind": [
        {"name": "tokenId", "type": "uint256"},
        {"name": "newOwner", "type": "address"},
        {"name": "nonce", "type": "uint256"},
        {"name": "deadline", "type": "uint64"},
    ]
}


@dataclass
class Committee:
    accounts: Sequence  # eth_account LocalAccount objects
    chain_id: int
    contract: str

    @classmethod
    def generate(cls, m: int, chain_id: int, contract: str, seed: int = 0) -> "Committee":
        accts = [Account.from_key((seed * 1_000_003 + i + 1).to_bytes(32, "big")) for i in range(m)]
        return cls(accts, chain_id, contract)

    @property
    def addresses(self) -> List[str]:
        return [a.address for a in self.accounts]

    def _domain(self) -> dict:
        return {"name": DOMAIN_NAME, "version": DOMAIN_VERSION, "chainId": self.chain_id,
                "verifyingContract": self.contract}

    def _sign(self, signers: Sequence, primary: str, types: dict, message: dict) -> List[bytes]:
        msg = encode_typed_data(domain_data=self._domain(), message_types=types, message_data=message)
        sigs = [(int(a.address, 16), a.sign_message(msg).signature) for a in signers]
        return [s for _, s in sorted(sigs)]  # increasing signer address

    def attest(self, signers: Sequence, *, commitment: bytes, verdict: int, parent: int, tree_size: int,
               snapshot: int, oracle_config: bytes) -> List[bytes]:
        return self._sign(signers, "Attestation", ATTESTATION_TYPES, {
            "commitment": commitment, "verdict": verdict, "parent": parent, "treeSize": tree_size,
            "snapshot": snapshot, "oracleConfig": oracle_config})

    def resolution(self, signers: Sequence, *, token_id: int, upheld: bool, evidence: bytes, round_: int,
                   deadline: int):
        return self._sign(signers, "Resolution", RESOLUTION_TYPES, {
            "tokenId": token_id, "upheld": upheld, "evidence": evidence, "round": round_, "deadline": deadline})

    def rebind(self, signers: Sequence, *, token_id: int, new_owner: str, nonce: int, deadline: int):
        return self._sign(signers, "Rebind", REBIND_TYPES, {
            "tokenId": token_id, "newOwner": new_owner, "nonce": nonce, "deadline": deadline})
