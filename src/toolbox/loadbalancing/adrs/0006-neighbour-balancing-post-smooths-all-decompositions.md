# ADR 0006: Neighbour balancing post-smooths all decompositions

**Revised 2026-12-12: equidistant and quantised cuts are never post-smoothed**, `multiscale_quantised_splitting()`
included. Only `level_wise_bottom_up_splitting()` keeps the argument `balance_neighbours`. Post-smoothing moved all cuts
of the quantised decomposition off the faces of the coarse cells (single black hole AMR 1, 8 trees, tolerance 0.2:
max/optimum 1.013 instead of 1.087, but no cut left on a multiple of 3^(kd)), i.e. it undid the quantisation. The text
below on equidistant and quantised decompositions records the former state.

**Revised 2026-12-12: the level-wise decomposition has been removed (ADR 0004).** No splitting
function asks for post-smoothing anymore. The size balancing runs only for a `ChunkSizes` constructed with
`balance_neighbours=True`. The alignment with coarse cells is unaffected.

**Revised 2026-12-12: `quantised_splitting()` has been removed (ADR 0003).**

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
  each to a boundary between two cells of the decomposition (atoms, or leaves for the level-wise one). The number starts at half the difference and is halved until a move is accepted.
- It is accepted if the sizes, sorted from the largest to the smallest one, become lexicographically
  smaller, the smallest size does not shrink and no tree becomes empty.
- For the level-wise decomposition, no cut jumps over the boundary between two levels.

### Cuts on resolution transitions never move

A cut is fixed, in this pass and in the alignment below, if the leaves left and right of it have different
levels and so have most leaves of the two trees next to it (`LeavesAlongSFC.ends_on_transitions()`).
`distribute_leaves_along_sfc()` identifies these cuts before it runs the passes, i.e. only cuts which are on
a transition from the start count. A cut which a move puts onto a transition can move again.
`multiscale_quantised_splitting()` applied the same rule to the cuts which it had moved onto a change of level;
since ADR 0007, it fixes the cuts which it moves out of coarse cells.

Failed first rule: every change of level is a transition. The curve leaves a refined region for a few coarse
cells and comes back. In the single black hole (one level of AMR, eight trees, multiscale quantised
splitting, tolerance 0.5), a gap of two coarse cells fixed the cut between two refined trees, and the largest
tree (4349 cells, 1.297 times the optimum) was a chain of its own which could not change. With the majority
rule, its chain of two trees is balanced to 3917 and 3944 cells (1.176, the two trees hold 7861 cells between
them and the cuts around them are fixed).

The fixed cuts split the chunks into chains, and cells only move within a chain. We balance the chains which
host a largest or a smallest tree, and repeat until no cut moves anymore. The other chains stay as they are,
even if their trees differ in size. Without a fixed cut, all chunks form one chain, i.e. the pass is the one
described above.

All four splitting functions have the argument `balance_neighbours`, on by default. The pass runs in
`distribute_leaves_along_sfc()`, which knows the curve and the cells on periodic boundaries. Hand-written
lists of sizes are not touched.

The pass terminates, as each accepted move makes the sorted sequence of sizes strictly smaller and there are
finitely many placements of the cuts.

### No blocks

A first version moved the cuts by blocks only, one level above the atoms (`BLOCK_LEVEL = 1`), to keep the
large chunks of the quantised decomposition. This was a guess, and it limited the balance: in the example
above, the two trees could only move by 729 leaves per step (3566 and 4295 cells). The constant is gone. Cuts
move to any boundary between two atoms. For the quantised decomposition, this means that the pass trades its
complete subtrees for balance (see the results).

### Alignment with coarse cells (multiscale tree topology only)

The size balancing does not know about the spacetree. A cut within a coarse cell leaves this cell to
tree 0, as two trees hold leaves in it. In the single black hole (one level of AMR, eight trees,
quantised, balanced block-wise), one coarse cell held 702 leaves of one tree and 27 of its neighbour along the
curve. Handing over the 27 cells does not make the two sizes (3294 and 3281) more equal, i.e. the size
balancing rejects it.

`NeighbourBalancing.align_with_coarse_cells()` runs after the size balancing if `split_tree()` is called
with `multiscale_tree_topology` other than `Mode.Off`. From the coarsest to the finest level, it moves a cut within a cell
to the closer edge of this cell for which no tree becomes bigger than the biggest one or smaller than the
smallest one before the pass, and no tree becomes empty. Cuts on resolution transitions do not move. As the size balancing, it applies to the sizes of
the splitting functions only (`ChunkSizes`), not to hand-written lists, and with a level-wise
decomposition no cut jumps over a level boundary. It does not depend on `balance_neighbours`.

Block-wise, the pass resolved one mixed cell of the coarsest level in this example. With the cuts at atoms, the
balancing leaves five mixed cells, and the pass cannot resolve any of them within the bounds of the sizes.
Not measured: runtimes.

The pass is greedy and looks at one cut at a time. If two cuts lie within one cell and only one of them
can move, it moves although the cell remains shared.

## Consequences

- The sizes which a splitting function returns are not the ones which the trees get.
- The default results of all three decompositions change.
- ADR 0004 says that level-wise trees do not grow beyond the equidistant size. With the pass, they do
  (up to 3888 instead of 3354 cells in the example), but they still hold one level each.
- The quantised decomposition ends up practically equidistant, i.e. loses its large blocks: its max/optimum
  drops from 1.069 to 1.013 in the example, and trees hold cells of several coarse cells again.
- Greedy: the first accepted move is taken, pairs with the largest difference first. We do not claim an
  optimum.

## Results

| decomposition | max/optimum before | after |
|---|---|---|
| equidistant | 1.006 | 1.002 |
| level-wise | 1.786 | 1.157 |
| quantised (tolerance 0.1) | 1.087 | 1.086 |
| quantised (tolerance 0.2) | 1.087 | 1.013 |

A quantised cut on a transition (tolerance 0.1) is fixed and the trees around it cannot get smaller, hence 1.086.
Block-wise balancing (the first version) gave 1.069 for tolerance 0.2, and 1.049 if the cuts on transitions could
move. Other cases (one level of AMR, tolerance 0.2), max/optimum equidistant / level-wise / quantised /
multiscale quantised: 12 trees 1.007 / 1.085 / 1.002 / 1.002, 27 trees 1.011 / 1.028 / 1.006 / 1.064. AMR 0 has
not been measured again.

Not measured: runtimes, and the number of splits and virtual cells which the changed cuts imply.

## Update 2026-12-12: post-smoothing of the multiscale tree topology

`multiscale_tree_topology` of `split_tree()` is a `MultiscaleTreeTopology.Mode`. `OnWithPostSmoothing` adds
`balance_extreme_chunks_with_relatives()` after pass 3. It takes the first largest and the first smallest tree
along the curve. The largest gives leaves to its left and right neighbour on the curve, the smallest takes leaves
from them: at most four moves of one cut each, each tried once with half of the size difference, and no further
round. The neighbour has to be a sibling, the parent or a child. A move must not change the tree topology or add
curve order violations. It applies to all decompositions, as the caller asks for it explicitly. The fixed cuts
of the other passes (`ChunkSizes.fixed_ends`, resolution transitions) do not apply to it.

Former versions of this step:

- Siblings only, with the fixed cuts: did next to nothing after the multiscale quantised splitting, which fixes
  every cut it moves. The two trees which share the refined centre of the single black hole (8 trees) are parent
  and child.
- All relatives anywhere along the curve, several largest and smallest trees, step widths halved down to one
  cell, repeated until nothing moved: dozens of checks of some seconds each, as each one colours the whole tree.
