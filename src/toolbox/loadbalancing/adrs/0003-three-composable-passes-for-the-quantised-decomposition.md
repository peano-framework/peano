# ADR 0003: The quantised decomposition is three composable passes

Status: proposed (implemented 2026-12-06; the study of the real runs is in "Results")
Date: 2026-12-06

**Revised 2026-12-12: `quantised_splitting()` has been removed**, as only the equidistant and the multiscale
quantised decomposition (ADR 0007) are kept. `multiscale_quantised_splitting()` takes its place as pass 1. Passes 2
and 3 remain. The text below on the quantised sizes, including the results for the strategies with "quantised" in
their name, records the former state.

## Context

`Decomposition.quantised_splitting()` hands out chunks of `m * 3^(k d)` leaf cells, i.e. complete
subtrees. The old algorithm picks the smallest granularity `3^d` and adds the cells which do not fit into
the quantisation to a residual which it hands to the following trees. It does not look at the balance it
creates (AMR 0 of the single black hole, 12 trees: largest tree 1.33 times the optimum; AMR 1: 1.24), and the
granularity it uses is the finest one that it ever needs, not the coarsest one that the balance allows.
Even a perfect set of chunk sizes does not make the trees fork early: `Hardcoded` waits for the finest
level of the plan (`_finest_mesh_width()`), i.e. all trees are cut out of the final mesh by the first tree,
and the topology is flat: every tree is a child of tree 0.

## Decision

Three passes which are composed on demand. A later pass does not need the earlier ones, but profits from them.

### Pass 1: quantised sizes (`Decomposition.quantised_splitting()`)

Input: the number of leaves `N`, the number of trees `n`, the dimension `d`, and a tolerance `tol`
(`maximum_imbalance`). Output: chunk sizes. Revised on 2026-12-12.

- Start with the equidistant cuts along the space-filling curve, i.e. chunks of `N/n` leaves.
- Take the smallest `k` with `N/n <= 3^(k d)`.
- Run through the cuts along the curve. Move each cut onto a multiple of `3^(k d)` if both chunks next to it
  then stay within `(1 +- tol) N/n`; of these multiples, take the closest one. A moved cut stays for good:
  neither later `k`, the post-smoothing nor the alignment with coarse cells move it.
- Decrement `k` and repeat for the remaining cuts, down to `k=1`.
- Without any admissible multiple (e.g. `tol = 0`), the outcome is the equidistant decomposition.
- The routine counts leaves. On a regular mesh, a multiple of `3^(k d)` is a face of a cell `k` levels above the
  leaves. Behind a refined region of an adaptive mesh, it is not: single black hole AMR 1 with 8 trees has a cut
  at 9477 = 13 x 729 (start of the centre cube), but none at its end (17356).

Before the revision, the pass handed out as many chunks of multiples of `3^(k d)` as possible, coarsest first,
and the rest equidistantly. It quantised the chunk sizes rather than the positions of the cuts, and it gave
tree 0 the first chunk although tree 0 sits at the end of the curve. The measurements below are those of this
former version.

### Pass 2: bottom-up propagation (`BottomUpPropagation.bottom_up_propagation()`)

The colouring of `split_tree()` assigns the leaves to the trees. The pass hands the ancestors to the tree
of their descendants: a cell all of whose children belong to the same tree belongs to this tree, too, and so
on up the hierarchy. A tree with `m 3^(k d)` cells hence has `m` root cells `k` levels above the leaves.

- `SplitPlan.extract_split_plan()` then emits the split at the level of these roots, with the number of
  unrefined cells at the gate level as number of cells and `BottomUp` (exact count; `AggressiveTopDown`
  grabs the top-most candidate wholesale and overshoots).
- `create_constructor_initialisation_string()` takes the maximum mesh width of each split from the level of
  this split (`early_forks=True`), not from the finest level. The split fires as soon as the mesh has reached
  this level, "knowing" that the roots unfold into the leaves of the plan.
- Trees whose roots are at different levels (the ends of a chunk along the space-filling curve) fork at the
  deepest level of their roots. Coarse gates come first in the list, as the splits are issued strictly in order.
- The leaves are laid out along the space-filling curve (`LeavesAlongSFC`, traversal `sfc`), in chunks
  which snap to the boundaries of atomic cells (the cells of the finest complete level), so AMR trees
  consist of whole regular-grid cells and can fork before the AMR refinement exists. Tree 0 keeps the tail of the
  curve and the periodic frame; trees j>=1 get the chunks in order.
- As the splits are no longer issued in the order of the tree numbers, the trees are renumbered in the order
  of issue (`IssueOrder.renumber_in_issue_order()`): Peano gives the nth split the nth tree (round robin over
  the ranks), i.e. "tree t" in the list of splits has to be the tth tree created.

### Pass 3: multiscale tree topology (`MultiscaleTreeTopology.multiscale_tree_topology()`)

Find a coarse cell `c` all of whose leaves belong to trees which hold no leaf outside of `c` (and none of them
tree 0). These trees form a chain: the first tree of the chain (the head) forks off `c` as one cell, and
unfolds and splits again, handing out the cells of the others once the mesh is there.

- The colouring: the cell `c` and every inner cell below it whose children belong to different trees get the
  colour of the head. The splits of the others then have the head as their parent (the parent colour of
  their roots), i.e. the tree topology is encoded by the colouring alone.
- The split of the head is a top-down split of one cell at the level of `c`. Maximal cells `c` are chosen.
- The multiscale tree topology needs pass 2 (colouring of complete blocks) and the renumbering.
- The multiscale tree topology is no partitioning strategy of their own and do not deliver a working partitioning on their
  own. They may improve some things (the depth of the topology, the number of virtual cells), but they are
  meant to be used in combination with bottom-up propagation (pass 2), and only that combination is
  meant to work. Rows and options called "multiscale tree topology" below (`--multiscale-tree-topology` of the benchmark implies
  `--bottom-up-propagation`) always denote this combination, i.e. the multiscale tree topology on top of the bottom-up propagation.

### Composition

`split_tree(..., bottom_up_propagation=False, multiscale_tree_topology=False)` (today a
`MultiscaleTreeTopology.Mode`, see ADR 0006) runs the passes in this order after
the leaves have been distributed. Pass 1 is the `decomposition` argument. All defaults reproduce the
behaviour before this ADR.

## Plan

1. ADR (this file).
2. Pass 1 and unit tests.
3. Pass 2, issue order and unit tests; semantics of an early fork against `Hardcoded` (measured by a fork).
4. Pass 3 and unit tests.
5. Offline study (`benchmarks/exagrype/single-black-hole`, `inspect-decomposition.py`): all combinations on
   AMR 0 and AMR 1: number of splits, depth of the tree topology, largest tree over optimum, tree sizes.
6. Real runs of the same combinations (memory capped): local and virtual cells, largest tree, step time.
7. Documentation (tutorial 35, `Decomposition` docstrings), `peano:format-conventions`.

## Results

Offline (12 trees, `inspect-decomposition.py`, largest tree over optimum):

| mesh | equidistant | old quantised | quantised | bottom-up propagation | quantised+bottom-up propagation |
|---|---|---|---|---|---|
| AMR 0 | 1.000 | 1.333 | 1.004 | 1.000 | 1.004 |
| AMR 1 | 1.000 | 1.241 | 1.072 | 1.007 | 1.072 |

With 12 trees, AMR 0 forks all 11 trees at level 1 (bottom-up propagation) from tree 0; AMR 1 forks 4 trees at level 0 and 7
at level 2. Chains (the multiscale tree topology) appear only with more trees (AMR 0: 27 trees give one chain per level-0 cell, 54 trees 27 chain heads,
depth 2); with 12 trees they do not occur. Real runs (`benchmarks/exagrype/single-black-hole/studies-quantised-decomposition.py`, Finite Volumes, `fv`, 4 threads,
3 repetitions interleaved, memory capped, flat initial data, 54 volumes per axis, i.e. 729 patches without and 2835 patches with
AMR 1; the default of 162 volumes per axis needs more than 9 GB on the 15 GB test laptop and was OOM-killed for all
strategies, including the baseline). Largest tree over optimum as the run realises it (last `dumpStatistics()`), virtual over
local cells, median seconds of the setup and of the average time step sweep:

| mesh, trees | strategy | max/opt | virtual/local | setup | step |
|---|---|---|---|---|---|
| AMR 0, 12 | all six | 1.004 | 7.6 | 0.37 | 0.31 |
| AMR 0, 27 | equidistant, quantised | 1.000 | 12.2 | 0.72 | 0.52 |
| AMR 0, 27 | bottom-up propagation, multiscale tree topology (with or without quantised) | 1.000 | 12.2 | 0.50 | 0.51 |
| AMR 1, 12 | equidistant | 3.39 | 5.0 | 1.59 | 1.02 |
| AMR 1, 12 | quantised | 3.39 | 4.7 | 1.57 | 1.01 |
| AMR 1, 12 | bottom-up propagation, multiscale tree topology (with or without quantised) | 1.06 | 5.0 | 0.82 | 1.00 |
| AMR 1, 27 | equidistant | 6.79 | 8.4 | 2.28 | 1.28 |
| AMR 1, 27 | quantised | 6.45 | 8.2 | 2.61 | 1.23 |
| AMR 1, 27 | bottom-up propagation | 1.10 | 9.6 | 1.54 | 1.37 |
| AMR 1, 27 | multiscale tree topology | 3.58 | 6.6 | 1.26 | 1.20 |
| AMR 1, 27 | quantised+bottom-up propagation, quantised+multiscale tree topology | 1.14 | 9.5 | 1.52 | 1.37 |

- **Pass 2 is the pass that matters on AMR.** The baseline plans an even decomposition (1.00) but the run realises 3.4
  (12 trees) and 6.8 (27 trees) times the optimum: the splits fire once the mesh is complete, and a tree takes whatever the
  mesh looks like at that point. With early forks laid out along the space-filling curve, the run realises its plan (1.06 and
  1.10) and the setup takes half the time. The price is some more virtual cells (14285 against 14049 at 12 trees, 27300
  against 23705 at 27 trees).
- **Pass 1** reduces the virtual cells slightly if it runs without pass 2 (-3 percent at 12 trees on AMR 1), and it costs
  balance (1.14 against 1.10). On the regular mesh it changes nothing measurable at 12 trees, as 729 patches over 12 trees
  offer little room for quantisation.
- **The time step sweep does not change measurably** with 4 threads (differences of a few percent; the laptop timings are
  bimodal). The study measures balance, setup and virtual cells; it does not claim a speedup of the time stepping.
- **Pass 3 (multiscale tree topology)**, on top of pass 2, only forms chains with enough trees (AMR 0: 27 trees and more, AMR 1: 27 trees with equidistant chunks). On AMR 0
  with 27 trees, the run realises the plan. On AMR 1 with 27 trees it does not (3.58 against 1.10 planned): the six trees which
  the head tree 1 forks off fire their splits before the head cell has unfolded, i.e. the head keeps four patches and tree 0
  ends up with the rest. The gates look at the finest mesh width of the whole mesh (`getMinH(0)`), not at the one below the head.

### Regular grid (AMR 0) with the real code of 2026-12-07

`--decomposition quantised` of the single black hole implies the bottom-up propagation, i.e. the trees fork as
early as the mesh allows: before, plain `quantised` planned an equal balance, but all trees waited for the
finest level of the plan. Finite Volumes, 4 threads, 19683 patches (patch size 2, volume size 3.2), memory
capped, one run per row except 12 trees (three interleaved repetitions), all runs exit with 0. The tree sizes
which the run realises (`max/opt`) are those of the plan (`inspect-decomposition.py`) in all cases:

| trees | strategy | max/opt | virtual cells | setup [s] | step [s] |
|---|---|---|---|---|---|
| 12 | equidistant | 1.000 | 39193 | 4.7 | 2.0 to 2.1 |
| 12 | quantised (forks at level 1) | 1.004 | 34773 | 1.6 to 1.8 | 2.0 to 2.1 |
| 27 | equidistant | 1.000 | 47086 | 8.4 | 8.2 (noise, see below) |
| 27 | quantised, multiscale tree topology | 1.000 | 47086 | 1.9 to 2.2 | 2.2 to 6.1 |
| 54 | equidistant | 1.001 | 115389 | 15.8 | 3.4 |
| 54 | quantised | 1.037 | 91079 | 3.8 | 3.2 |
| 54 | quantised+multiscale tree topology | 1.037 | 90585 | 3.5 | 3.3 |

- With 54 trees, tree 0 forks 26 heads, one cell of level 0 each, as soon as the mesh has 27 cells (maximum mesh
  width 57.3), and each head j (1 to 26) splits off one child of 13 cells each once its own mesh has width 19.1: the
  tree topology is 0, head, child, i.e. a head forks into a tree which it splits again. The run issues exactly
  these 53 splits.
- The gate of a split issued by a tree other than 0 looks at the mesh width of this tree
  (`Hardcoded::Split::isMeshReady()`), not at the width of the whole mesh. On the regular grid, the whole mesh
  reaches every level at once, i.e. the global gate would also pass here; the difference matters for
  adaptive meshes only (see "Open").
- The setup is 2.5 to 4.5 times faster than with equidistant chunks that fork at the finest level. The time step
  sweep does not change (three repetitions at 12 trees: 2.04 to 2.12 against 1.96 to 2.09 seconds). Single
  repetitions of the step time jump between two levels on the laptop and say nothing.

## Addendum 2026-12-11: mixed cells without tree 0 get a head

Chains need trees which lie entirely within a cell. On an adaptive mesh, trees spill out of the coarse
cells, and a cell with the leaves of two trees (e.g. 4 and 5 in the single black hole with AMR 1, eight trees)
stays with tree 0, which then forks both. `MultiscaleTreeTopology.adopt_mixed_cells()`, run after the chains,
goes from the finest to the coarsest level. In each cell which still has colour 0 and holds leaves of at least
two trees but not of tree 0, the tree with most leaves in the cell (smaller number on a tie) becomes its head, and the
other trees fork from it. A cell with leaves of tree 0 stays: tree 0 is the parent already.

- The trees have to form a tree: a head is vetoed if, with its colour in the cell, one tree has roots below two
  different trees or becomes its own ancestor. The next tree of the cell is tried; if all are vetoed, the cell stays with
  tree 0. The check is `SplitPlan.is_tree_topology()` on the split plan of the proposed colouring, which lists all
  parents of a tree (`Split.parents`). A first version only rejected cycles. A tree with cells inside and outside of an adopted cell then got two
  parents, which `extract_split_plan()` (then only the parent of the coarsest roots, before 2026-12-11 of the finest ones) hid from
  the plan and from the picture (2026-12-12).
- The check is per cell, from fine to coarse. It can veto adoptions which would only be valid together and do not share
  an ancestor candidate.
- The head of an adopted coarse cell forks on that level, before its siblings which fork on finer levels. If its cells lie
  later along the curve than theirs, `SplitPlan.curve_order_violations()` reports the plan: the offline plan is then right
  in the number of cells, but not in their position. Single black hole AMR 1 (8 trees) is such a case. A first version
  dropped adoptions which cause this, and with it the topology below; it was removed. Open.
- Single black hole AMR 1, 8 trees, multiscale quantised: the central cell of level 0 is vetoed, as trees 4 and 6 of
  the picture have cells outside of it too. The pass is on by default and off with
  `multiscale_tree_topology(adopt_cells=False)`.

## Open

- The multiscale tree topology (always on top of the bottom-up propagation, see pass 3) on AMR needs a gate which looks at the mesh below the
  head tree (see the last point of the results), or the child splits have to wait until the head holds the cells.
  Reproduced on 2026-12-07 (AMR 1, 27 trees, flat data, `fv`): bottom-up propagation and the quantised variants realise their
  plans, the multiscale tree topology with bottom-up propagation does not (the first 18 trees hold 3 to 376 instead of 81 to 120 leaves).
- Pass 1 does not prefer alignments which would create more chains.
- TwoPunctures needs more than 9 GB for its setup; the study uses flat initial data (`--initial-data flat`), as mesh and
  per-cell cost do not depend on the data.
