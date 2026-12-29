# Certora Prover false negative: revert data modelled as zeros or empty

> **Fixed in Certora Prover 8.22.0** (December 15, 2026), in commit [`7fcd0fdd`](https://github.com/Certora/CertoraProver/commit/7fcd0fdd), and credited in the [release notes](https://github.com/Certora/CertoraProver/releases/tag/8.22.0). The rest of this document describes the behaviour of version 8.20.3.

In specific code patterns, Certora Prover 8.20.3 models the revert data of a failed call as all zeros or as empty, while on the EVM the caller receives the real data. A rule that depends on the **content** of that revert data can then be reported as verified when it is violated, with no warning.

Affected patterns:

1. Revert data **written to allocated memory** (at the free memory pointer, for example by `abi.encodePacked` or `mstore(mload(0x40), ...)`) **before a branch** (`if`, `require`, `? :`), and read by a `REVERT` after it. The length is correct; the content is zeros (cause 1).
2. Revert data whose **encoding spans several basic blocks**: computed `string` messages, custom errors with `bytes` or `string` arguments, and forwarding another call's revert data with a length check. The data is empty (cause 2). No branch between the write and the revert is needed.

Not affected: literal messages (`require(ok, "BAD")`), value-only custom errors (`revert E(x)`), data written in the same basic block as the `REVERT`, and rules about *whether* a call reverts. Data written to the scratch area at address 0 before a branch is also modelled correctly (`Callee` mode 7); the reason is not identified, see cause 1.

This repository contains minimal reproductions with controls, the location of both causes in the prover source, and two small patches that confirm each cause on a local build. The patches are fix ideas, not proposed final fixes.

**Versions:** Certora Prover 8.20.3 (certora-cli 8.20.3 on the cloud, and a local build of the open-source repository at commit `4ef546d`, "26.10.26 Release 8.20.3"), solc 0.8.24 (`BranchProbe.conf` without the optimizer, `RevertData.conf` with `solc_optimize: 200`), OpenZeppelin Contracts 5.1.0 and 5.7.0 from npm. The confs call `solc` from `PATH`, which must be 0.8.24 (the contracts pin `pragma solidity 0.8.24`). The cloud prover and the unpatched local build give identical results on every rule below.

## Why this matters

A false negative gives false assurance: the report is green and nothing flags the missing executions.

The affected class of property is security-relevant. On June 1, 2026, the Zodiac Delay Modifier v1.1.0 was exploited against Gnosis Pay users for about $265K ([Verichains](https://blog.verichains.io/p/gnosis-pay-exploit-the-devs-discovered), [Ante incident report](https://docs.ante.org/june-2026-zodiac-delay-roles-module-exploit-incident-report)). Its ERC-1271 check ignored the `staticcall` success flag and compared only the first four bytes of the returned data with `0x1626ba7e`:

```solidity
(, bytes memory returnData) = signer.staticcall(abi.encodeWithSelector(IERC1271.isValidSignature.selector, hash, signature));
return bytes4(returnData) == 0x1626ba7e;   // success flag ignored
```

The attacker's signer contract always reverted with data starting with `0x1626ba7e`, which the check accepted as a valid signature.

This issue was found while verifying that pattern. The rule "a queued transaction implies the signer approved the hash" was reported verified against a signer mock that reverts with prover-chosen data using the shape of `Callee` mode 0 below. A Foundry test of the same mock (not included in this repository) shows the rule is violated on the EVM.

## The failing experiment

`Callee` is a stand-in for the attacker's signer: it always reverts with data taken from its storage, which the prover may choose freely. The test asks whether a caller that ignores the success flag can receive that data. On the EVM it always can, so if the prover says it cannot, the prover has lost the revert data and would wrongly verify a contract exposed to the Zodiac attack. Its storage variable `mode` (0-7) selects how the data is written before the revert. The modes are used to find which code shape triggers the bug.

The smallest reproduction is `Callee` mode 0 in `src/BranchProbe.sol`, which has the shape of the original signer mock, and `Caller.probe()`, which mirrors the Zodiac check:

```solidity
// Callee.f(), mode 0 (lines 12-16): revertWord and revertLength are storage, so the prover may choose them
bytes memory reason = abi.encodePacked(revertWord);    // 1. write the revert data to allocated memory
uint256 len = revertLength > 32 ? 32 : revertLength;   // 2. branch
assembly { revert(add(reason, 32), len) }              // 3. revert with that data

// Caller.probe() (line 62): low-level call, success flag ignored
(ok, rd) = address(c).staticcall(abi.encodeWithSelector(Callee.f.selector));
magic = bytes4(rd) == 0x1626ba7e;
```

The rule `m0_magic_observable` in `certora/specs/BranchProbe.spec` asks whether the call can fail with data that starts with the magic value:

```cvl
rule m0_magic_observable(env e) {
    require callee.mode() == 0;
    bool ok; uint256 n; bool mg;
    ok, n, mg = probe(e);
    satisfy !ok && mg;
}
```

- **EVM:** reachable. Set `revertWord = 0x1626ba7e…` and `revertLength >= 4`.
- **Prover:** reported unsatisfiable. This is the false negative: the caller is modelled as receiving zeros.
- **Same mode, `m0_length_correct`:** passes, so the length is modelled correctly and only the content is lost.

Moving the write after the branch (mode 4), or removing the branch (mode 1), makes the rule satisfiable. The same kind of failure appears in ordinary Solidity, such as a computed `require` message or OpenZeppelin 5.1.0 `Address.functionCall`. Those cases are in suite 2 below.

## Repository contents

| Path | Content |
|---|---|
| `src/BranchProbe.sol`, `certora/specs/BranchProbe.spec` | Minimal callee with 8 modes isolating cause 1, and a caller that reads the revert data |
| `src/Targets.sol`, `certora/specs/RevertData.spec` | Plain-Solidity patterns for both causes, with controls |
| `certora/confs/BranchProbe.conf`, `certora/confs/RevertData.conf` | Configurations used for the results below |
| `certora/confs/*_no*.conf` | Attempts to disable the two passes with `-disabledTransformations`; no effect observed on the cloud, not used as evidence |
| `fix.patch` | Both fix ideas combined, against commit `4ef546d`, used to confirm the causes |
| `fix-recommendations/` | Each fix idea as a separate patch, rationale, alternatives, regression-test and workaround suggestions |
| `scripts/run_local.sh` | Runs a configuration against a locally built prover jar |

## How the tests work

Every test follows the same idea. A contract reverts with data taken from its own storage, so the prover may choose any value for it. A caller makes a low-level call, ignores the success flag (as the Zodiac check did), and reads the revert data. On the EVM the caller always receives the stored value. If the prover says the caller can never receive it, the prover has lost the revert data.

There are two test suites.

### Suite 1: `BranchProbe`, isolates cause 1

`src/BranchProbe.sol` contains two contracts:

- `Callee.f()` (line 11) always reverts with the 32-byte storage word `revertWord`. The storage variable `mode` selects one of eight ways to write that word to memory and revert with it. The modes differ in one thing at a time, so comparing them shows what triggers the bug.
- `Caller.probe()` (line 62) calls `Callee.f()` with `staticcall`, ignores the success flag, and returns whether the call failed, the revert-data length, and whether the data starts with the ERC-1271 magic value `0x1626ba7e`. It mirrors the Zodiac check.

| Mode | Lines | Where the word is written | Branch between write and `REVERT`? | Revert size | Result |
|---|---|---|---|---|---|
| 0 | 12-16 | allocated memory (`abi.encodePacked`) | yes (`? :`) | symbolic | **FAIL**, the original mock's shape |
| 1 | 17-20 | allocated memory (`abi.encodePacked`) | no | 32 | OK |
| 2 | 21-25 | scratch area (address 0) | no, write and `REVERT` in one block | symbolic | OK |
| 3 | 26-30 | allocated memory (raw `mstore`) | no, write and `REVERT` in one block | symbolic | OK |
| 4 | 31-35 | allocated memory (`abi.encodePacked`) | no, the branch comes before the write | symbolic | OK |
| 5 | 36-42 | allocated memory (raw `mstore`) | yes (`? :`) | symbolic | **FAIL** |
| 6 | 43-47 | allocated memory (`abi.encodePacked`) | yes (unrelated `if`) | 32 | **FAIL** |
| 7 | 48-54 | scratch area (address 0) | yes (`? :`) | symbolic | OK, not explained (see cause 1) |

The spec `certora/specs/BranchProbe.spec` has two rules per mode:

- `m<N>_magic_observable` (`satisfy`): the call fails and the data starts with the magic value. On the EVM this is reachable by storing the magic value in `revertWord`. **FAIL here is the false negative.**
- `m<N>_length_correct` (`assert`): the revert-data length is the one the callee used. It passes in every mode, which shows the length is modelled correctly and only the content is lost.

### Suite 2: `RevertData`, real-world patterns for both causes

`src/Targets.sol` contains one contract per common way Solidity code produces or forwards revert data:

- **Forwarding another contract's revert.** `Inner.fail()` (line 8) reverts with the custom error `Code(word)`, where `word` is a storage value. `Forwarder51` (19) and `Forwarder57` (28) call it through OpenZeppelin `Address.functionCall`, versions 5.1.0 and 5.7.0, which re-throw the inner revert data. `ManualBubble` (72) and `CopyBubble` (84) re-throw it with hand-written code in two different shapes.
- **Reverting with own data.** `Requirer` (37), `Rejecter` (48), `RequirerInside` (101), `RequireLiteral` (113) and `ValueRejecter` (60) revert when the storage flag `allowed` is false. Each uses a different kind of message or error built from the storage word `tag`.
- **The caller.** `Observer` (122) calls each target and returns whether the call failed, the revert-data length, and the 32-byte word where the payload sits in the revert data. There is one `probe<Target>()` function per target (lines 144-181).

The spec `certora/specs/RevertData.spec` has two rules per target:

- `<target>_payload_observable` (`satisfy`): the call fails and the caller sees the stored value. On the EVM this is always reachable. **FAIL here is the false negative.**
- `<target>_payload_correct` (`assert`): whenever the call fails, the caller sees the stored value. On the EVM this always holds.

## Cause 1: the revert reads a memory partition that was never written

**In short.** To make solving faster, the prover splits memory into separate regions, one per memory object it can track. Code on the way to a revert is not analysed: all its memory accesses, and the `REVERT` itself, use one special region. Data written to allocated memory *before* that code, for example before an `if`, is stored in its object's region. The `REVERT` reads the special region, which holds only writes made inside that code, so it gets zeros instead of the data.

**Where in the prover** (paths under `src/main/kotlin/` at commit `4ef546d`):

- `analysis/pta/PointsToAnalysis.kt:866-867`: the points-to analysis returns no state for blocks in `revertBlocks`, i.e. it does not analyse them.
- `analysis/RevertBlockAnalysis.kt:38-50`: `revertBlocks` are blocks that contain a `RevertCmd`, blocks with a predecessor ending in `RevertCmd`, `ReturnCmd` or `ReturnSymCmd`, and blocks whose single successor contains a `RevertCmd`.
- `optimizer/OptimizeBasedOnPointsToAnalysis.kt`, `groupMemoryAccess`: the `RevertCmd` read (line 956) and memory accesses in `revertBlocks` (lines 1022, 1049) are all assigned to one synthetic points-to set, `revertSet` (line 927). Memory is then split into one bytemap per partition, and the `RevertCmd` base is rewritten to its partition (line 1440). `revertSet` is also passed to `processInternalCalls` (line 1226), where its partition serves as the unsplit memory for internal-function values (line 847); that use is not involved here.

**Effect:** a write performed before control reaches `revertBlocks` goes to the partition of its object. The `REVERT` reads the `revertSet` partition, which contains only writes made inside `revertBlocks` and is otherwise zero. In the pre-solver TAC of `Callee` mode 0, the returndata is `LongStore(..., tacMCANON0!!26, 0xa0, len)`, where `tacMCANON0!!26 := MapDefinition(_ -> 0x0)`, and the store of `revertWord` is absent.

**Reproductions** (suite 1 modes from the table above, plus one suite 2 target):

| Case | Pattern | `*_observable` |
|---|---|---|
| `Callee` mode 0 (`src/BranchProbe.sol:12-16`) | `abi.encodePacked(word)`, then `len = L > 32 ? 32 : L`, then `revert(add(reason, 32), len)` | FAIL (`m0_length_correct` passes) |
| `Callee` mode 5 (lines 36-42) | `mstore` at the free memory pointer, then the ternary, then `revert(p, len)` | FAIL |
| `Callee` mode 6 (lines 43-47) | `abi.encodePacked(word)`, then an unrelated `if`, then `revert(..., 32)` with a constant size | FAIL |
| `ManualBubble` (`src/Targets.sol:72`) | `(ok, rd) = inner.call(...)`, then `if (!ok) revert(add(rd, 32), mload(rd))` | FAIL |
| Controls: `Callee` modes 1-4 | no branch, branch before the write, write in the revert block | OK |
| `Callee` mode 7 (lines 48-54) | `mstore(0, word)` (scratch area), then the ternary, then `revert(0, len)` | OK, not explained |

Mode 6 shows the size is irrelevant; mode 4 shows a symbolic size alone is fine.

**Open point, mode 7.** Mode 7 has the same shape as mode 5 but writes to the scratch area at address 0 instead of allocated memory, and it is modelled correctly. In `groupMemoryAccess`, that write is assigned to a separate `scratchSlotSpace` set (line 1028) and the `REVERT` still reads `revertSet`, so the partitioning logic alone would predict the same failure. Another part of the pipeline preserves the data; we have not identified which. The rule above is therefore stated for allocated memory only.

## Cause 2: multi-block revert code is replaced by `revert(0, 0)`

**In short.** To save solver work, the prover replaces any stretch of code that can only end in a revert, and spans several basic blocks, with a plain `revert(0, 0)`. The revert data is discarded. Encoding a dynamic message or error, or re-throwing another call's revert data, usually spans several blocks.

**Where in the prover:**

- `optimizer/RevertStringsOptimizer.kt:39-91`: a block is consolidated if every sink reachable from it is a `BENIGN` revert, none of its predecessors has that property, it has successors, and it is not a root. Its incoming edges are redirected to a new block containing `revert(0, 0)` (line 81).
- `scene/ContractClass.kt:439`: the pass runs for every method unless equivalence checking is enabled. The comment there says it causes "spurious mismatches in revert reasons".

**Effect:** the revert data of any revert path that spans more than one block becomes empty (length 0). Solidity's encoding of dynamic revert data (copy loops, length checks) spans several blocks; literal messages and value-only custom errors are encoded in one block.

**Reproductions** (suite 2, `src/Targets.sol`; the number is the contract's line):

| Contract (line) | Pattern | `*_observable` |
|---|---|---|
| `Forwarder51` (19) | OpenZeppelin 5.1.0 `Address.functionCall`, whose `_revert` checks `returndata.length > 0` and then reverts with it | FAIL |
| `Requirer` (37) | `string memory reason = ...; require(allowed, reason);` | FAIL |
| `Rejecter` (48) | `bytes memory data = ...; if (!allowed) revert Rejected(data);` | FAIL |
| `RequirerInside` (101) | `if (!allowed) { revert(string(abi.encodePacked(tag))); }`: built inside the branch | FAIL |
| `Forwarder57` (28) | OpenZeppelin 5.7.0 `Address.functionCall`; the prover warns that pointer analysis and call resolution failed and summarizes the inner call | FAIL |
| Controls: `CopyBubble` (84), `RequireLiteral` (113), `ValueRejecter` (60) | `returndatacopy` in the revert block; literal message; value argument | OK |

`Forwarder51`, `Requirer`, `Rejecter` and `RequirerInside` are affected by both causes (see the results table).

## Fix ideas

These patches are minimal changes that confirm each cause: applying them makes every affected rule behave as on the EVM. They are ideas for a fix, not a proposal for how Certora should fix it.

Principle: revert data the prover does not track is made **unconstrained** instead of zero or empty. This over-approximates: it can add counterexamples, but it cannot remove executions. The cost is precision: rules about the exact revert data (`*_correct`) get counterexamples. A better fix for cause 1 is probably to have the points-to analysis track revert blocks, so the `REVERT` reads the real partition of its pointer, as `RETURN` already does. Alternatives are listed in [`fix-recommendations/README.md`](fix-recommendations/README.md).

- **Fix 1** (`optimizer/OptimizeBasedOnPointsToAnalysis.kt`, `groupMemoryAccess`, inserted after line 1344, the end of the `partitionAt` definition, before the comment at line 1346): if any access uses `revertSet`, add a `PartitionFence` for the `revertSet` partition on every edge from a block outside `revertBlocks` into one inside it. `MemoryPartition` turns each fence into a havoc of that partition. Writes inside `revertBlocks` remain precise. Patch: `fix-recommendations/fix1-revert-partition-havoc.patch`.
- **Fix 2** (`optimizer/RevertStringsOptimizer.kt`, replacing lines 80-82): the consolidated block havocs memory and a fresh size variable, then reverts with `revert(0, size)`. Patch: `fix-recommendations/fix2-consolidated-revert-havoc.patch`.

`fix.patch` contains both (+50 / -2 lines).

## Results

`*_observable` rules, local builds of commit `4ef546d`, unpatched and patched:

| Case | Unpatched | Fix 1 only | Fix 2 only | Both |
|---|---|---|---|---|
| `Callee` modes 0, 5, 6 | FAIL | OK | FAIL | OK |
| `ManualBubble` | FAIL | OK | FAIL | OK |
| `Forwarder51`, `Requirer`, `Rejecter`, `RequirerInside` | FAIL | FAIL | FAIL | OK |
| `Forwarder57` | FAIL | FAIL | OK | OK |
| All controls | OK | OK | OK | OK |

- With both patches, the `*_correct` rules of the affected cases return counterexamples instead of being verified. This is the precision cost of the havoc approach: the revert data is now unconstrained.
- `RevertData.conf` uses `loop_iter: 3` and `optimistic_loop: true` (needed for the OpenZeppelin 5.7.0 copy loop). `BranchProbe.conf` (cause 1 isolated) uses neither option. Without them, `Forwarder51`, `Requirer` and `Rejecter` fail the same way on the cloud, and `RequirerInside` fails the same way on the unpatched local build, with the `RequireLiteral` control satisfiable. `Forwarder57` was not rerun: its copy loop does not finish without these options. With the patches, every affected rule becomes satisfiable under the same options. Loop handling therefore does not explain the failures.
- Prover unit tests run with both fixes: `analysis.PointsToTest*` and `optimizer.*` pass (21 tests). `analysis.icfg.BasicCallResolutionTest` fails 83/83 identically with and without the fix because its Solidity fixtures are not available in the test environment. The full test suite was not run.

## Reproduce

Cloud (requires `CERTORAKEY`, and solc 0.8.24 on `PATH` as `solc`):

```bash
npm install
certoraRun certora/confs/BranchProbe.conf
certoraRun certora/confs/RevertData.conf
```

Local build, unpatched or patched (requires JDK 19+, Python 3, and solc 0.8.24, z3 and cvc5 on `PATH`). The commands can be run from any directory:

```bash
(cd /path/to/this/repo && npm install)
git clone https://github.com/Certora/CertoraProver && cd CertoraProver
git checkout 4ef546d
git apply /path/to/this/repo/fix.patch                     # omit for the unpatched baseline
export CERTORA=$HOME/certora-build && ./gradlew assemble
/path/to/this/repo/scripts/run_local.sh /path/to/this/repo/certora/confs/RevertData.conf "$CERTORA/emv.jar" /tmp/run
```
