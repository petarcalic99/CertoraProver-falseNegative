# Certora Prover false negative: lost revert data

Proofs of concept for a soundness bug in Certora Prover 8.20.3: revert data that a caller can observe on the EVM is modelled as zeros or as empty, so rules that depend on revert data can be falsely verified.

Status: work in progress. Results below are from cloud runs on certora-cli 8.20.3 with solc 0.8.24; the local baseline vs patched comparison is still running.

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

## Results so far (cloud, default prover)

| Case | Payload correct | Payload observable | Expected on EVM |
|---|---|---|---|
| BranchProbe m0, m5, m6 (write, branch, REVERT) | length OK | no (bug) | yes |
| BranchProbe m1-m4, m7 (no branch, or branch first, or scratch space) | OK | yes | yes |
| OZ 5.1.0 `Address.functionCall` bubbling | violated, len 0 | no (bug) | yes |
| `require(cond, msg)`, msg built before | violated, len 0 | no (bug) | yes |
| `revert Rejected(bytes)`, data built before | violated, len 0 | no (bug) | yes |
| `revert RejectedValue(bytes32)` (control) | verified | yes | yes |
| OZ 5.7.0 (control) | inconclusive: inner call unresolved (AUTO summary) | | |

## Reproduce

```bash
npm install
certoraRun certora/confs/BranchProbe.conf
certoraRun certora/confs/RevertData.conf
```
