// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";

/// @notice Quorum check used by OutShineRegistry, isolated for the gas comparison:
///         t individual secp256k1 signatures in increasing signer order.
contract QuorumECDSA {
    mapping(address => bool) public isVerifier;
    uint256 public immutable threshold;

    constructor(address[] memory v, uint256 t) {
        for (uint256 i = 0; i < v.length; i++) isVerifier[v[i]] = true;
        threshold = t;
    }

    function check(bytes32 digest, bytes[] calldata sigs) external view returns (bool) {
        uint256 valid;
        address last;
        for (uint256 i = 0; i < sigs.length; i++) {
            address s = ECDSA.recover(digest, sigs[i]);
            if (s <= last) continue;
            last = s;
            if (isVerifier[s]) valid++;
        }
        require(valid >= threshold, "quorum");
        return true;
    }
}
