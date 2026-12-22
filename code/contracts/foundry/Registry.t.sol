// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {OutShineRegistry} from "../OutShineRegistry.sol";

/// @dev Performs random sequences of honest and hostile actions against one registry.
contract Handler is Test {
    OutShineRegistry public reg;
    uint256[] public keys;                 // committee keys, sorted by address
    address[] public users;
    bytes32[] public roots;
    uint256[] public ids;
    uint256 public hostileSuccesses;       // must stay zero
    uint256 public wrongRefusals;          // must stay zero: a legitimate reveal was rejected
    uint256 public registrations;
    uint256 public revocations;
    uint256 public hostileAttempts;

    struct Job { bytes32 root; bytes32 sketch; bytes32 meta; bytes32 salt; address who; uint64 at; bool used; }
    Job[] public jobs;
    // last accepted reveal, kept for replay attempts
    OutShineRegistry.RevealArgs internal lastArgs;
    bytes[] internal lastSigs;
    address internal lastWho;
    // last used committee decisions, kept for replay attempts
    struct Decision { uint256 id; bool upheld; address to; uint64 deadline; bytes[] sigs; }
    Decision internal lastResolution;
    Decision internal lastRebind;
    mapping(uint256 => uint256) public openedAt;

    constructor(OutShineRegistry r, uint256[] memory k) {
        reg = r;
        keys = k;
        for (uint256 i = 1; i <= 5; i++) { users.push(address(uint160(0xBEEF00 + i))); vm.deal(users[i - 1], 100 ether); }
    }

    function _sigs(bytes32 digest, uint256 n) internal view returns (bytes[] memory s) {
        s = new bytes[](n);
        for (uint256 i = 0; i < n; i++) { (uint8 v, bytes32 a, bytes32 b) = vm.sign(keys[i], digest); s[i] = abi.encodePacked(a, b, v); }
    }

    function _typed(bytes32 h) internal view returns (bytes32) {
        (, string memory name, string memory version, uint256 chainId, address c,,) = reg.eip712Domain();
        bytes32 ds = keccak256(abi.encode(
            keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"),
            keccak256(bytes(name)), keccak256(bytes(version)), chainId, c));
        return keccak256(abi.encodePacked("\x19\x01", ds, h));
    }

    function _attest(bytes32 c, uint8 verdict, uint256 parent, uint64 snap, uint256 n) internal view returns (bytes[] memory) {
        return _sigs(_typed(keccak256(abi.encode(reg.ATTESTATION_TYPEHASH(), c, verdict, parent, uint32(3), snap, reg.oracleConfig()))), n);
    }

    function commit(uint256 seed, uint8 u, bool reuseRoot) external {
        Job memory j;
        j.root = reuseRoot && roots.length > 0 ? roots[seed % roots.length] : keccak256(abi.encode("root", seed, jobs.length));
        j.sketch = keccak256(abi.encode("sketch", seed)); j.meta = keccak256(abi.encode("meta", seed)); j.salt = keccak256(abi.encode("salt", seed, jobs.length));
        j.who = users[u % users.length]; j.at = uint64(block.number);
        bytes32 c = reg.commitmentOf(j.root, j.sketch, j.meta, j.who, j.salt);
        vm.prank(j.who);
        reg.commit(c);
        jobs.push(j);
    }

    function _args(Job memory j, uint8 verdict, uint256 parent, uint64 snap) internal pure returns (OutShineRegistry.RevealArgs memory) {
        return OutShineRegistry.RevealArgs(j.root, j.sketch, j.meta, j.salt, 3, OutShineRegistry.Verdict(verdict), parent, snap, "ipfs://x");
    }

    /// honest reveal: succeeds iff the window has passed and the root is free
    function reveal(uint256 k, uint64 snapSeed) external {
        if (jobs.length == 0) return;
        k %= jobs.length;
        Job memory j = jobs[k];
        uint64 snap = uint64(bound(snapSeed, j.at, block.number));
        bytes32 c = reg.commitmentOf(j.root, j.sketch, j.meta, j.who, j.salt);
        OutShineRegistry.RevealArgs memory a = _args(j, 1, 0, snap);
        bytes[] memory s = _attest(c, 1, 0, snap, reg.threshold());
        bool allowed = !j.used && snap >= j.at + reg.contestWindow() && snap < block.number
            && block.number <= snap + reg.attestationValidity() && reg.tokenOfRoot(j.root) == 0;
        vm.prank(j.who);
        try reg.reveal(a, s) returns (uint256 id) {
            if (!allowed) hostileSuccesses++;
            jobs[k].used = true; roots.push(j.root); ids.push(id); registrations++;
            lastArgs = a; lastWho = j.who; delete lastSigs;
            for (uint256 i = 0; i < s.length; i++) lastSigs.push(s[i]);
        } catch { if (allowed) wrongRefusals++; }
    }

    /// hostile reveals: someone else's reveal, too few, repeated or outsiders' signatures, or a replay of the last accepted one
    function attack(uint256 k, uint8 mode, uint8 u) external {
        if (jobs.length == 0) return;
        hostileAttempts++;
        Job memory j = jobs[k % jobs.length];
        address mallory = users[u % users.length];
        uint64 snap = uint64(block.number) - 1;
        bytes32 c = reg.commitmentOf(j.root, j.sketch, j.meta, j.who, j.salt);
        if (mode % 5 == 0 && mallory != j.who) {
            bytes[] memory s = _attest(c, 1, 0, snap, reg.threshold());
            vm.prank(mallory);
            try reg.reveal(_args(j, 1, 0, snap), s) { hostileSuccesses++; } catch {}
        } else if (mode % 5 >= 1 && mode % 5 <= 3) {
            uint256 t = reg.threshold();
            bytes[] memory s = _attest(c, 1, 0, snap, t - 1);
            if (mode % 5 >= 2) {
                bytes[] memory more = new bytes[](t + 3);
                for (uint256 i = 0; i < more.length; i++) more[i] = i < t - 1 ? s[i] : s[t - 2];      // one member signs repeatedly
                if (mode % 5 == 3) {
                    bytes32 d = _typed(keccak256(abi.encode(reg.ATTESTATION_TYPEHASH(), c, uint8(1), uint256(0), uint32(3), snap, reg.oracleConfig())));
                    uint256 k0 = outsider();                                                         // a key above all members' addresses
                    (uint8 v, bytes32 a, bytes32 b) = vm.sign(k0, d);
                    for (uint256 i = t - 1; i < more.length; i++) more[i] = abi.encodePacked(a, b, v);
                }
                s = more;
            }
            vm.prank(j.who);
            try reg.reveal(_args(j, 1, 0, snap), s) { hostileSuccesses++; } catch {}
        } else if (lastSigs.length > 0) {
            _replayLast();
        }
    }

    /// Revokes the registration made last through a proper dispute and then replays its reveal.
    function revokeAndReplay(uint8 u) external {
        uint256 id = lastSigs.length == 0 ? 0 : reg.tokenOfRoot(lastArgs.root);
        if (id == 0) return;
        _dispute(id, users[u % users.length]);
        uint64 dl = uint64(block.timestamp + 1 days);
        reg.resolve(id, true, dl, _resolution(id, true, dl));
        revocations++;
        _replayLast();
    }

    function _dispute(uint256 id, address who) internal {
        (,,,,,,, OutShineRegistry.Status st,) = reg.registrations(id);
        uint256 stake = reg.challengeStake();
        if (st != OutShineRegistry.Status.ACTIVE) return;
        vm.prank(who);
        reg.challenge{value: stake}(id, keccak256("evidence"));
        openedAt[id] = block.number;
    }

    function _resolution(uint256 id, bool upheld, uint64 dl) internal view returns (bytes[] memory) {
        bytes32 h = keccak256(abi.encode(reg.RESOLUTION_TYPEHASH(), id, upheld, keccak256("evidence"), reg.challengeRound(id), dl));
        return _sigs(_typed(h), reg.threshold());
    }

    function _replayLast() internal {
        hostileAttempts++;
        bytes32 c = reg.commitmentOf(lastArgs.root, lastArgs.sketchDigest, lastArgs.metaHash, lastWho, lastArgs.salt);
        vm.prank(lastWho);
        try reg.commit(c) { hostileSuccesses++; } catch {}
        vm.prank(lastWho);
        try reg.reveal(lastArgs, lastSigs) { hostileSuccesses++; } catch {}
    }

    /// A key that is not on the committee and whose address sorts after the first t - 1 members.
    function outsider() internal view returns (uint256 k) {
        address last = vm.addr(keys[reg.threshold() - 2]);
        for (k = 1; vm.addr(k) <= last; k++) {}
    }

    function challenge(uint256 k, uint8 u) external {
        if (ids.length == 0) return;
        uint256 stake = reg.challengeStake();
        vm.prank(users[u % users.length]);
        reg.challenge{value: stake}(ids[k % ids.length], keccak256("evidence"));
        openedAt[ids[k % ids.length]] = block.number;
    }

    function resolve(uint256 k, bool upheld) external {
        if (ids.length == 0) return;
        uint256 id = ids[k % ids.length];
        uint64 dl = uint64(block.timestamp + 1 days);
        bytes[] memory s = _resolution(id, upheld, dl);
        reg.resolve(id, upheld, dl, s);
        if (upheld) revocations++;
        _keep(lastResolution, id, upheld, address(0), dl, s);
    }

    function _keep(Decision storage x, uint256 id, bool upheld, address to, uint64 dl, bytes[] memory s) internal {
        x.id = id; x.upheld = upheld; x.to = to; x.deadline = dl;
        delete x.sigs;
        for (uint256 i = 0; i < s.length; i++) x.sigs.push(s[i]);
    }

    /// Replays the signatures of the last resolution or re-binding, also against a newly opened dispute.
    function replay(bool rebindInstead, uint8 u) external {
        hostileAttempts++;
        if (rebindInstead && lastRebind.sigs.length > 0) {
            Decision memory x = lastRebind;
            try reg.rebind(x.id, x.to, x.deadline, x.sigs) { hostileSuccesses++; } catch {}
        } else if (!rebindInstead && lastResolution.sigs.length > 0) {
            Decision memory x = lastResolution;
            uint256 stake = reg.challengeStake();
            vm.prank(users[u % users.length]);
            try reg.challenge{value: stake}(x.id, keccak256("evidence")) { openedAt[x.id] = block.number; } catch {}
            try reg.resolve(x.id, x.upheld, x.deadline, x.sigs) { hostileSuccesses++; } catch {}
        }
    }

    function wrongStake(uint256 k, uint8 u, uint8 off) external {
        if (ids.length == 0) return;
        hostileAttempts++;
        uint256 stake = reg.challengeStake();
        vm.prank(users[u % users.length]);
        try reg.challenge{value: off % 2 == 0 ? stake + 1 + off : stake - 1 - off}(ids[k % ids.length], keccak256("evidence")) { hostileSuccesses++; } catch {}
    }

    function expire(uint256 k) external {
        if (ids.length == 0) return;
        uint256 id = ids[k % ids.length];
        reg.expireChallenge(id);
        if (block.number <= openedAt[id] + reg.resolutionWindow()) hostileSuccesses++;
    }

    function withdraw(uint8 u) external {
        address who = users[u % users.length];
        vm.prank(who);
        reg.withdraw();
        vm.prank(who);
        try reg.withdraw() { hostileSuccesses++; } catch {}
    }
    function roll(uint8 n) external { vm.roll(block.number + 1 + n % 40); vm.warp(block.timestamp + 12); }

    function rebind(uint256 k, uint8 u) external {
        if (ids.length == 0) return;
        uint256 id = ids[k % ids.length];
        uint64 dl = uint64(block.timestamp + 1 days);
        address to = users[u % users.length];
        bytes32 d = _typed(keccak256(abi.encode(reg.REBIND_TYPEHASH(), id, to, reg.rebindNonce(id), dl)));
        bytes[] memory s = _sigs(d, reg.threshold());
        reg.rebind(id, to, dl, s);
        _keep(lastRebind, id, false, to, dl, s);
    }

    function transfer(uint256 k, uint8 u) external {
        if (ids.length == 0) return;
        uint256 id = ids[k % ids.length];
        address from = reg.ownerOf(id);
        vm.prank(from);
        try reg.transferFrom(from, users[u % users.length], id) { hostileSuccesses++; } catch {}
    }

    function setThreshold(uint8 t) external {
        address g = reg.governance();
        vm.prank(g);
        reg.setThreshold(t % 9);
    }
    function nIds() external view returns (uint256) { return ids.length; }
    function nUsers() external view returns (uint256) { return users.length; }
}

contract RegistryInvariants is Test {
    OutShineRegistry reg;
    Handler h;
    address gov = address(0xA11CE);

    function setUp() public {
        uint256[] memory k = new uint256[](7);
        address[] memory a = new address[](7);
        for (uint256 i = 0; i < 7; i++) { k[i] = uint256(keccak256(abi.encode("verifier", i))) >> 1; a[i] = vm.addr(k[i]); }
        for (uint256 i = 0; i < 7; i++) for (uint256 j = i + 1; j < 7; j++) if (a[j] < a[i]) { (a[i], a[j]) = (a[j], a[i]); (k[i], k[j]) = (k[j], k[i]); }
        vm.prank(gov);
        reg = new OutShineRegistry(a, OutShineRegistry.Config(5, 10, 100, 60, 0.01 ether, keccak256("oracle")));
        h = new Handler(reg, k);
        targetContract(address(h));
    }

    function invariant_no_hostile_action_succeeds() public view {
        assertEq(h.hostileSuccesses(), 0);
        assertEq(h.wrongRefusals(), 0);
    }

    /// The random sequences must reach the interesting states, otherwise the other invariants prove little.
    function afterInvariant() public {
        emit log_named_uint("registrations", h.registrations());
        emit log_named_uint("revocations", h.revocations());
        emit log_named_uint("hostile attempts", h.hostileAttempts());
    }

    function invariant_quorum_rule() public view {
        uint256 t = reg.threshold(); uint256 m = reg.verifierCount();
        assertTrue(t <= m && 3 * t > 2 * m);
    }

    function invariant_records_are_consistent() public view {
        uint256 open;
        for (uint256 i = 0; i < h.nIds(); i++) {
            uint256 id = h.ids(i);
            (bytes32 root,, uint64 at, uint64 snap, uint64 done,,, OutShineRegistry.Status st,) = reg.registrations(id);
            assertTrue(snap >= at + reg.contestWindow() && done > snap, "contest window");
            if (st == OutShineRegistry.Status.REVOKED) {
                assertTrue(reg.tokenOfRoot(root) != id, "revoked root still points to its token");
                try reg.ownerOf(id) { revert("revoked token still exists"); } catch {}
            } else {
                assertEq(reg.tokenOfRoot(root), id, "one live token per root");
                assertTrue(reg.ownerOf(id) != address(0));
            }
            if (st == OutShineRegistry.Status.CHALLENGED) open++;
        }
        uint256 owed = open * reg.challengeStake() + reg.credits(gov);
        for (uint256 i = 0; i < h.nUsers(); i++) owed += reg.credits(h.users(i));
        assertEq(address(reg).balance, owed, "the contract holds exactly the open stakes and the credits");
    }

    /// Two quorums of a committee that obeys the rule share more than a third of its members.
    function testFuzz_quorum_intersection(uint8 m, uint8 t) public pure {
        vm.assume(t <= m && 3 * uint256(t) > 2 * uint256(m));
        uint256 f = (uint256(m) - 1) / 3;
        assertTrue(2 * uint256(t) > uint256(m) + f);
    }

    function testFuzz_leaf_binds_every_field(string calldata p, uint64 n, bytes32 d, uint64 n2, bytes32 d2) public view {
        vm.assume(bytes(p).length < 1000 && (n != n2 || d != d2));
        assertTrue(reg.fileLeaf(p, n, d) != reg.fileLeaf(p, n2, d2));
    }
}
