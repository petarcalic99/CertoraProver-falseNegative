// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

import {Address as Address51} from "oz51/utils/Address.sol";
import {Address as Address57} from "oz57/utils/Address.sol";

/// Innermost contract: reverts with a custom error carrying a storage word the prover chooses.
contract Inner {
    bytes32 public word;
    error Code(bytes32 w);

    function fail() external view {
        revert Code(word);
    }
}

/// P1: forwards a call with OpenZeppelin 5.1.0 Address.functionCall, which bubbles the revert data
/// through `if (returndata.length > 0) { assembly { revert(add(32, returndata), mload(returndata)) } }`.
contract Forwarder51 {
    address public inner;

    function forward() external returns (bytes memory) {
        return Address51.functionCall(inner, abi.encodeCall(Inner.fail, ()));
    }
}

/// OpenZeppelin 5.7.0 bubbling (returndatacopy right before revert). Meant as a control, but affected by cause 2 (inner call unresolved).
contract Forwarder57 {
    address public inner;

    function forward() external returns (bytes memory) {
        return Address57.functionCall(inner, abi.encodeCall(Inner.fail, ()));
    }
}

/// P2: require with a message built before the branch (plain Solidity, no assembly).
contract Requirer {
    bytes32 public tag;
    bool public allowed;

    function check() external view {
        string memory reason = string(abi.encodePacked(tag));
        require(allowed, reason);
    }
}

/// P3: custom error with a `bytes` argument built before the branch (plain Solidity).
contract Rejecter {
    bytes32 public tag;
    bool public allowed;
    error Rejected(bytes data);

    function check() external view {
        bytes memory data = abi.encode(tag);
        if (!allowed) revert Rejected(data);
    }
}

/// Control for P2/P3: custom error with a value argument (encoding happens inside the revert block).
contract ValueRejecter {
    bytes32 public tag;
    bool public allowed;
    error RejectedValue(bytes32 tag);

    function check() external view {
        if (!allowed) revert RejectedValue(tag);
    }
}

/// P1b: hand-written bubbling, same shape as OZ 5.1.0 `_revert`: return data is copied into memory
/// by the call, then `if (!ok)` branches, then the REVERT reads that memory (observed: BUG).
contract ManualBubble {
    address public inner;

    function forward() external {
        (bool ok, bytes memory rd) = inner.call(abi.encodeCall(Inner.fail, ()));
        if (!ok) {
            assembly { revert(add(rd, 32), mload(rd)) }
        }
    }
}

/// Control for P1b: copy the return data right before the REVERT, in the same block (OZ 5.7.0 style).
contract CopyBubble {
    address public inner;

    function forward() external {
        (bool ok, ) = inner.call(abi.encodeCall(Inner.fail, ()));
        if (!ok) {
            assembly {
                let p := mload(0x40)
                returndatacopy(p, 0, returndatasize())
                revert(p, returndatasize())
            }
        }
    }
}

/// P2b: message built INSIDE the failing branch, then `revert(string)`.
/// Memory-region mechanism predicts OK; the revert-strings shortcut predicts BUG if the encoding spans several blocks.
contract RequirerInside {
    bytes32 public tag;
    bool public allowed;

    function check() external view {
        if (!allowed) {
            revert(string(abi.encodePacked(tag)));
        }
    }
}

/// P2c: literal require message ("BAD" is a constant, no memory built before the branch).
contract RequireLiteral {
    bool public allowed;

    function check() external view {
        require(allowed, "BAD");
    }
}

/// Observer: calls a target, ignores nothing, and exposes the raw revert data words.
contract Observer {
    Forwarder51 public f51;
    Forwarder57 public f57;
    Requirer public req;
    Rejecter public rej;
    ValueRejecter public vrej;
    ManualBubble public mb;
    CopyBubble public cb;
    RequirerInside public reqIn;
    RequireLiteral public reqLit;

    /// Returns success, revert-data length, and the 32-byte word starting at byte offset `at` of the data.
    function _probe(address t, bytes memory cd, uint256 at) internal returns (bool ok, uint256 len, bytes32 w) {
        bytes memory rd;
        (ok, rd) = t.call(cd);
        len = rd.length;
        if (len >= at + 32) {
            assembly { w := mload(add(add(rd, 32), at)) }
        }
    }

    // Code(bytes32): selector(4) | word(32) -> word at offset 4
    function probeF51() external returns (bool, uint256, bytes32) {
        return _probe(address(f51), abi.encodeCall(Forwarder51.forward, ()), 4);
    }

    function probeF57() external returns (bool, uint256, bytes32) {
        return _probe(address(f57), abi.encodeCall(Forwarder57.forward, ()), 4);
    }

    // Error(string): selector(4) | offset(32) | length(32) | data -> data at offset 68
    function probeRequire() external returns (bool, uint256, bytes32) {
        return _probe(address(req), abi.encodeCall(Requirer.check, ()), 68);
    }

    // Rejected(bytes): selector(4) | offset(32) | length(32) | data -> data at offset 68
    function probeReject() external returns (bool, uint256, bytes32) {
        return _probe(address(rej), abi.encodeCall(Rejecter.check, ()), 68);
    }

    // RejectedValue(bytes32): selector(4) | tag(32) -> tag at offset 4
    function probeValueReject() external returns (bool, uint256, bytes32) {
        return _probe(address(vrej), abi.encodeCall(ValueRejecter.check, ()), 4);
    }

    function probeManualBubble() external returns (bool, uint256, bytes32) {
        return _probe(address(mb), abi.encodeCall(ManualBubble.forward, ()), 4);
    }

    function probeCopyBubble() external returns (bool, uint256, bytes32) {
        return _probe(address(cb), abi.encodeCall(CopyBubble.forward, ()), 4);
    }

    function probeRequireInside() external returns (bool, uint256, bytes32) {
        return _probe(address(reqIn), abi.encodeCall(RequirerInside.check, ()), 68);
    }

    function probeRequireLiteral() external returns (bool, uint256, bytes32) {
        return _probe(address(reqLit), abi.encodeCall(RequireLiteral.check, ()), 68);
    }
}
