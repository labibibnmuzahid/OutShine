// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {OutShineRegistry} from "../OutShineRegistry.sol";

/// @notice Test helper: commits and reveals atomically in one transaction,
///         i.e. in the same block, which the registry must refuse.
contract SameBlockReveal {
    function run(OutShineRegistry reg, bytes32 c, OutShineRegistry.RevealArgs calldata a, bytes[] calldata sigs)
        external
    {
        reg.commit(c);
        reg.reveal(a, sigs);
    }
}
