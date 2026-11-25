# Certora Prover false negative: lost revert data

Certora Prover 8.20.3 models revert data that a caller can observe on the EVM as all zeros or as empty. Any rule that depends on what a failed call returns can therefore be reported as **verified when it is violated**, with no warning. This repository proves it with small contracts and specs, locates the two causes in the prover source, and provides a tested prototype fix.

Checked on certora-cli 8.20.3 (cloud) and on a local build of Certora Prover 8.20.3, with solc 0.8.24. The cloud prover and the unpatched local build give identical results.

## What is in this repository

- **Proofs of concept** (`src/`, `certora/`): contracts that revert with data the prover is free to choose, a caller that reads that data, and rules asking whether the caller can see it. On the EVM it always can.
- **The fix** (`fix.patch`): a patch to the Certora Prover source that removes both causes.
- **Fix recommendations** (`fix-recommendations/`): the proposals explained in detail, one patch per cause, alternatives, regression-test ideas, and workarounds for spec writers.
- **Tooling** (`scripts/run_local.sh`, `certora/confs/`): run the PoCs on the Certora cloud or on a locally built prover, with or without the fix.

## The bug

There are two independent causes. Both are optimizations that, when they do not track the revert data, replace it with zero or empty data instead of treating it as unknown. Common Solidity patterns hit both at once.

### Cause 1: revert code reads a memory region nobody wrote

**In the prover** (paths under `src/main/kotlin/` of Certora Prover 8.20.3):

- `analysis/pta/PointsToAnalysis.kt:866`: the pointer analysis skips "revert blocks" entirely.
- `analysis/RevertBlockAnalysis.kt:38-50`: "revert blocks" means only the `REVERT` block and the blocks directly in front of it.
- `optimizer/OptimizeBasedOnPointsToAnalysis.kt`, `groupMemoryAccess`: every memory access in revert blocks, and the `REVERT` read itself, is put in one synthetic region `revertSet` (line 927; uses at 956, 1022, 1049, 1440). Memory is then split into separate maps per region.

**Effect:** data written before a branch (`if`, `require`, `? :`) lands in another region, so the `REVERT` reads the revert region's initial all-zero contents. The revert length stays correct; the content is zeros.

**In our files:**

- `src/BranchProbe.sol`, contract `Callee`: mode 0 (line 16) writes the buffer, branches on the length, then reverts. Modes 5 and 6 vary this; modes 1-4 and 7 are controls.
- `certora/specs/BranchProbe.spec`: `m0_magic_observable` fails (the caller can never see the magic value), while `m0_length_correct` passes.
- `src/Targets.sol`, contract `ManualBubble` (line 72): plain error forwarding, `if (!ok) revert(add(rd, 32), mload(rd))`. Rule `manualBubble_payload_observable` in `certora/specs/RevertData.spec` fails.

### Cause 2: multi-block revert code is replaced by `revert(0, 0)`

**In the prover:**

- `optimizer/RevertStringsOptimizer.kt:66-91`: any code region that can only end in a revert and spans several blocks is replaced by one block doing `revert(0, 0)` (line 81).
- `scene/ContractClass.kt:439`: the pass is always on except in equivalence checking, where the code comments that it causes "spurious mismatches in revert reasons".

**Effect:** the revert data becomes empty (length 0). Dynamic error data is affected, because the compiler's encoding code spans several blocks: computed strings, `bytes` arguments, and error forwarding with a length check. Literal messages and value-only errors compile to one block and are safe.

**In our files** (`src/Targets.sol`, rules in `certora/specs/RevertData.spec`):

| Contract (line) | Pattern | Failing rule |
|---|---|---|
| `Forwarder51` (19) | OpenZeppelin 5.1.0 `Address.functionCall` error forwarding | `f51_payload_observable` |
| `Requirer` (37) | `require(allowed, reason)` with `reason` built before | `require_payload_observable` |
| `Rejecter` (48) | `revert Rejected(data)` with `bytes data` built before | `reject_payload_observable` |
| `RequirerInside` (101) | message built inside the `if`, then `revert(string)` | `requireInside_payload_observable` |

Controls that pass: `CopyBubble` (84), `RequireLiteral` (113), `ValueRejecter` (60). `Observer` (122) is the caller; each `probe*` function returns `(ok, length, payload word)`.

## The fixes

Principle: when the prover does not know the revert data, it must treat it as **"could be anything"**, never as zero or empty. That is sound: it can add counterexamples, but it can never hide a real execution.

**Fix 1: reset the revert region on entry** (`optimizer/OptimizeBasedOnPointsToAnalysis.kt`, `groupMemoryAccess`, inserted before line 1347). When the synthetic revert region is used, a havoc (reset to arbitrary contents) is placed on every edge that enters the revert blocks. Writes inside the revert code stay exact; data written before it becomes unknown instead of zero. This reuses the prover's existing "partition fence" mechanism. In this repo: `fix-recommendations/fix1-revert-partition-havoc.patch`.

**Fix 2: consolidated reverts carry arbitrary data** (`optimizer/RevertStringsOptimizer.kt`, replacing line 81). The optimization is kept, but the replacement block reverts with arbitrary memory and an arbitrary length instead of `revert(0, 0)`. In this repo: `fix-recommendations/fix2-consolidated-revert-havoc.patch`.

Both fixes together are `fix.patch` (about 50 lines). Details, code snippets and alternatives are in [`fix-recommendations/README.md`](fix-recommendations/README.md).

### Results

`*_observable` rules ask "can the caller see the real revert payload?", which is always true on the EVM. FAIL is the false negative. All columns are local builds of 8.20.3.

| Case | Unpatched | Fix 1 only | Fix 2 only | Both |
|---|---|---|---|---|
| `Callee` modes 0, 5, 6: write, branch, revert | FAIL | OK | FAIL | OK |
| `Callee` modes 1-4, 7 (controls) | OK | OK | OK | OK |
| `ManualBubble`: hand-written error forwarding | FAIL | OK | FAIL | OK |
| `Forwarder51`, `Requirer`, `Rejecter`, `RequirerInside` | FAIL | FAIL | FAIL | OK |
| `Forwarder57`: OZ 5.7.0, inner call unresolved by the prover | FAIL | FAIL | OK | OK |
| `CopyBubble`, `RequireLiteral`, `ValueRejecter` (controls) | OK | OK | OK | OK |

- Plain Solidity needs both fixes: cause 2 empties the data and cause 1 zeroes whatever the revert reads.
- With the fixes, the `*_correct` rules return counterexamples instead of being verified, because the revert data is now arbitrary. That is sound but less precise.
- The nearby prover unit tests (`analysis.PointsToTest*`, `optimizer.*`, 21 tests) pass with the fix. `analysis.icfg.BasicCallResolutionTest` fails 83/83 identically with and without it (its Solidity fixtures are missing in this environment). The full suite was not run.
- The `certora/confs/*_no*.conf` runs try to switch the two passes off with `-disabledTransformations`; on the cloud they changed nothing, so they are not used as evidence.

## Reproduce

On the Certora cloud (needs `CERTORAKEY`):

```bash
npm install
certoraRun certora/confs/BranchProbe.conf
certoraRun certora/confs/RevertData.conf
```

On a locally built prover, with or without the fix:

```bash
cd CertoraProver && git apply ../fix.patch          # skip for the unpatched baseline
export CERTORA=$HOME/certora-build && ./gradlew assemble   # needs JDK 19+, z3 and cvc5 on PATH
scripts/run_local.sh certora/confs/RevertData.conf $CERTORA/emv.jar /tmp/run-fixed
```
