# This file is part of the ExaHyPE2 project. For conditions of decomposition and
# use, please see the copyright notice at www.peano-framework.org

import bisect
import itertools
import numpy as np

from collections import Counter

from ..Tree import Tree
from . import TreeArrays
from .Utils import no_split_result


class ChunkSizes(list):
    """!

    Number of leaves per tree of a decomposition

    It is a list of sizes. On top, it records whether
    LeavesAlongSFC.distribute_leaves_along_sfc() shall move the cuts between the chunks
    afterwards, see NeighbourBalancing. The sizes in the list are the ones before this
    post-smoothing. A plain list is distributed as it is.

    fixed_ends lists the positions along the space-filling curve of those cuts which neither
    the post-smoothing nor the alignment with coarse cells may move.

    """

    def __init__(self, sizes, balance_neighbours: bool = False, fixed_ends=()):
        super().__init__(sizes)
        self.balance_neighbours = balance_neighbours
        self.fixed_ends = list(fixed_ends)


def equidistant_splitting(
    peano_tree: Tree,
    number_of_subtrees: int,
    verbose=False,
):
    """!

    Equidistant splitting

    The cuts are never post-smoothed (ADR 0006).

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree to decompose. Only its number of leaves is used.

    @param number_of_subtrees: int
      Number of trees.

    @param verbose: bool
      Print the plan.

    @return ChunkSizes
      Number of leaves per tree.
    """
    if number_of_subtrees <= 1:
        return no_split_result(
            f"No splitting requested (number_of_subtrees = {number_of_subtrees})."
        )

    total_leaves = peano_tree.number_of_leaves

    if total_leaves == 0:
        print("No leaf nodes found in subtree 0 to split.")
        return (False, [])

    # Calculate how many leaves each subtree should get for balanced decomposition
    leaves_per_subtree, remaining_leaves = divmod(total_leaves, number_of_subtrees)

    # Create decomposition plan
    decomposition = [
        leaves_per_subtree + (1 if subtree_id < remaining_leaves else 0)
        for subtree_id in range(number_of_subtrees)
    ]

    if verbose:
        print(
            f"Splitting tree '{peano_tree._name}' into "
            f"{number_of_subtrees} subtrees (staged workflow)"
        )
        print(f"Found {total_leaves} leaf nodes across all levels for decomposition")
        print(
            f"Target decomposition: {leaves_per_subtree} leaves per subtree, {remaining_leaves} extra leaves that have to be distributed among other trees"
        )
        print(f"Decomposition plan: {decomposition}")

    return ChunkSizes(decomposition)


def _equidistant_chunks(number_of_leaves: int, number_of_subtrees: int) -> list[int]:
    """!
    Split a number of leaves into chunks which differ by at most one leaf

    @param number_of_leaves: int
      Number of leaves to hand out.

    @param number_of_subtrees: int
      Number of chunks.
    """
    chunk, residual = divmod(number_of_leaves, number_of_subtrees)
    return [chunk + (1 if i < residual else 0) for i in range(number_of_subtrees)]


def _cell_intervals(weights, sequence, colours) -> list[tuple[int, int, int, bool]]:
    """!
    Leaves of each cell as interval of the space-filling curve

    The curve is hierarchical, i.e. the leaves below a cell follow each other. We
    run bottom-up: each leaf hands its position on to all of its ancestors.

    ## Arguments:

    @param weights: [numpy array]
      As returned by TreeArrays.read_arrays().

    @param sequence: [(int, tuple)]
      Leaves of tree 0 along the curve, see LeavesAlongSFC.leaves_along_curve().

    @param colours: [numpy array]
      As returned by TreeArrays.read_arrays().

    ## Returns:

    One entry (level, start, end, holds_leaves_elsewhere) per cell which has leaves on the
    curve, coarsest level first and along the curve within a level. The cell holds the
    leaves [start, end) of the curve. The flag says that it has leaves of tree 0 which are
    not part of the curve, i.e. which lie along a periodic boundary.
    """

    def ancestors(level, index):
        for coarser in range(level, -1, -1):
            yield (coarser, tuple(i // 3 ** (level - coarser) for i in index))

    intervals = {}
    for position, leaf in enumerate(sequence):
        for cell in ancestors(*leaf):
            start, _ = intervals.setdefault(cell, (position, position + 1))
            intervals[cell] = (start, position + 1)

    on_curve = set(sequence)
    elsewhere = set()
    for level, mask in enumerate(TreeArrays.leaf_masks(weights)):
        for index in np.argwhere(mask & (colours[level] == 0)):
            leaf = (level, tuple(int(i) for i in index))
            if leaf not in on_curve:
                elsewhere.update(ancestors(*leaf))

    return sorted(
        (
            (cell[0], start, end, cell in elsewhere)
            for cell, (start, end) in intervals.items()
        ),
        key=lambda entry: entry[:2],
    )


def _markers(cuts: list[int], start: int, end: int, elsewhere: bool) -> set[int]:
    """!
    Trees which own leaves of a cell

    @param cuts: [int]
      Start of the first chunk, the cuts, and the end of the last chunk. The jth chunk
      belongs to tree j+1, the last one to tree 0.

    @param start: int
      First leaf of the cell along the curve.

    @param end: int
      End of the leaves of the cell.

    @param elsewhere: bool
      The cell has leaves of tree 0 which are not part of the curve.
    """
    number_of_trees = len(cuts) - 1
    first = bisect.bisect_right(cuts, start) - 1
    last = bisect.bisect_left(cuts, end) - 1
    markers = {
        (chunk + 1) % number_of_trees
        for chunk in range(first, last + 1)
        if cuts[chunk] < cuts[chunk + 1]
    }
    if elsewhere:
        markers.add(0)
    return markers


def _move_cuts_out_of_cells(
    cuts: list[int],
    cells: list[tuple[int, int, int, bool]],
    lower: float,
    upper: float,
    optimum: float,
    elsewhere: int,
) -> tuple[list[int], list[int]]:
    """!
    Move cuts to the edges of cells which several trees share

    We run through the cells top down, see _cell_intervals(). A cut within a cell can
    leave it over its left or right edge only. A cell which has cuts inside hence can lose
    the tree in front of its first cut (which moves to the left edge) and the tree behind
    its last cut (which moves to the right edge). We try all combinations of the two and
    take the one which leaves the fewest markers, provided all chunks which change stay
    within [lower, upper]. Among equally good ones, we take the one with the smallest
    largest deviation from the optimum.

    A moved cut sits on the edge of its cell. It is not inside this cell or any of its
    descendants, i.e. it never moves again. A cut moves within a cell only, so it never
    enters a coarser cell or one which has been handled before.

    ## Arguments:

    @param cuts: [int]
      Start of the first chunk, the cuts, and the end of the last chunk.

    @param cells: [(int, int, int, bool)]
      As returned by _cell_intervals(). Their edges have to be admissible cuts, or the
      cells must not have a cut inside.

    @param lower: float
      Smallest admissible chunk.

    @param upper: float
      Largest admissible chunk.

    @param optimum: float
      Number of leaves per tree.

    @param elsewhere: int
      Leaves of the last chunk which are not part of the curve.

    ## Returns:

    The new cuts and the sorted numbers (indices into cuts) of the moved ones.

    """
    cuts = list(cuts)
    moved = set()
    for _, start, end, holds_elsewhere in cells:
        first = bisect.bisect_right(cuts, start, 1, len(cuts) - 1)
        last = bisect.bisect_left(cuts, end, 1, len(cuts) - 1) - 1
        if first > last:
            continue

        best = None
        best_score = (len(_markers(cuts, start, end, holds_elsewhere)), 0.0)
        for left, right in itertools.product(
            [(first, None), (first, start), (first, end)],
            [(last, None), (last, start), (last, end)],
        ):
            candidate = list(cuts)
            for i, position in (left, right):
                if position is not None:
                    candidate[i] = position
            changed = [i for i in {first, last} if candidate[i] != cuts[i]]
            if not changed or any(a > b for a, b in zip(candidate, candidate[1:])):
                continue
            sizes = [
                candidate[chunk + 1]
                - candidate[chunk]
                + (elsewhere if chunk == len(cuts) - 2 else 0)
                for i in changed
                for chunk in (i - 1, i)
            ]
            if not all(max(1.0, lower) <= size <= upper for size in sizes):
                continue
            score = (
                len(_markers(candidate, start, end, holds_elsewhere)),
                max(abs(size - optimum) for size in sizes),
            )
            if score[0] < best_score[0] or (best and score < best_score):
                best, best_score = (candidate, changed), score

        if best:
            cuts = best[0]
            moved.update(best[1])
    return cuts, sorted(moved)


def multiscale_quantised_splitting(
    peano_tree: Tree,
    number_of_subtrees: int,
    maximum_imbalance: float = 0.5,
    verbose=False,
    periodic_BC: list[bool] | None = None,
):
    """!

    Multiscale quantised splitting

    The routine looks at the cells of all levels, so it works on adaptive meshes, too. It
    reduces the number of trees which share a coarse cell (ADR 0007):

    - Cut the leaves along the space-filling curve equidistantly, between the atoms of
      LeavesAlongSFC. Each leaf then has a marker, i.e. the number of its tree.
    - Hand the markers on to the coarser levels: a cell has all markers of its children.
    - Run through the levels top down. For each cell with two or more markers, try to move
      the cuts inside the cell to its edges, such that the cell has fewer markers. All
      chunks next to a moved cut have to stay within (1 plus/minus maximum_imbalance)
      times the optimal size. See _move_cuts_out_of_cells().

    The moved cuts are fixed.

    ## Arguments:

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree to decompose. All leaves belong to tree 0.

    @param number_of_subtrees: int
      Number of trees.

    @param maximum_imbalance: float
      Relative deviation from the optimum which we tolerate.

    @param verbose: bool
      Print the plan.

    @param periodic_BC: [bool] or None
      One flag per axis. Has to match the argument of SplitTrees.split_tree().

    @return ChunkSizes
      Number of leaves per tree. Tree 0 gets the last chunk along the curve.
    """
    # LeavesAlongSFC imports this module
    from . import LeavesAlongSFC

    assert maximum_imbalance >= 0.0, "maximum_imbalance has to be non-negative"
    if number_of_subtrees <= 1:
        return no_split_result(
            f"No splitting requested (number_of_subtrees = {number_of_subtrees})."
        )

    total_leaves = int(peano_tree.number_of_leaves)

    if total_leaves == 0:
        print("No leaf nodes found in subtree 0 to split.")
        return (False, [])

    weights, colours = TreeArrays.read_arrays(peano_tree)
    sequence, atoms, elsewhere = LeavesAlongSFC.leaves_along_curve(
        peano_tree, weights, colours, periodic_BC
    )
    cells = _cell_intervals(weights, sequence, colours)
    # Cuts have to be between two atoms, i.e. we ignore the cells within an atom
    atoms_level = LeavesAlongSFC.atomic_level(peano_tree)
    cells = [cell for cell in cells if cell[0] < atoms_level]

    # Equidistant cuts. Tree j>0 gets the jth chunk, tree 0 the last one
    equidistant = _equidistant_chunks(total_leaves, number_of_subtrees)
    ends = LeavesAlongSFC._atomic_chunk_ends(atoms, equidistant[1:])
    optimum = total_leaves / number_of_subtrees
    initial_cuts = [0] + ends + [len(sequence)]
    cuts, moved = _move_cuts_out_of_cells(
        initial_cuts,
        cells,
        optimum * (1.0 - maximum_imbalance),
        optimum * (1.0 + maximum_imbalance),
        optimum,
        elsewhere,
    )

    chunks = [right - left for left, right in zip(cuts[:-1], cuts[1:])]
    chunks[-1] += elsewhere
    decomposition = chunks[-1:] + chunks[:-1]
    fixed_ends = [cuts[i] for i in moved]

    if verbose:
        for name, plan in (("equidistant", initial_cuts), ("final", cuts)):
            shared = Counter(
                level
                for level, start, end, holds_elsewhere in cells
                if len(_markers(plan, start, end, holds_elsewhere)) > 1
            )
            print(f"Cells shared between trees per level ({name}): {dict(shared)}")
        print(f"Fixed cuts: {fixed_ends}")
        print(f"Decomposition plan: {decomposition}")

    return ChunkSizes(decomposition, fixed_ends=fixed_ends)
