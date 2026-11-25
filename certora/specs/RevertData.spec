// Each probe makes the Observer call a target that reverts, then returns
// (ok, revert-data length, the 32-byte payload word inside the revert data).
// On the EVM the payload word always equals the callee's storage value.

using Inner as inner;
using Requirer as req;
using Rejecter as rej;
using ValueRejecter as vrej;
using RequirerInside as reqIn;

methods {
    function inner.word() external returns (bytes32) envfree;
    function req.tag() external returns (bytes32) envfree;
    function req.allowed() external returns (bool) envfree;
    function rej.tag() external returns (bytes32) envfree;
    function rej.allowed() external returns (bool) envfree;
    function vrej.tag() external returns (bytes32) envfree;
    function vrej.allowed() external returns (bool) envfree;
    function reqIn.tag() external returns (bytes32) envfree;
}

// ---------- P1: OpenZeppelin 5.1.0 Address.functionCall bubbling (observed: BUG) ----------
rule f51_payload_correct(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeF51(e);
    assert !ok => w == inner.word(), "bubbled revert payload differs from callee's word";
}
rule f51_payload_observable(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeF51(e);
    satisfy !ok && inner.word() != to_bytes32(0) && w == inner.word();
}

// ---------- Forwarder57: OpenZeppelin 5.7.0 Address.functionCall (observed: BUG, cause 2; inner call unresolved) ----------
rule f57_payload_correct(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeF57(e);
    assert !ok => w == inner.word(), "bubbled revert payload differs from callee's word";
}
rule f57_payload_observable(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeF57(e);
    satisfy !ok && inner.word() != to_bytes32(0) && w == inner.word();
}

// ---------- P2: require(cond, message built before the branch) (observed: BUG) ----------
rule require_payload_correct(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeRequire(e);
    assert !ok => w == req.tag(), "require message differs from the built string";
}
rule require_payload_observable(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeRequire(e);
    satisfy !ok && req.tag() != to_bytes32(0) && w == req.tag();
}

// ---------- P3: custom error with a bytes argument built before the branch (observed: BUG) ----------
rule reject_payload_correct(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeReject(e);
    assert !ok => w == rej.tag(), "custom error bytes argument differs from the built data";
}
rule reject_payload_observable(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeReject(e);
    satisfy !ok && rej.tag() != to_bytes32(0) && w == rej.tag();
}

// ---------- Control: custom error with a value argument (observed: OK) ----------
rule valueReject_payload_correct(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeValueReject(e);
    assert !ok => w == vrej.tag(), "custom error value argument differs from storage";
}
rule valueReject_payload_observable(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeValueReject(e);
    satisfy !ok && vrej.tag() != to_bytes32(0) && w == vrej.tag();
}

// ---------- P1b: hand-written bubbling, buffer filled before `if (!ok)` (observed: BUG) ----------
rule manualBubble_payload_correct(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeManualBubble(e);
    assert !ok => w == inner.word(), "bubbled payload differs from callee's word";
}
rule manualBubble_payload_observable(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeManualBubble(e);
    satisfy !ok && inner.word() != to_bytes32(0) && w == inner.word();
}

// ---------- Control: returndatacopy right before revert (observed: OK) ----------
rule copyBubble_payload_correct(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeCopyBubble(e);
    assert !ok => w == inner.word(), "bubbled payload differs from callee's word";
}
rule copyBubble_payload_observable(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeCopyBubble(e);
    satisfy !ok && inner.word() != to_bytes32(0) && w == inner.word();
}

// ---------- P2b: message built inside the failing branch (separates the two mechanisms) ----------
rule requireInside_payload_correct(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeRequireInside(e);
    assert !ok => w == reqIn.tag(), "revert message differs from the built string";
}
rule requireInside_payload_observable(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeRequireInside(e);
    satisfy !ok && reqIn.tag() != to_bytes32(0) && w == reqIn.tag();
}

// ---------- P2c: literal require message "BAD" ----------
rule requireLiteral_payload_correct(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeRequireLiteral(e);
    assert !ok => w == to_bytes32(0x4241440000000000000000000000000000000000000000000000000000000000), "literal message differs from BAD";
}
rule requireLiteral_payload_observable(env e) {
    require e.msg.value == 0;
    bool ok; uint256 len; bytes32 w;
    ok, len, w = probeRequireLiteral(e);
    satisfy !ok && w == to_bytes32(0x4241440000000000000000000000000000000000000000000000000000000000);
}
