# ADR 0004: One traversal order, and a level-wise bottom-up decomposition

Status: proposed
Date: 2026-12-10

**Revised 2026-12-12: the level-wise bottom-up decomposition has been removed**, as it is not needed
anymore. The single traversal order remains. The text below on the level-wise decomposition records
the former state.

## Context

`split_tree()` offered four orders in which to hand out the leaves (`sfc`, `bfs`, `bfs_finest_first`,
`dfs`). Only `sfc` matches the order in which Peano forks the trees.

In the single black hole with one AMR level (7425 fine and 19408 coarse leaves, 8 trees),
`bfs_finest_first` gave one tree 717 fine and 2637 coarse leaves in two disconnected pieces.
`Hardcoded` was told to hand over the 717 fine leaves only.

## Decision

- The leaves are handed out depth-first along Peano's space-filling curve (`sfc`) only. The
  `traversal` argument and the other orders are gone.
- A third decomposition next to the equidistant and the quantised one, level-wise bottom-up
  (`Decomposition.level_wise_bottom_up_splitting()`): The levels are exhausted one after the other, from
  the finest one. The chunk size stays the equidistant one. A tree whose level runs out of leaves
  stays smaller, and the next tree starts on the next coarser level. If there are no trees left,
  there are no trees left: tree 0, which keeps the rest, becomes bigger than the others.

## Consequences

- No tree but tree 0 holds leaves of two levels.
- The imbalance can be large: 5992 leaves on tree 0 against an optimum of 3354 in the example above.
- Plans of former runs with the other orders cannot be reproduced.
- Open: `Hardcoded`'s bottom-up splits take cells on the finest mesh level, and without early forks
  all splits wait for the finest mesh width. It has not been verified that trees of coarser levels
  receive the cells of the plan at runtime.
