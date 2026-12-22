// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface IChallengeable {
    function challenge(uint256 tokenId, bytes32 evidence) external payable;
}

/// @notice Attack helper: opens a dispute but refuses every incoming transfer.
///         A registry that pushes refunds to the challenger can then never uphold it.
contract RejectingChallenger {
    function attack(IChallengeable reg, uint256 tokenId, bytes32 evidence) external payable {
        reg.challenge{value: msg.value}(tokenId, evidence);
    }
}
