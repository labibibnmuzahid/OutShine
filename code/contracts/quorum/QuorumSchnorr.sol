// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @notice Quorum check with one threshold Schnorr signature over secp256k1.
///
/// A t-of-m committee that runs FROST (RFC 9591) holds shares of one key and produces an
/// ordinary Schnorr signature (e, s) under it, so the contract does the same work for every
/// committee size.  The signature does not reveal which members took part.  s*G - e*P is
/// computed with the ecrecover precompile.
contract QuorumSchnorr {
    uint256 private constant N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141;
    uint256 public immutable px;
    uint8 public immutable parity;   // 27 if the y coordinate of the group key is even, else 28

    constructor(uint256 px_, uint8 parity_) {
        require(px_ != 0 && px_ < N, "key");
        px = px_;
        parity = parity_;
    }

    function check(bytes32 digest, uint256 e, uint256 s) external view returns (bool) {
        require(s != 0 && s < N && e != 0 && e < N, "range");
        address r = ecrecover(bytes32(N - mulmod(s, px, N)), parity, bytes32(px), bytes32(N - mulmod(e, px, N)));
        require(r != address(0) && e == uint256(keccak256(abi.encodePacked(r, px, parity, digest))) % N, "signature");
        return true;
    }
}
