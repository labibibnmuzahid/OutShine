// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @notice Attributable quorum check with one aggregated BLS12-381 signature (EIP-2537).
///
/// Public keys are in G1 and signatures in G2.  The contract stores the sum of all committee
/// keys and the negated key of every member.  The caller names the members who did not sign;
/// their keys are subtracted from the sum, so the signers remain publicly identifiable and
/// the cost grows with the number of absent members instead of the number of signers.
/// Keys must be registered with a proof of possession (checked off chain in this prototype)
/// to exclude rogue-key attacks.
contract QuorumBLS {
    struct Key { bytes32 hi; bytes32 xlo; bytes32 ylo; }   // hi = x[0:16] || y[0:16]

    uint256 public immutable members;
    uint256 public immutable threshold;
    Key private sum;
    mapping(uint256 => Key) private negated;

    bytes private constant DST = "OUTSHINE_BLS12381G2_XMD:SHA-256_SSWU_RO_V1";
    // base field modulus, left-padded to 64 bytes
    bytes32 private constant P_HI = 0x000000000000000000000000000000001a0111ea397fe69a4b1ba7b6434bacd7;
    bytes32 private constant P_LO = 0x64774b84f38512bf6730d2a0f6b0f6241eabfffeb153ffffb9feffffffffaaab;
    // negated generator of G1
    bytes32 private constant NG_X_HI = 0x0000000000000000000000000000000017f1d3a73197d7942695638c4fa9ac0f;
    bytes32 private constant NG_X_LO = 0xc3688c4f9774b905a14e3a3f171bac586c55e83ff97a1aeffb3af00adb22c6bb;
    bytes32 private constant NG_Y_HI = 0x00000000000000000000000000000000114d1d6855d545a8aa7d76c8cf2e21f2;
    bytes32 private constant NG_Y_LO = 0x67816aef1db507c96655b9d5caac42364e6f38ba0ecb751bad54dcd6b939c2ca;

    constructor(Key memory sum_, Key[] memory negated_, uint256 t) {
        sum = sum_;
        for (uint256 i = 0; i < negated_.length; i++) negated[i] = negated_[i];
        members = negated_.length;
        threshold = t;
    }

    /// @param absent bitmap of the committee members whose signature is not in `sig`
    function check(bytes32 digest, uint256 absent, bytes calldata sig) external view returns (bool) {
        require(sig.length == 256, "sig");
        bytes32[8] memory acc;                       // two G1 points for G1ADD
        _load(sum, acc, 0);
        uint256 missing;
        for (uint256 b = absent; b != 0; b &= b - 1) {
            uint256 i = _lsb(b);
            require(i < members, "member");
            missing++;
            _load(negated[i], acc, 4);
            assembly ("memory-safe") {
                if iszero(staticcall(gas(), 0x0b, acc, 0x100, acc, 0x80)) { revert(0, 0) }
            }
        }
        require(members - missing >= threshold, "quorum");
        bytes32[8] memory h = hashToG2(digest);
        bytes32[24] memory p;                        // e(acc, H(m)) * e(-g1, sig) == 1
        p[0] = acc[0]; p[1] = acc[1]; p[2] = acc[2]; p[3] = acc[3];
        for (uint256 i = 0; i < 8; i++) p[4 + i] = h[i];
        p[12] = NG_X_HI; p[13] = NG_X_LO; p[14] = NG_Y_HI; p[15] = NG_Y_LO;
        assembly ("memory-safe") {
            calldatacopy(add(p, 0x200), sig.offset, 0x100)
            if iszero(staticcall(gas(), 0x0f, p, 0x300, p, 0x20)) { revert(0, 0) }
        }
        require(uint256(p[0]) == 1, "signature");
        return true;
    }

    /// @notice RFC 9380 hash-to-curve for a 32-byte message (BLS12381G2_XMD:SHA-256_SSWU_RO_).
    function hashToG2(bytes32 m) public view returns (bytes32[8] memory out) {
        bytes memory dst = abi.encodePacked(DST, uint8(bytes(DST).length));
        bytes32 b0 = sha256(abi.encodePacked(new bytes(64), m, uint16(256), uint8(0), dst));
        bytes32[8] memory u;
        u[0] = sha256(abi.encodePacked(b0, uint8(1), dst));
        for (uint256 i = 1; i < 8; i++) u[i] = sha256(abi.encodePacked(b0 ^ u[i - 1], uint8(i + 1), dst));
        bytes32[16] memory f;                        // four field elements of 64 bytes, then two points
        for (uint256 i = 0; i < 4; i++) (f[2 * i], f[2 * i + 1]) = _reduce(u[2 * i], u[2 * i + 1]);
        assembly ("memory-safe") {
            let q := mload(0x40)
            if iszero(staticcall(gas(), 0x11, f, 0x80, q, 0x100)) { revert(0, 0) }
            if iszero(staticcall(gas(), 0x11, add(f, 0x80), 0x80, add(q, 0x100), 0x100)) { revert(0, 0) }
            if iszero(staticcall(gas(), 0x0d, q, 0x200, out, 0x100)) { revert(0, 0) }
        }
    }

    /// @dev 512-bit integer modulo p with the MODEXP precompile (exponent 1).
    function _reduce(bytes32 hi, bytes32 lo) private view returns (bytes32 rhi, bytes32 rlo) {
        bytes memory input = abi.encodePacked(uint256(64), uint256(1), uint256(64), hi, lo, uint8(1), P_HI, P_LO);
        assembly ("memory-safe") {
            let q := mload(0x40)
            if iszero(staticcall(gas(), 0x05, add(input, 0x20), mload(input), q, 0x40)) { revert(0, 0) }
            rhi := mload(q)
            rlo := mload(add(q, 0x20))
        }
    }

    function _load(Key storage k, bytes32[8] memory dst, uint256 at) private view {
        bytes32 hi = k.hi;
        dst[at] = hi >> 128;
        dst[at + 1] = k.xlo;
        dst[at + 2] = bytes32(uint256(uint128(uint256(hi))));
        dst[at + 3] = k.ylo;
    }

    function _lsb(uint256 x) private pure returns (uint256 r) {
        x &= (~x + 1);
        if (x >> 128 != 0) { r += 128; x >>= 128; }
        if (x >> 64 != 0) { r += 64; x >>= 64; }
        if (x >> 32 != 0) { r += 32; x >>= 32; }
        if (x >> 16 != 0) { r += 16; x >>= 16; }
        if (x >> 8 != 0) { r += 8; x >>= 8; }
        if (x >> 4 != 0) { r += 4; x >>= 4; }
        if (x >> 2 != 0) { r += 2; x >>= 2; }
        if (x >> 1 != 0) r += 1;
    }
}
