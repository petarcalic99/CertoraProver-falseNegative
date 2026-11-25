# Fix ideas

In specific patterns (revert data written to allocated memory before a branch, or revert data whose encoding spans several blocks), Certora Prover 8.20.3 models revert data that callers can observe as zeros or as empty. Two independent optimizations cause this, and each needs its own fix.

The patches below are **ideas, used to confirm each cause**, not proposed final fixes. They trade precision for soundness: rules that check exact revert content get counterexamples. The more precise alternatives under [Trade-offs and alternatives](#trade-offs-and-alternatives) may be preferable, especially tracking revert blocks in the points-to analysis for cause 1.

Both patches follow one principle: **when the prover does not know the revert data, it must treat it as "could be anything", never as "zero" or "empty".** Treating unknown data as zero hides real executions (unsound). Treating it as arbitrary can only add counterexamples (sound).

| | Fix 1 | Fix 2 |
|---|---|---|
| Bug | Revert reads a memory region nobody wrote, so it sees zeros | Multi-block revert code replaced by `revert(0, 0)`, so data is empty |
| File (under `src/main/kotlin/`) | `optimizer/OptimizeBasedOnPointsToAnalysis.kt` | `optimizer/RevertStringsOptimizer.kt` |
| Patch | [`fix1-revert-partition-havoc.patch`](fix1-revert-partition-havoc.patch) | [`fix2-consolidated-revert-havoc.patch`](fix2-consolidated-revert-havoc.patch) |
| Size | +29 lines | +21 / -2 lines |
| Fixes alone | Mock pattern, hand-written error forwarding | Cases where memory is not split (e.g. unresolved calls) |

Plain-Solidity patterns (OpenZeppelin 5.1.0 `Address.functionCall`, `require(cond, msg)` with a computed message, `revert E(bytes)`) hit both bugs at once and need **both** fixes. The combined patch is [`../fix.patch`](../fix.patch).

## Fix 1: havoc the revert memory region on entry

**Bug.** The points-to analysis skips code that is about to revert. Every memory access in those "revert blocks", and the `REVERT` itself, is put in one synthetic region (`revertSet`). Data written to allocated memory before the revert blocks (for example before an `if`) lives in the region of its object, so the `REVERT` reads the region's initial all-zero state.

**Idea.** When the revert region is used, reset it to arbitrary contents (a havoc) on every control-flow edge that enters the revert blocks. This reuses the existing partition-fence mechanism. Writes made inside the revert blocks stay exact; data written before them becomes unconstrained instead of zero.

```kotlin
// optimizer/OptimizeBasedOnPointsToAnalysis.kt, in groupMemoryAccess, after partitionAt is defined
val revertPartitionUsed = accesses.values.any { annots ->
    annots.any { annot -> annot.setGroup.any { it === revertSet } }
}
if (revertPartitionUsed) {
    val revertPartition = partitions.getPartition(revertSet.nodes)
    val revertBlocks = prog.analysisCache.revertBlocks
    for (dst in revertBlocks) {
        for (src in graph.pred(dst)) {
            if (src !in revertBlocks) {
                // MemoryPartition turns each fence into `havoc tacM!<revertPartition>` on this edge
                partitionFences.add(PartitionFence(src = src, dst = dst, part = revertPartition))
            }
        }
    }
}
```

## Fix 2: consolidated reverts carry arbitrary data

**Bug.** `RevertStringsOptimizer` replaces any multi-block region that can only end in a revert (string encoding, error forwarding with a length check) with a single `revert(0, 0)`. That deletes the revert data. The pass is always on outside equivalence checking, and its call site already notes it causes "spurious mismatches in revert reasons".

**Idea.** Keep the optimization, which saves solver work, but make the replacement revert with arbitrary memory and an arbitrary size.

```kotlin
// optimizer/RevertStringsOptimizer.kt, replacing the revert(0, 0) construction
val consolidatedRevertSize = TACKeyword.TMP(Tag.Bit256, "consolidatedRevertSize")
val revert = CommandWithRequiredDecls<TACCmd.Simple>(
    listOf<TACCmd.Simple>(
        TACCmd.Simple.AssigningCmd.AssignHavocCmd(TACKeyword.MEMORY.toVar()),
        TACCmd.Simple.AssigningCmd.AssignHavocCmd(consolidatedRevertSize)
    ),
    setOf(TACKeyword.MEMORY.toVar(), consolidatedRevertSize)
).merge(
    simplifyRevert(
        TACCmd.EVM.EVMRevertCmd(TACSymbol.lift(0), consolidatedRevertSize, TACRevertType.BENIGN, TACKeyword.MEMORY.toVar())
    )
)
```

## Validation done

Local builds of 8.20.3 (the unpatched build matches the cloud prover exactly), running `certora/specs/*.spec` in this repo:

| Case | Unpatched | Fix 1 | Fix 2 | Both |
|---|---|---|---|---|
| Mock: write, branch, revert (m0, m5, m6) | bug | OK | bug | OK |
| Hand-written error forwarding | bug | OK | bug | OK |
| OZ 5.1.0, `require(msg)`, `E(bytes)`, msg built inside `if` | bug | bug | bug | OK |
| OZ 5.7.0 (inner call unresolved) | bug | bug | OK | OK |
| Controls (copy-then-revert, literal message, value error) | OK | OK | OK | OK |

Nearby prover unit tests (`analysis.PointsToTest*`, `optimizer.*`) pass with both patches. The full suite was not run.

## Trade-offs and alternatives

- **Cost of these patches:** rules that assert exact revert content may now get counterexamples where the data could not be tracked. That is correct (sound) but less precise.
- **Alternative to fix 1, simplest and safest:** if a revert block reads memory written outside the revert blocks, skip memory splitting for that function (fall back to one memory). Correct and precise, but slower on every such function.
- **Alternative to fix 1, most precise:** stop skipping revert blocks in the points-to analysis and give the `REVERT` the real region of its pointer, as `RETURN` already gets (`groupMemoryAccess`, the `ReturnCmd` case). This keeps exact revert data but is the largest change.
- **Alternative to fix 2:** only consolidate when no caller in the scene inspects revert data, or disable the pass, as equivalence checking already does.
- **Optional refinement to fix 2:** bound `consolidatedRevertSize` (for example below 2^32) to avoid unrealistic huge revert sizes in counterexamples.

## Recommended regression tests

- Turn `src/BranchProbe.sol` and `src/Targets.sol` with their specs into prover regression tests: every `*_observable` rule must be satisfiable.
- Add a soundness check that fails if any optimization replaces revert data with a constant, for example by comparing a sample of rules with `OPTIMIZE_REVERT_STRINGS` and memory partitioning on and off.

## Workarounds for spec writers until fixed

- Do not rely on "verified" for properties that depend on revert content (low-level calls that read error bytes, `try/catch` on reasons, forwarded errors).
- In mocks, write the revert data after the last branch, so the write and the `REVERT` are in the same block (the length may be symbolic):

```solidity
// affected: data written, then a branch, then the revert
bytes memory reason = abi.encodePacked(revertWord);
uint256 len = revertLength > 32 ? 32 : revertLength;   // branch
assembly { revert(add(reason, 32), len) }

// works: branch first, then write and revert
uint256 len = revertLength > 32 ? 32 : revertLength;
bytes memory reason = abi.encodePacked(revertWord);
assembly { revert(add(reason, 32), len) }
```

- Add a `satisfy` rule showing the attack path is reachable (for example `satisfy !ok && magicSeen;`). If it is unexpectedly unreachable, suspect this bug.
