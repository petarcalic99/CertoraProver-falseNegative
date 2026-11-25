// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Minimal callee: the prover chooses `mode`, `revertWord` and `revertLength`.
/// Every mode reverts with `revertWord` (clamped length for symbolic modes).
contract Callee {
    bytes32 public revertWord;
    uint8 public revertLength;
    uint8 public mode;

    function f() external view returns (bytes4) {
        if (mode == 0) {
            // write buffer, THEN branch (ternary), then revert with symbolic size
            bytes memory reason = abi.encodePacked(revertWord);
            uint256 len = revertLength > 32 ? 32 : revertLength;
            assembly { revert(add(reason, 32), len) }
        } else if (mode == 1) {
            // write buffer, no branch, constant size
            bytes memory reason = abi.encodePacked(revertWord);
            assembly { revert(add(reason, 32), 32) }
        } else if (mode == 2) {
            // scratch space, write and revert in the same block
            bytes32 w = revertWord;
            uint256 len = revertLength > 32 ? 32 : revertLength;
            assembly { mstore(0, w) revert(0, len) }
        } else if (mode == 3) {
            // free-pointer buffer, write and revert in the same block
            bytes32 w = revertWord;
            uint256 len = revertLength > 32 ? 32 : revertLength;
            assembly { let p := mload(0x40) mstore(p, w) revert(p, len) }
        } else if (mode == 4) {
            // branch FIRST, then write buffer, then revert
            uint256 len = revertLength > 32 ? 32 : revertLength;
            bytes memory reason = abi.encodePacked(revertWord);
            assembly { revert(add(reason, 32), len) }
        } else if (mode == 5) {
            // raw free-pointer write, THEN branch, then revert
            bytes32 w = revertWord;
            uint256 p;
            assembly { p := mload(0x40) mstore(p, w) mstore(0x40, add(p, 32)) }
            uint256 len = revertLength > 32 ? 32 : revertLength;
            assembly { revert(p, len) }
        } else if (mode == 6) {
            // write buffer, THEN unrelated branch, constant size
            bytes memory reason = abi.encodePacked(revertWord);
            uint8 l = revertLength;
            assembly { if eq(l, 7) { mstore(0x00, 1) } revert(add(reason, 32), 32) }
        } else {
            // scratch-space write, THEN branch, then revert
            bytes32 w = revertWord;
            assembly { mstore(0, w) }
            uint256 len = revertLength > 32 ? 32 : revertLength;
            assembly { revert(0, len) }
        }
    }
}

/// Caller: low-level call, success flag ignored, reads the revert data.
contract Caller {
    Callee public c;

    function probe() external view returns (bool ok, uint256 n, bool magic) {
        bytes memory rd;
        (ok, rd) = address(c).staticcall(abi.encodeWithSelector(Callee.f.selector));
        n = rd.length;
        magic = bytes4(rd) == 0x1626ba7e;
    }
}
