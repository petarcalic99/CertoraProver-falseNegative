// For each mode m: is the magic prefix observable in the revert data (it is on the EVM),
// and is the revert-data length exactly the clamped length (or 32 for modes 1 and 6)?
using Callee as callee;
methods {
    function callee.mode() external returns (uint8) envfree;
    function callee.revertLength() external returns (uint8) envfree;
    function callee.revertWord() external returns (bytes32) envfree;
}

rule m0_magic_observable(env e) {
    require callee.mode() == 0;
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    satisfy !ok && mg;
}
rule m0_length_correct(env e) {
    require callee.mode() == 0;
    uint8 L = callee.revertLength();
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    assert !ok => n == (L > 32 ? 32 : to_mathint(L));
}

rule m1_magic_observable(env e) {
    require callee.mode() == 1;
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    satisfy !ok && mg;
}
rule m1_length_correct(env e) {
    require callee.mode() == 1;
    uint8 L = callee.revertLength();
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    assert !ok => n == 32;
}

rule m2_magic_observable(env e) {
    require callee.mode() == 2;
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    satisfy !ok && mg;
}
rule m2_length_correct(env e) {
    require callee.mode() == 2;
    uint8 L = callee.revertLength();
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    assert !ok => n == (L > 32 ? 32 : to_mathint(L));
}

rule m3_magic_observable(env e) {
    require callee.mode() == 3;
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    satisfy !ok && mg;
}
rule m3_length_correct(env e) {
    require callee.mode() == 3;
    uint8 L = callee.revertLength();
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    assert !ok => n == (L > 32 ? 32 : to_mathint(L));
}

rule m4_magic_observable(env e) {
    require callee.mode() == 4;
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    satisfy !ok && mg;
}
rule m4_length_correct(env e) {
    require callee.mode() == 4;
    uint8 L = callee.revertLength();
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    assert !ok => n == (L > 32 ? 32 : to_mathint(L));
}

rule m5_magic_observable(env e) {
    require callee.mode() == 5;
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    satisfy !ok && mg;
}
rule m5_length_correct(env e) {
    require callee.mode() == 5;
    uint8 L = callee.revertLength();
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    assert !ok => n == (L > 32 ? 32 : to_mathint(L));
}

rule m6_magic_observable(env e) {
    require callee.mode() == 6;
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    satisfy !ok && mg;
}
rule m6_length_correct(env e) {
    require callee.mode() == 6;
    uint8 L = callee.revertLength();
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    assert !ok => n == 32;
}

rule m7_magic_observable(env e) {
    require callee.mode() == 7;
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    satisfy !ok && mg;
}
rule m7_length_correct(env e) {
    require callee.mode() == 7;
    uint8 L = callee.revertLength();
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    assert !ok => n == (L > 32 ? 32 : to_mathint(L));
}
