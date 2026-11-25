# Certora Prover false negative: lost revert data

Proofs of concept for a soundness bug in Certora Prover 8.20.3: revert data that a caller can observe on the EVM is modelled as zeros or as empty, so rules that depend on revert data can be falsely verified.

Verified on certora-cli 8.20.3 (cloud) and on a local build of Certora Prover 8.20.3, with solc 0.8.24. The cloud prover and the local baseline build give identical results.

## Two mechanisms

1. **Memory partitioning** (`optimizer/OptimizeBasedOnPointsToAnalysis.kt`, `groupMemoryAccess`): the REVERT and all memory accesses in "revert blocks" use one synthetic partition (`revertSet`). Data written before a branch lives in another partition, so the REVERT reads all-zero memory. Seen as correct length, zero content.
2. **Revert-strings consolidation** (`optimizer/RevertStringsOptimizer.kt`, always on outside equivalence checking): multi-block code that can only revert is replaced by `revert(0, 0)`. Seen as empty revert data.

## Layout

| Path | What |
|---|---|
| `src/BranchProbe.sol`, `certora/specs/BranchProbe.spec` | Minimal callee with 8 modes isolating "write, then branch, then REVERT" (mechanism 1) |
| `src/Targets.sol`, `certora/specs/RevertData.spec` | Plain-Solidity patterns: OZ 5.1.0 `Address.functionCall`, `require(cond, msg)`, custom error with a `bytes` argument, controls |
| `certora/confs/*.conf` | Cloud configs; `_no*` variants pass `-disabledTransformations` (no observed effect on the cloud, inconclusive) |
| `scripts/run_local.sh` | Run a conf against a locally built prover jar |
| `fix.patch` | Prototype fix against Certora Prover 8.20.3: havoc instead of zero/empty revert data |
| `fix-recommendations/` | Fix proposals explained, one patch per bug, alternatives, regression tests, spec workarounds |

## Results

`observable` rules ask "can the caller see the real revert payload?" (true on the EVM). FAIL means the prover says no, i.e. the false negative. Columns: baseline 8.20.3, fix 1 only, fix 2 only, both fixes (`fix.patch`), all local builds.

| Case | Baseline | Fix 1 only | Fix 2 only | Both |
|---|---|---|---|---|
| BranchProbe m0, m5, m6: write, branch, REVERT | FAIL | OK | FAIL | OK |
| BranchProbe m1-m4, m7: no branch, branch first, scratch space | OK | OK | OK | OK |
| Hand-written bubbling `if (!ok) revert(add(rd,32), mload(rd))` | FAIL | OK | FAIL | OK |
| OZ 5.1.0 `Address.functionCall` bubbling | FAIL | FAIL | FAIL | OK |
| `require(cond, msg)`, msg built before | FAIL | FAIL | FAIL | OK |
| `revert(string)`, msg built inside the `if` | FAIL | FAIL | FAIL | OK |
| `revert Rejected(bytes)`, data built before | FAIL | FAIL | FAIL | OK |
| OZ 5.7.0 `functionCall` (inner call unresolved, AUTO summary) | FAIL | FAIL | OK | OK |
| Controls: copy-then-revert, `require(cond, "BAD")`, `revert RejectedValue(bytes32)` | OK | OK | OK | OK |

- Plain Solidity needs both fixes: the revert-strings pass empties the data, and the partition pass zeroes whatever the REVERT reads.
- With the fixes, the matching `_correct` rules return counterexamples instead of being verified: the fix over-approximates (revert data becomes arbitrary), which is sound but can add spurious counterexamples for specs that check revert data.
- The `-disabledTransformations` cloud runs (`*_no*.conf`) changed nothing; the option did not appear to reach these passes, so they are not used as evidence.

## Fix (`fix.patch`)

1. `OptimizeBasedOnPointsToAnalysis.groupMemoryAccess`: when the synthetic revert partition is used, add a partition fence (havoc) on every edge entering the revert blocks.
2. `RevertStringsOptimizer`: the consolidated revert havocs memory and reverts with an unconstrained size instead of `revert(0, 0)`.

Regression check (local, patched): `analysis.PointsToTest*` and `optimizer.*` pass (21 tests). `analysis.icfg.BasicCallResolutionTest` fails 83/83 identically with and without the patch (its Solidity fixtures are not found in this environment), so it is not evidence either way. The full test suite was not run.

Build and run locally:

```bash
cd CertoraProver && git apply ../fix.patch
export CERTORA=$HOME/certora-build && ./gradlew assemble    # needs JDK 19+, z3 and cvc5 on PATH
scripts/run_local.sh certora/confs/RevertData.conf $CERTORA/emv.jar /tmp/run-fixed
```

## Reproduce

```bash
npm install
certoraRun certora/confs/BranchProbe.conf
certoraRun certora/confs/RevertData.conf
```
