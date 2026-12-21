// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @notice Baseline used only in experiments: the hash-only design of the
///         original white paper, where whoever first submits SHA-256(project)
///         becomes its owner.  It is vulnerable to mempool front-running.
contract NaiveRegistry {
    mapping(bytes32 => address) public ownerOf;
    event Registered(bytes32 indexed digest, address indexed owner);

    function register(bytes32 digest) external {
        require(ownerOf[digest] == address(0), "registered");
        ownerOf[digest] = msg.sender;
        emit Registered(digest, msg.sender);
    }
}
