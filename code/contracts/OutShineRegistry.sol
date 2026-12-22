// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {ERC721} from "@openzeppelin/contracts/token/ERC721/ERC721.sol";
import {EIP712} from "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";

/// @notice Minimal soulbound NFT interface (EIP-5192).
interface IERC5192 {
    event Locked(uint256 tokenId);
    event Unlocked(uint256 tokenId);
    function locked(uint256 tokenId) external view returns (bool);
}

/// @title OutShineRegistry
/// @notice Originality registry for technology project portfolios.
///
///  * A project is identified by the RFC 9162 SHA-256 Merkle root of its files.
///  * Registration is two-phase.  The commitment
///        c = SHA-256(root || sketchDigest || metaHash || creator || salt)
///    hides the project and binds it, its similarity sketch and the creator.
///  * The committee signs c itself, so a set of signatures is useless to any
///    other account and is spent together with the commitment: a commitment is
///    marked CONSUMED when it is revealed and can never be used again.
///  * An attestation names the block (`snapshot`) at which the off-chain oracle
///    evaluated the project.  The contract accepts it only if the snapshot is at
///    least `contestWindow` blocks after the commitment.  During that window every
///    honest verifier learns of competing submissions, and the earliest commitment
///    wins.  The oracle's parameters are pinned by `oracleConfig`, so anyone who
///    holds the sketches can recompute the verdict and expose a false one.
///  * The signature threshold must exceed two thirds of the committee, so any two
///    quorums share an honest verifier when fewer than one third are corrupt.
///  * Each registration is a soulbound ERC-721 token (EIP-5192) that only a quorum
///    can re-bind to a new key.  A revoked token is burned; its record is kept.
///  * A registration can be challenged with a stake.  An unresolved challenge
///    expires, and payments are withdrawn rather than pushed, so no party can
///    block a resolution by refusing a transfer.
contract OutShineRegistry is ERC721, EIP712, IERC5192 {
    // ------------------------------------------------------------------ types
    enum Verdict { NONE, ORIGINAL, DERIVATIVE }
    enum Status { NONE, ACTIVE, CHALLENGED, REVOKED }

    struct Registration {
        bytes32 root;          // Merkle root of the project's files
        bytes32 sketchDigest;  // Merkle root of the per-file similarity sketches
        uint64 committedAt;    // block of the commitment (priority evidence)
        uint64 snapshot;       // block at which the oracle evaluated the project
        uint64 registeredAt;   // block of the reveal
        uint32 treeSize;       // number of files (Merkle leaves)
        Verdict verdict;
        Status status;
        uint256 parent;        // parent token of a DERIVATIVE work (0 = none)
    }

    struct Challenge {
        address challenger;
        uint64 openedAt;       // block at which the challenge was opened
        bytes32 evidence;      // SHA-256 of the evidence bundle (e.g. on IPFS)
    }

    struct Config {
        uint8 threshold;
        uint64 contestWindow;       // blocks between a commitment and the oracle snapshot
        uint64 attestationValidity; // blocks for which an attestation stays valid
        uint64 resolutionWindow;    // blocks after which an unresolved challenge expires
        uint256 challengeStake;     // wei
        bytes32 oracleConfig;       // digest of the oracle version, parameters and thresholds
    }

    struct RevealArgs {
        bytes32 root;
        bytes32 sketchDigest;
        bytes32 metaHash;
        bytes32 salt;
        uint32 treeSize;
        Verdict verdict;
        uint256 parent;
        uint64 snapshot;
        string uri;            // ipfs://<CID of the metadata JSON>
    }

    // -------------------------------------------------------------- constants
    bytes32 public constant ATTESTATION_TYPEHASH = keccak256(
        "Attestation(bytes32 commitment,uint8 verdict,uint256 parent,uint32 treeSize,uint64 snapshot,bytes32 oracleConfig)"
    );
    bytes32 public constant RESOLUTION_TYPEHASH =
        keccak256("Resolution(uint256 tokenId,bool upheld,bytes32 evidence,uint256 round,uint64 deadline)");
    bytes32 public constant REBIND_TYPEHASH =
        keccak256("Rebind(uint256 tokenId,address newOwner,uint256 nonce,uint64 deadline)");
    uint64 public constant CONSUMED = type(uint64).max;

    uint64 public immutable contestWindow;
    uint64 public immutable attestationValidity;
    uint64 public immutable resolutionWindow;
    uint256 public immutable challengeStake;

    // ------------------------------------------------------------------ state
    address public governance;
    uint8 public threshold;
    uint8 public verifierCount;
    bytes32 public oracleConfig;
    mapping(address => bool) public isVerifier;

    mapping(bytes32 => uint64) public commitments;     // commitment -> block, or CONSUMED
    mapping(bytes32 => uint256) public tokenOfRoot;    // exact-duplicate guard
    mapping(uint256 => Registration) public registrations;
    mapping(uint256 => Challenge) public challenges;
    mapping(uint256 => string) public metadataOf;      // survives revocation
    mapping(uint256 => uint256) public rebindNonce;
    mapping(uint256 => uint256) public challengeRound; // binds resolutions to one dispute
    mapping(address => uint256) public credits;        // withdrawable stakes
    uint256 public nextId = 1;
    bool private _rebinding;

    // ----------------------------------------------------------------- events
    event Committed(bytes32 indexed commitment, uint64 blockNumber);
    event Registered(uint256 indexed tokenId, address indexed creator, bytes32 indexed root, bytes32 commitment,
                     Verdict verdict, uint256 parent, uint64 committedAt, uint64 snapshot, bytes32 oracleConfig);
    event Challenged(uint256 indexed tokenId, address indexed challenger, bytes32 evidence);
    event Resolved(uint256 indexed tokenId, bool upheld);
    event ChallengeExpired(uint256 indexed tokenId);
    event Rebound(uint256 indexed tokenId, address indexed from, address indexed to);
    event VerifierSet(address indexed verifier, bool enabled);
    event ThresholdSet(uint8 threshold);
    event OracleConfigSet(bytes32 oracleConfig);
    event GovernanceSet(address governance);

    // ----------------------------------------------------------------- errors
    error NotGovernance();
    error Soulbound();
    error UnknownCommitment();
    error CommitmentUsed();
    error AlreadyCommitted();
    error ContestWindowOpen();
    error SnapshotNotPast();
    error AttestationExpired();
    error DuplicateRoot(uint256 existingToken);
    error EmptyProject();
    error BadVerdict();
    error BadParent();
    error InsufficientSignatures(uint256 valid, uint8 required);
    error QuorumRule();
    error NoChange();
    error NotActive();
    error NotChallenged();
    error ChallengeStillOpen();
    error WrongStake();
    error NothingToWithdraw();
    error TransferFailed();
    error ZeroAddress();

    modifier onlyGovernance() {
        if (msg.sender != governance) revert NotGovernance();
        _;
    }

    constructor(address[] memory verifiers, Config memory cfg)
        ERC721("OutShine Project Credential", "OUTSHINE")
        EIP712("OutShineRegistry", "2")
    {
        governance = msg.sender;
        for (uint256 i = 0; i < verifiers.length; i++) _setVerifier(verifiers[i], true);
        threshold = cfg.threshold;
        _checkQuorumRule();
        if (cfg.contestWindow == 0) revert ContestWindowOpen();
        contestWindow = cfg.contestWindow;
        attestationValidity = cfg.attestationValidity;
        resolutionWindow = cfg.resolutionWindow;
        challengeStake = cfg.challengeStake;
        oracleConfig = cfg.oracleConfig;
        emit ThresholdSet(cfg.threshold);
        emit OracleConfigSet(cfg.oracleConfig);
        emit GovernanceSet(msg.sender);
    }

    // ------------------------------------------------------------- governance
    /// @dev Raise the threshold before adding verifiers and remove verifiers before lowering it:
    ///      the quorum rule 3t > 2m must hold after every single change.
    function setVerifier(address v, bool enabled) external onlyGovernance {
        _setVerifier(v, enabled);
        _checkQuorumRule();
    }

    function setThreshold(uint8 t) external onlyGovernance {
        threshold = t;
        _checkQuorumRule();
        emit ThresholdSet(t);
    }

    /// @notice Pin a new oracle version or new thresholds; attestations under the old ones become invalid.
    function setOracleConfig(bytes32 c) external onlyGovernance {
        oracleConfig = c;
        emit OracleConfigSet(c);
    }

    function setGovernance(address g) external onlyGovernance {
        if (g == address(0)) revert ZeroAddress();
        governance = g;
        emit GovernanceSet(g);
    }

    // -------------------------------------------------------- commit / reveal
    /// @notice Phase 1: publish c = SHA-256(root || sketchDigest || metaHash || creator || salt).
    function commit(bytes32 commitment) external {
        if (commitments[commitment] != 0) revert AlreadyCommitted();
        commitments[commitment] = uint64(block.number);
        emit Committed(commitment, uint64(block.number));
    }

    function commitmentOf(bytes32 root, bytes32 sketchDigest, bytes32 metaHash, address creator, bytes32 salt)
        public pure returns (bytes32)
    {
        return sha256(abi.encodePacked(root, sketchDigest, metaHash, creator, salt));
    }

    /// @notice Phase 2: reveal the project and mint the soulbound credential.
    /// @param sigs committee signatures over the EIP-712 Attestation, ordered by
    ///        strictly increasing signer address (prevents double counting).
    function reveal(RevealArgs calldata a, bytes[] calldata sigs) external returns (uint256 tokenId) {
        bytes32 c = commitmentOf(a.root, a.sketchDigest, a.metaHash, msg.sender, a.salt);
        uint64 at = commitments[c];
        if (at == 0) revert UnknownCommitment();
        if (at == CONSUMED) revert CommitmentUsed();
        if (a.snapshot < at + contestWindow) revert ContestWindowOpen();
        if (a.snapshot >= block.number) revert SnapshotNotPast();
        if (block.number > a.snapshot + attestationValidity) revert AttestationExpired();
        uint256 existing = tokenOfRoot[a.root];
        if (existing != 0) revert DuplicateRoot(existing);
        if (a.treeSize == 0) revert EmptyProject();
        if (a.verdict == Verdict.NONE) revert BadVerdict();
        if (a.verdict == Verdict.DERIVATIVE) {
            if (registrations[a.parent].status != Status.ACTIVE) revert BadParent();
        } else if (a.parent != 0) {
            revert BadParent();
        }
        bytes32 cfg = oracleConfig;
        _requireQuorum(_hashTypedDataV4(keccak256(abi.encode(
            ATTESTATION_TYPEHASH, c, uint8(a.verdict), a.parent, a.treeSize, a.snapshot, cfg))), sigs);

        commitments[c] = CONSUMED;
        tokenId = nextId++;
        tokenOfRoot[a.root] = tokenId;
        registrations[tokenId] = Registration({
            root: a.root,
            sketchDigest: a.sketchDigest,
            committedAt: at,
            snapshot: a.snapshot,
            registeredAt: uint64(block.number),
            treeSize: a.treeSize,
            verdict: a.verdict,
            status: Status.ACTIVE,
            parent: a.parent
        });
        metadataOf[tokenId] = a.uri;
        _mint(msg.sender, tokenId);
        emit Locked(tokenId);
        emit Registered(tokenId, msg.sender, a.root, c, a.verdict, a.parent, at, a.snapshot, cfg);
    }

    // --------------------------------------------------------------- disputes
    function challenge(uint256 tokenId, bytes32 evidence) external payable {
        Registration storage r = registrations[tokenId];
        if (r.status != Status.ACTIVE) revert NotActive();
        if (msg.value != challengeStake) revert WrongStake();
        r.status = Status.CHALLENGED;
        challenges[tokenId] = Challenge(msg.sender, uint64(block.number), evidence);
        emit Challenged(tokenId, msg.sender, evidence);
    }

    /// @notice Decide the open dispute.  Upheld: the token is burned, the root is released and the
    ///         stake is credited back.  Dismissed: the stake is credited to the governance treasury.
    function resolve(uint256 tokenId, bool upheld, uint64 deadline, bytes[] calldata sigs) external {
        Registration storage r = registrations[tokenId];
        if (r.status != Status.CHALLENGED) revert NotChallenged();
        if (block.timestamp > deadline) revert AttestationExpired();
        Challenge memory ch = challenges[tokenId];
        uint256 round = challengeRound[tokenId]++;
        _requireQuorum(_hashTypedDataV4(keccak256(abi.encode(
            RESOLUTION_TYPEHASH, tokenId, upheld, ch.evidence, round, deadline))), sigs);
        delete challenges[tokenId];
        if (upheld) {
            r.status = Status.REVOKED;
            delete tokenOfRoot[r.root];
            credits[ch.challenger] += challengeStake;
            _burn(tokenId);
        } else {
            r.status = Status.ACTIVE;
            credits[governance] += challengeStake;
        }
        emit Resolved(tokenId, upheld);
    }

    /// @notice Anyone may close a dispute that the committee left unresolved; the challenger is refunded.
    function expireChallenge(uint256 tokenId) external {
        Registration storage r = registrations[tokenId];
        if (r.status != Status.CHALLENGED) revert NotChallenged();
        Challenge memory ch = challenges[tokenId];
        if (block.number <= ch.openedAt + resolutionWindow) revert ChallengeStillOpen();
        challengeRound[tokenId]++;
        delete challenges[tokenId];
        r.status = Status.ACTIVE;
        credits[ch.challenger] += challengeStake;
        emit ChallengeExpired(tokenId);
    }

    function withdraw() external {
        uint256 amount = credits[msg.sender];
        if (amount == 0) revert NothingToWithdraw();
        credits[msg.sender] = 0;
        (bool ok, ) = payable(msg.sender).call{value: amount}("");
        if (!ok) revert TransferFailed();
    }

    // --------------------------------------------------------------- key loss
    function rebind(uint256 tokenId, address newOwner, uint64 deadline, bytes[] calldata sigs) external {
        address from = _requireOwned(tokenId);
        if (newOwner == address(0)) revert ZeroAddress();
        if (block.timestamp > deadline) revert AttestationExpired();
        uint256 nonce = rebindNonce[tokenId]++;
        _requireQuorum(_hashTypedDataV4(keccak256(abi.encode(
            REBIND_TYPEHASH, tokenId, newOwner, nonce, deadline))), sigs);
        _rebinding = true;
        _update(newOwner, tokenId, address(0));
        _rebinding = false;
        emit Rebound(tokenId, from, newOwner);
    }

    // ----------------------------------------------------------- verification
    /// @notice Leaf hash of a file:
    ///         SHA-256(0x00 || uint16(len(path)) || path || uint64(size) || SHA-256(file)).
    function fileLeaf(string calldata path, uint64 size, bytes32 fileDigest) public pure returns (bytes32) {
        bytes memory p = bytes(path);
        require(p.length <= type(uint16).max, "path");
        return sha256(abi.encodePacked(bytes1(0x00), uint16(p.length), p, size, fileDigest));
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

    /// @notice True iff the file (`path`, `size`, `fileDigest`) is part of the ACTIVE project `tokenId`.
    function verifyFile(uint256 tokenId, string calldata path, uint64 size, bytes32 fileDigest, uint256 index,
                        bytes32[] calldata proof) external view returns (bool)
    {
        Registration storage r = registrations[tokenId];
        if (r.status != Status.ACTIVE) return false;
        return verifyInclusion(fileLeaf(path, size, fileDigest), index, r.treeSize, proof, r.root);
    }

    // --------------------------------------------------------------- ERC-721
    function tokenURI(uint256 tokenId) public view override returns (string memory) {
        _requireOwned(tokenId);
        return metadataOf[tokenId];
    }

    function locked(uint256 tokenId) external view returns (bool) {
        _requireOwned(tokenId);
        return true;
    }

    function supportsInterface(bytes4 interfaceId) public view override returns (bool) {
        return interfaceId == type(IERC5192).interfaceId || super.supportsInterface(interfaceId);
    }

    /// @dev Soulbound: only mint, burn and committee-approved re-binding move tokens.
    function _update(address to, uint256 tokenId, address auth) internal override returns (address) {
        address from = _ownerOf(tokenId);
        if (from != address(0) && to != address(0) && !_rebinding) revert Soulbound();
        return super._update(to, tokenId, auth);
    }

    // -------------------------------------------------------------- internals
    function _setVerifier(address v, bool enabled) private {
        if (v == address(0)) revert ZeroAddress();
        if (isVerifier[v] == enabled) revert NoChange();
        isVerifier[v] = enabled;
        if (enabled) verifierCount++;
        else verifierCount--;
        emit VerifierSet(v, enabled);
    }

    /// @dev t <= m, and 3t > 2m so that two quorums intersect in more than m/3 verifiers.
    function _checkQuorumRule() private view {
        uint256 t = threshold;
        uint256 m = verifierCount;
        if (t > m || 3 * t <= 2 * m) revert QuorumRule();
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
}
