// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {ERC721} from "@openzeppelin/contracts/token/ERC721/ERC721.sol";
import {EIP712} from "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";

/// @notice Minimal soulbound NFT interface (EIP-5192).
interface IERC5192V1 {
    event Locked(uint256 tokenId);
    event Unlocked(uint256 tokenId);
    function locked(uint256 tokenId) external view returns (bool);
}

/// @title OutShineRegistryV1 (superseded; kept as a target for the attack regression tests)
/// @notice Proof-of-originality registry for technology project portfolios.
///
///  * A project is identified by the RFC 6962 SHA-256 Merkle root of its files.
///  * Registration is two-phase (commit-reveal).  The commitment
///        c = SHA-256(root || metaHash || creator || salt)
///    hides the project (pre-image resistance, random salt) and binds it to the
///    creator's address, so a front-runner who copies the reveal transaction
///    from the mempool cannot reuse it.
///  * The reveal must carry an EIP-712 attestation signed by at least
///    `threshold` members of the verifier committee, which ran the off-chain
///    similarity check (verdict ORIGINAL or DERIVATIVE with a declared parent).
///  * Each registration is a soulbound ERC-721 token (EIP-5192): it cannot be
///    sold or transferred, only re-bound to a new key with committee approval.
///  * Anyone can verify that a single file belongs to a registered project with
///    an O(log n) inclusion proof (RFC 9162 algorithm, SHA-256 precompile).
///  * Registrations can be challenged with a stake; the committee resolves.
contract OutShineRegistryV1 is ERC721, EIP712, IERC5192V1 {
    // ------------------------------------------------------------------ types
    enum Verdict { NONE, ORIGINAL, DERIVATIVE }
    enum Status { NONE, ACTIVE, CHALLENGED, REVOKED }

    struct Registration {
        bytes32 root;          // SHA-256 Merkle root of the project's files
        bytes32 sketchDigest;  // SHA-256 of the published similarity sketch
        uint64 committedAt;    // block number of the commitment (priority evidence)
        uint64 registeredAt;   // block timestamp of the reveal
        uint32 treeSize;       // number of files (Merkle leaves)
        Verdict verdict;
        Status status;
        uint256 parent;        // parent token for DERIVATIVE works (0 = none)
    }

    struct Challenge {
        address challenger;
        uint96 stake;
        bytes32 evidence;      // SHA-256 of the evidence bundle (e.g. on IPFS)
    }

    // -------------------------------------------------------------- constants
    bytes32 public constant ATTESTATION_TYPEHASH = keccak256(
        "Attestation(bytes32 root,bytes32 sketchDigest,bytes32 metaHash,address creator,uint8 verdict,uint256 parent,uint32 treeSize,uint64 deadline)"
    );
    bytes32 public constant RESOLUTION_TYPEHASH =
        keccak256("Resolution(uint256 tokenId,bool upheld,bytes32 evidence,uint256 round,uint64 deadline)");
    bytes32 public constant REBIND_TYPEHASH =
        keccak256("Rebind(uint256 tokenId,address newOwner,uint256 nonce,uint64 deadline)");

    uint64 public constant MIN_REVEAL_DELAY = 1;     // blocks between commit and reveal
    uint64 public constant MAX_REVEAL_DELAY = 7200;  // commitment expiry (blocks)

    // ------------------------------------------------------------------ state
    address public governance;
    uint8 public threshold;
    uint96 public challengeStake;
    mapping(address => bool) public isVerifier;

    mapping(bytes32 => uint64) public commitments;   // commitment -> block number
    mapping(bytes32 => uint256) public tokenOfRoot;  // exact-duplicate guard
    mapping(uint256 => Registration) public registrations;
    mapping(uint256 => Challenge) public challenges;
    mapping(uint256 => string) private _uris;
    mapping(uint256 => uint256) public rebindNonce;
    mapping(uint256 => uint256) public challengeRound;  // binds resolutions to one dispute
    uint256 public nextId = 1;
    bool private _rebinding;

    // ----------------------------------------------------------------- events
    event Committed(bytes32 indexed commitment, uint64 blockNumber);
    event Registered(uint256 indexed tokenId, address indexed creator, bytes32 indexed root,
                     Verdict verdict, uint256 parent);
    event Challenged(uint256 indexed tokenId, address indexed challenger, bytes32 evidence);
    event Resolved(uint256 indexed tokenId, bool upheld);
    event Rebound(uint256 indexed tokenId, address indexed from, address indexed to);
    event VerifierSet(address indexed verifier, bool enabled);
    event ThresholdSet(uint8 threshold);

    // ----------------------------------------------------------------- errors
    error NotGovernance();
    error Soulbound();
    error UnknownCommitment();
    error RevealTooEarly();
    error CommitmentExpired();
    error DuplicateRoot(uint256 existingToken);
    error AttestationExpired();
    error InsufficientSignatures(uint256 valid, uint8 required);
    error BadVerdict();
    error BadParent();
    error NotActive();
    error NotChallenged();
    error WrongStake();
    error AlreadyCommitted();
    error EmptyProject();
    error ZeroAddress();

    modifier onlyGovernance() {
        if (msg.sender != governance) revert NotGovernance();
        _;
    }

    constructor(address[] memory verifiers, uint8 threshold_, uint96 challengeStake_)
        ERC721("OutShine Project Credential", "OUTSHINE")
        EIP712("OutShineRegistry", "1")
    {
        governance = msg.sender;
        for (uint256 i = 0; i < verifiers.length; i++) {
            isVerifier[verifiers[i]] = true;
            emit VerifierSet(verifiers[i], true);
        }
        threshold = threshold_;
        challengeStake = challengeStake_;
        emit ThresholdSet(threshold_);
    }

    // ------------------------------------------------------------- governance
    function setVerifier(address v, bool enabled) external onlyGovernance {
        isVerifier[v] = enabled;
        emit VerifierSet(v, enabled);
    }

    function setThreshold(uint8 t) external onlyGovernance {
        threshold = t;
        emit ThresholdSet(t);
    }

    function setGovernance(address g) external onlyGovernance {
        governance = g;
    }

    // ------------------------------------------------------- commit / reveal
    /// @notice Phase 1: publish c = SHA-256(root || metaHash || creator || salt).
    function commit(bytes32 commitment) external {
        if (commitments[commitment] != 0) revert AlreadyCommitted();
        commitments[commitment] = uint64(block.number);
        emit Committed(commitment, uint64(block.number));
    }

    function commitmentOf(bytes32 root, bytes32 metaHash, address creator, bytes32 salt)
        public pure returns (bytes32)
    {
        return sha256(abi.encodePacked(root, metaHash, creator, salt));
    }

    struct RevealArgs {
        bytes32 root;
        bytes32 sketchDigest;
        bytes32 metaHash;
        bytes32 salt;
        uint32 treeSize;
        Verdict verdict;
        uint256 parent;
        uint64 deadline;
        string uri;            // ipfs://<CID of the metadata JSON>
    }

    /// @notice Phase 2: reveal the project and mint the soulbound credential.
    /// @param sigs committee signatures over the EIP-712 Attestation, ordered by
    ///        strictly increasing signer address (prevents double counting).
    function reveal(RevealArgs calldata a, bytes[] calldata sigs) external returns (uint256 tokenId) {
        bytes32 c = commitmentOf(a.root, a.metaHash, msg.sender, a.salt);
        uint64 at = commitments[c];
        if (at == 0) revert UnknownCommitment();
        if (block.number < at + MIN_REVEAL_DELAY) revert RevealTooEarly();
        if (block.number > at + MAX_REVEAL_DELAY) revert CommitmentExpired();
        uint256 existing = tokenOfRoot[a.root];
        if (existing != 0) revert DuplicateRoot(existing);
        if (a.treeSize == 0) revert EmptyProject();
        if (a.verdict == Verdict.NONE) revert BadVerdict();
        if (a.verdict == Verdict.DERIVATIVE) {
            if (registrations[a.parent].status != Status.ACTIVE) revert BadParent();
        } else if (a.parent != 0) {
            revert BadParent();
        }
        if (block.timestamp > a.deadline) revert AttestationExpired();

        _requireQuorum(_attestationDigest(a, msg.sender), sigs);

        delete commitments[c];
        tokenId = nextId++;
        tokenOfRoot[a.root] = tokenId;
        registrations[tokenId] = Registration({
            root: a.root,
            sketchDigest: a.sketchDigest,
            committedAt: at,
            registeredAt: uint64(block.timestamp),
            treeSize: a.treeSize,
            verdict: a.verdict,
            status: Status.ACTIVE,
            parent: a.parent
        });
        _uris[tokenId] = a.uri;
        _mint(msg.sender, tokenId);
        emit Locked(tokenId);
        emit Registered(tokenId, msg.sender, a.root, a.verdict, a.parent);
    }

    // ------------------------------------------------------------- disputes
    function challenge(uint256 tokenId, bytes32 evidence) external payable {
        Registration storage r = registrations[tokenId];
        if (r.status != Status.ACTIVE) revert NotActive();
        if (msg.value != challengeStake) revert WrongStake();
        r.status = Status.CHALLENGED;
        challenges[tokenId] = Challenge(msg.sender, uint96(msg.value), evidence);
        emit Challenged(tokenId, msg.sender, evidence);
    }

    function resolve(uint256 tokenId, bool upheld, uint64 deadline, bytes[] calldata sigs) external {
        Registration storage r = registrations[tokenId];
        if (r.status != Status.CHALLENGED) revert NotChallenged();
        if (block.timestamp > deadline) revert AttestationExpired();
        Challenge memory ch = challenges[tokenId];
        uint256 round = challengeRound[tokenId]++;   // a resolution cannot be replayed
        bytes32 digest = _hashTypedDataV4(keccak256(abi.encode(
            RESOLUTION_TYPEHASH, tokenId, upheld, ch.evidence, round, deadline)));
        _requireQuorum(digest, sigs);
        delete challenges[tokenId];
        if (upheld) {
            r.status = Status.REVOKED;   // record kept for auditability
            delete tokenOfRoot[r.root];  // free the root so the rightful author can register it
            _transferValue(ch.challenger, ch.stake);
        } else {
            r.status = Status.ACTIVE;
            _transferValue(governance, ch.stake);  // frivolous challenge: stake forfeited
        }
        emit Resolved(tokenId, upheld);
    }

    // ------------------------------------------------------------ key loss
    function rebind(uint256 tokenId, address newOwner, uint64 deadline, bytes[] calldata sigs) external {
        address from = _requireOwned(tokenId);
        if (newOwner == address(0)) revert ZeroAddress();
        if (block.timestamp > deadline) revert AttestationExpired();
        uint256 nonce = rebindNonce[tokenId]++;
        bytes32 digest = _hashTypedDataV4(keccak256(abi.encode(
            REBIND_TYPEHASH, tokenId, newOwner, nonce, deadline)));
        _requireQuorum(digest, sigs);
        _rebinding = true;
        _update(newOwner, tokenId, address(0));
        _rebinding = false;
        emit Rebound(tokenId, from, newOwner);
    }

    // -------------------------------------------------------- verification
    /// @notice Leaf hash of a file: SHA-256(0x00 || uint16(len(path)) || path || SHA-256(file)).
    function fileLeaf(string calldata path, bytes32 fileDigest) public pure returns (bytes32) {
        bytes memory p = bytes(path);
        require(p.length <= type(uint16).max, "path");
        return sha256(abi.encodePacked(bytes1(0x00), uint16(p.length), p, fileDigest));
    }

    /// @notice RFC 9162 (Sec. 2.1.3.2) inclusion-proof verification with SHA-256.
    function verifyInclusion(bytes32 leaf, uint256 index, uint256 size, bytes32[] calldata proof, bytes32 root)
        public pure returns (bool)
    {
        if (index >= size) return false;
        uint256 fn = index;
        uint256 sn = size - 1;
        bytes32 r = leaf;
        for (uint256 i = 0; i < proof.length; i++) {
            if (sn == 0) return false;
            if ((fn & 1) == 1 || fn == sn) {
                r = sha256(abi.encodePacked(bytes1(0x01), proof[i], r));
                if ((fn & 1) == 0) {
                    while (fn != 0 && (fn & 1) == 0) {
                        fn >>= 1;
                        sn >>= 1;
                    }
                }
            } else {
                r = sha256(abi.encodePacked(bytes1(0x01), r, proof[i]));
            }
            fn >>= 1;
            sn >>= 1;
        }
        return sn == 0 && r == root;
    }

    /// @notice True iff `path` with content digest `fileDigest` is part of the
    ///         ACTIVE registered project `tokenId`.
    function verifyFile(uint256 tokenId, string calldata path, bytes32 fileDigest, uint256 index,
                        bytes32[] calldata proof) external view returns (bool)
    {
        Registration storage r = registrations[tokenId];
        if (r.status != Status.ACTIVE) return false;
        return verifyInclusion(fileLeaf(path, fileDigest), index, r.treeSize, proof, r.root);
    }

    // ------------------------------------------------------------- ERC-721
    function tokenURI(uint256 tokenId) public view override returns (string memory) {
        _requireOwned(tokenId);
        return _uris[tokenId];
    }

    function locked(uint256 tokenId) external view returns (bool) {
        _requireOwned(tokenId);
        return true;
    }

    function supportsInterface(bytes4 interfaceId) public view override returns (bool) {
        return interfaceId == type(IERC5192V1).interfaceId || super.supportsInterface(interfaceId);
    }

    /// @dev Soulbound: only mint, burn and committee-approved re-binding move tokens.
    function _update(address to, uint256 tokenId, address auth) internal override returns (address) {
        address from = _ownerOf(tokenId);
        if (from != address(0) && to != address(0) && !_rebinding) revert Soulbound();
        return super._update(to, tokenId, auth);
    }

    // ------------------------------------------------------------ internals
    function _attestationDigest(RevealArgs calldata a, address creator) internal view returns (bytes32) {
        return _hashTypedDataV4(keccak256(abi.encode(
            ATTESTATION_TYPEHASH, a.root, a.sketchDigest, a.metaHash, creator,
            uint8(a.verdict), a.parent, a.treeSize, a.deadline)));
    }

    function _requireQuorum(bytes32 digest, bytes[] calldata sigs) internal view {
        uint256 valid;
        address last;
        for (uint256 i = 0; i < sigs.length; i++) {
            address s = ECDSA.recover(digest, sigs[i]);
            if (s <= last) continue;   // enforce strictly increasing signers
            last = s;
            if (isVerifier[s]) valid++;
        }
        if (valid < threshold) revert InsufficientSignatures(valid, threshold);
    }

    function _transferValue(address to, uint256 amount) private {
        (bool ok, ) = payable(to).call{value: amount}("");
        require(ok, "transfer");
    }
}
