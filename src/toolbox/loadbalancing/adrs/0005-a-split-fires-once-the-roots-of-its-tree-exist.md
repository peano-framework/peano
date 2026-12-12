# ADR 0005: A split fires once the roots of its tree exist

Status: proposed
Date: 2026-12-11

## Context

An offline decomposition colours the cells of the spacetree: the colour of a cell is the number of
the tree which shall own it. `toolbox::loadbalancing::strategies::Hardcoded` has to turn this
colouring into splits while Peano builds the mesh. Each split needs a point in time and a number of
cells. Earlier ADRs touch on both (0002, 0003), but none of them states the rule which a plan has to
obey, and the two extraction routines (`extract_split_instructions()`, `extract_split_plan()`)
answer the question differently.

## Decision

Each colour defines a forest of trees. The mesh is built up top-down, level by level. A split has to
be triggered when all root nodes of this forest have been created. The split count is the number of
cells of the respective colour that exist at this point in time on whatever is the finest level at
this point.

In terms of the colouring, for a colour c > 0:

- A **root** is a cell of colour c whose parent has another colour. A cell of the coarsest level of
  the tree arrays which has colour c is a root, too.
- The **trigger level** L is the finest level which holds a root of colour c.
- The **split count** is the number of cells of colour c on level L, no matter whether they are
  refined later.

To obey the rule, the bottom-up propagation is no option anymore: `split_tree()` always runs it,
`extract_split_plan()` is the only extraction of splits, and `extract_split_instructions()`, the
`early_forks` argument and the benchmark's `--bottom-up-propagation` and `--split-mode` are gone.
This supersedes the opt-in of pass 2 in ADR 0003.

## Consequences

- The cells below level L do not count: a tree receives its cells on level L, and they unfold into
  its leaves as the mesh is refined. A tree can hence get far fewer cells at the split than it ends
  up with.
- The rule requires that the ancestors of the leaves carry the colour of their descendants. Without
  the propagation, every leaf is a root: A colour with leaves on two levels triggers on the finer
  one, and its coarser leaves are not part of the count, i.e. they are never handed over.
- `split_tree()` numbers the trees in the order in which they fork, which can differ from the
  order of the sizes of the decomposition.
- `Hardcoded`'s split mode can still be overwritten through the `modes` argument of
  `create_constructor_initialisation_string()`; the benchmark always splits bottom-up.
- `Hardcoded` issues its splits strictly in the order of its list, so the list has to start with the
  coarsest trigger level.
- The rule fixes when to split and how many cells to hand over, but not which cells. Peano takes the
  next cells along the space-filling curve, so the splits of one parent additionally have to follow
  the curve (`SplitPlan.curve_order_violations()`).

## How the former solution matched the rule

Before the propagation became mandatory, we computed trigger level and count from the colouring with a separate script and compared them with
the arguments which `create_constructor_initialisation_string()` emits, for the single black hole
(meshes `mesh-amr0` and `mesh-amr1`) with 8, 12 and 27 trees and the equidistant, quantised and
level-wise bottom-up decompositions.

| plan | trigger level | count | coarse levels first |
| --- | --- | --- | --- |
| with bottom-up propagation, with or without multiscale tree topology | matches | matches | yes |
| without propagation, AMR 0 | matches | matches | yes |
| without propagation, AMR 1 | **violated** | matches | yes |

- With bottom-up propagation, all plans obey the rule.
- Without it, `create_constructor_initialisation_string()` gives every split the mesh width of the
  finest level of the plan. On AMR 1, 3 or 4 of the 7 splits of an 8-tree plan (17 or 18 of the 26
  splits of a 27-tree plan) hence fire later than their roots exist. In addition, the equidistant and
  quantised plans leave 1323 to 5991 coarse leaves behind (see the consequences). The level-wise
  plans do not, as no tree but tree 0 has leaves on two levels.
- With bottom-up propagation, the splits of the equidistant and quantised plans follow the curve.
  The level-wise plans have one curve order violation each, i.e. Peano would not hand out the cells
  of the plan.

### Not covered by the comparison

The comparison is offline. In C++, `Hardcoded::Split::isMeshReady()` tests `getMinH(0)`, i.e. it
holds as soon as *one* cell of the trigger level exists, not once all roots exist. On a regular
level, the two coincide. On an adaptive level which the mesh adaptation creates over several sweeps,
a split can fire early. We have not checked this in a run.
