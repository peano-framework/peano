# ADR 0006: Neighbour balancing post-smooths all decompositions

Status: proposed (implemented 2026-12-11)
Date: 2026-12-11, revised the same day: cuts on resolution transitions are fixed, and a gap of a few cells is no transition

## Context

The decompositions prescribe chunk sizes along the space-filling curve and never revisit them. The quantised
one accepts every size within `maximum_imbalance`, the level-wise one leaves trees small whenever a level runs
out of cells, and tree 0 takes the rest. Single black hole, one level of AMR, eight trees: the quantised
chunks (tolerance 0.2) range from 2905 to 3645 cells, the level-wise ones from 717 to 5992.

## Decision

A separate pass, `NeighbourBalancing.balance_neighbouring_chunks()`, moves the cuts after the distribution:

- A move picks a donor and a receiver and shifts all cuts between them by about the same number of cells,
  each to a block boundary. The number starts at half the difference and is halved until a move is accepted.
- It is accepted if the sizes, sorted from the largest to the smallest one, become lexicographically
  smaller, the smallest size does not shrink and no tree becomes empty.
- Blocks are one level (`BLOCK_LEVEL`) above the cells between which the decomposition cuts.
- For the level-wise decomposition, no cut jumps over the boundary between two levels.

### Cuts on resolution transitions never move

A cut is fixed, in this pass and in the alignment below, if the leaves left and right of it have different
levels and so have most leaves of the two trees next to it (`LeavesAlongSFC.ends_on_transitions()`).
`distribute_leaves_along_sfc()` identifies these cuts before it runs the passes, i.e. only cuts which are on
a transition from the start count. A cut which a move puts onto a transition can move again.
`multiscale_quantised_splitting()` applies the same rule to the cuts which it has moved onto a change of level.

Failed first rule: every change of level is a transition. The curve leaves a refined region for a few coarse
cells and comes back. In the single black hole (one level of AMR, eight trees, multiscale quantised
splitting, tolerance 0.5), a gap of two coarse cells fixed the cut between two refined trees, and the largest
tree (4349 cells, 1.297 times the optimum) was a chain of its own which could not change. With the majority
rule, it has 4214 cells (1.256). Cuts still move by whole blocks, which limits the balance further.

The fixed cuts split the chunks into chains, and cells only move within a chain. We balance the chains which
host a largest or a smallest tree, and repeat until no cut moves anymore. The other chains stay as they are,
even if their trees differ in size. Without a fixed cut, all chunks form one chain, i.e. the pass is the one
described above.

All four splitting functions have the argument `balance_neighbours`, on by default. The pass runs in
`distribute_leaves_along_sfc()`, which knows the curve and the cells on periodic boundaries. Hand-written
lists of sizes are not touched.

The pass terminates, as each accepted move makes the sorted sequence of sizes strictly smaller and there are
finitely many placements of the cuts.

### Alignment with coarse cells (multiscale tree topology only)

The size balancing does not know about the spacetree. A cut within a coarse cell leaves this cell to
tree 0, as two trees hold leaves in it. In the single black hole (one level of AMR, eight trees,
quantised), one coarse cell held 702 leaves of one tree and 27 of its neighbour along the curve. Handing over the
27 cells does not make the two sizes (3294 and 3281) more equal, i.e. the size balancing rejects it.

`NeighbourBalancing.align_with_coarse_cells()` runs after the size balancing if `split_tree()` is called
with `multiscale_tree_topology=True`. From the coarsest to the finest level, it moves a cut within a cell
to the closer edge of this cell for which no tree becomes bigger than the biggest one or smaller than the
smallest one before the pass, and no tree becomes empty. Cuts on resolution transitions do not move. As the size balancing, it applies to the sizes of
the splitting functions only (`ChunkSizes`), not to hand-written lists, and with a level-wise
decomposition no cut jumps over a level boundary. It does not depend on `balance_neighbours`.

In the example, trees 2 and 3 get 3267 and 3308 cells, the largest (3585) and smallest (3183) tree stay,
and tree 0 owns 8 instead of 9 cells of the coarsest level. The remaining four mixed cells cannot be
resolved within these bounds. Not measured: runtimes.

The pass is greedy and looks at one cut at a time. If two cuts lie within one cell and only one of them
can move, it moves although the cell remains shared.

## Consequences

- The sizes which a splitting function returns are not the ones which the trees get.
- The default results of all three decompositions change.
- ADR 0004 says that level-wise trees do not grow beyond the equidistant size. With the pass, they do
  (up to 3888 instead of 3354 cells in the example), but they still hold one level each.
- With cuts at the cells themselves (`BLOCK_LEVEL = 0`), the quantised decomposition ends up practically
  equidistant, i.e. loses its large blocks.
- Greedy: the first accepted move is taken, pairs with the largest difference first. We do not claim an
  optimum.

## Results

| decomposition | max/optimum before | after |
|---|---|---|
| equidistant | 1.006 | 1.006 |
| level-wise | 1.786 | 1.159 |
| quantised (tolerance 0.1) | 1.087 | 1.087 |
| quantised (tolerance 0.2) | 1.087 | 1.069 |

Without the fixed cuts, both quantised cases reach 1.049: one of their cuts sits on a transition. This is the
price for keeping such cuts. Without the fixed cuts, shifting each cut by the same number of blocks instead yields 1.071 (tolerance 0.1) and 1.025 (0.2), as blocks
in the refined region hold more leaves than others. All other cases which we have compared (AMR 0 and 1, 8, 12
and 27 trees) are identical.

Not measured: runtimes, and the number of splits and virtual cells which the changed cuts imply.
