# ADR 0008: A split is guarded by its range along the Peano curve

Status: accepted
Date: 2026-12-12

## Context

The offline load balancing plans the partitions along the Peano curve of a non-inverted traversal
(`api/strategies/SFC.py`). `strategies::Hardcoded` handed Peano the number of cells of each split
only. A bottom-up split hands over unrefined cells in the order in which the traversal meets them,
and Peano inverts this order in every other mesh sweep. Which cells a new tree receives hence
depended on the sweep in which the split happened to fire.

For the single black hole (`benchmarks/exagrype/single-black-hole`, one AMR level, 8 trees,
multiscale quantised decomposition), both sweeps with splits were inverted. The realised
decomposition was the point reflection of the plan through the domain centre: same cell counts per
tree, but 26 of 27 cells on the coarsest level had another owner than planned.

## Decision

A split can carry a range (`peano4::SplitInstruction::CellRange`): the centres of the first and last
cell of the new tree and the width of these cells. Peano hands a cell to the new tree only if it lies
between the two along the curve. The number of cells still applies. `Hardcoded` passes the range for
each split which names both cells; splits without a range behave as before.

`Spacetree::compareAlongCurve()` compares two points by descending from the root to the first level
on which they fall into different children and looking up which child the traversal visits first.
It uses `refineState()` and `PeanoCurve::getLoopDirection()`, i.e. the routines which drive the
traversal itself. A cell is within the range if it is not before both ends and not behind both ends.
This does not depend on the traversal direction or on the order of the two ends.

A split with a range takes precedence over splits without one, and several ranged splits of one tree
which fire in the same sweep each pick their own cells.

## Rejected alternatives

- **Fire splits in non-inverted sweeps only.** `Hardcoded` cannot choose the sweep safely: a split
  is due once the mesh is fine enough, and by the next non-inverted sweep the cells which the plan
  meant to hand over may have been refined.
- **Open the range when the traversal meets one end and close it at the other.** This needs no
  comparison along the curve, but it keeps state throughout the sweep, and it goes wrong without
  notice if one of the two cells does not exist (yet).

## Consequences

- The plan is reproduced independently of the sweep in which a split fires. For the single black
  hole above, every cell goes to the planned tree.
- Each candidate cell costs one descent from the root per ranged split which still is owed cells.
  This happens in the sweeps with splits only.
- A cell which is coarser than the cells of the range and contains one of the two ends goes to the
  new tree if it is unrefined (bottom-up and top-down splits). The mesh then is coarser than the plan
  assumes. If it is refined, a top-down split does not take it as a whole and studies its children.
- Peano cannot detect a range which does not fit the plan. Cells outside of the range stay on the
  splitting tree, i.e. the new tree then gets fewer cells than requested.
- Verified end to end with bottom-up splits in 3d. Top-down splits with ranges are only covered by
  the unit test of the range check (`peano4::grid::tests::SpacetreeTest`).
