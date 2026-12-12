# This file is part of the ExaHyPE2 project. For conditions of decomposition and
# use, please see the copyright notice at www.peano-framework.org

import math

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
    balance_neighbours: bool = True,
):
    """!

    Equidistant splitting

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree to decompose. Only its number of leaves is used.

    @param number_of_subtrees: int
      Number of trees.

    @param verbose: bool
      Print the plan.

    @param balance_neighbours: bool
      Move cells between neighbouring trees afterwards, see NeighbourBalancing.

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

    return ChunkSizes(decomposition, balance_neighbours)


class LevelWiseDecomposition(ChunkSizes):
    """!

    Number of leaves per tree of the level-wise bottom-up decomposition

    The type tells
    LeavesAlongSFC.distribute_leaves_along_sfc() to hand out the leaves level by level.

    """


def level_wise_bottom_up_splitting(
    peano_tree: Tree,
    number_of_subtrees: int,
    verbose=False,
    balance_neighbours: bool = True,
):
    """!

    Level-wise bottom-up splitting

    The trees are filled level by level, starting with the finest one. Tree j>0 gets up to
    as many leaves as with the equidistant splitting, but all of them from one level. If a
    level runs out of leaves, tree j remains smaller, and tree j+1 starts on the next coarser
    level. The sizes do not grow to make up for this: tree 0 takes the rest, i.e. it can be
    bigger than the others and can span several levels. See the ADR
    toolbox/loadbalancing/adrs/0004.

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree to decompose. All leaves belong to tree 0.

    @param number_of_subtrees: int
      Number of trees.

    @param verbose: bool
      Print the plan.

    @param balance_neighbours: bool
      Move cells between neighbouring trees afterwards, see NeighbourBalancing. Trees
      still hold leaves of one level only (tree 0 aside) but they can grow beyond the
      equidistant size.

    @return LevelWiseDecomposition
      Number of leaves per tree.
    """
    equidistant = equidistant_splitting(
        peano_tree, number_of_subtrees, balance_neighbours=balance_neighbours
    )
    if number_of_subtrees <= 1 or peano_tree.number_of_leaves == 0:
        return equidistant

    weights, _ = TreeArrays.read_arrays(peano_tree)
    leaves_per_level = [int(mask.sum()) for mask in TreeArrays.leaf_masks(weights)]

    decomposition = []
    for size in equidistant[1:]:
        while leaves_per_level and leaves_per_level[-1] == 0:
            leaves_per_level.pop()
        chunk = min(size, leaves_per_level[-1]) if leaves_per_level else 0
        if chunk > 0:
            leaves_per_level[-1] -= chunk
        decomposition.append(chunk)
    decomposition.insert(0, int(peano_tree.number_of_leaves) - sum(decomposition))

    if verbose:
        print(f"Decomposition plan: {decomposition}")

    return LevelWiseDecomposition(decomposition, balance_neighbours)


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


def quantised_chunk_sizes(
    number_of_leaves: int,
    number_of_subtrees: int,
    dimension: int,
    maximum_imbalance: float = 0.1,
    optimum: float | None = None,
    offset: int = 0,
) -> ChunkSizes:
    """!

    Chunk sizes of the quantised decomposition

    A cut at a multiple of @f$ 3^{kd} @f$ along the space-filling curve of a regular mesh is a
    face of a cell which is @f$ k @f$ levels above the leaves. The bigger @f$ k @f$, the coarser
    the cells which the trees on both sides own as a whole. The routine therefore moves the cuts
    onto the coarsest multiples which the balance allows:

    - Start with the equidistant cuts, i.e. chunks of @f$ n @f$ leaves (the optimum).
    - Take the smallest @f$ k @f$ with @f$ n \\leq 3^{kd} @f$.
    - Run through the cuts along the curve. Move each cut to a multiple of @f$ 3^{kd} @f$ if
      both chunks next to it then remain within the window
      @f$ [(1-\\epsilon) n, (1+\\epsilon) n] @f$ of maximum_imbalance @f$ \\epsilon @f$. Of
      these multiples, take the closest one. A cut which has been moved (or already sits on a
      multiple) stays for good.
    - Decrement @f$ k @f$ and repeat with the remaining cuts, down to @f$ k=1 @f$.

    With maximum_imbalance=0, the outcome is the equidistant decomposition.

    ## Arguments:

    @param number_of_leaves: int
      Number of leaves to hand out.

    @param number_of_subtrees: int
      Number of chunks.

    @param dimension: int
      Spatial dimension d.

    @param maximum_imbalance: float
      Largest relative deviation of a chunk from the optimum which a moved cut may create.
      0.1 means ten percent.

    @param optimum: float or None
      Number of leaves per tree which the window refers to. None means number_of_leaves /
      number_of_subtrees. Set it if the leaves are only a section of a mesh.

    @param offset: int
      Position of the first leaf along the curve. The multiples refer to the positions along
      the whole curve.

    ## Returns:

    Sizes of the chunks in the order along the curve. Its fixed_ends are the cuts which have
    been moved onto a multiple, as positions relative to the first leaf.
    """
    assert maximum_imbalance >= 0.0, "maximum_imbalance has to be non-negative"
    if optimum is None:
        optimum = number_of_leaves / number_of_subtrees
    lower = max(1.0, optimum * (1.0 - maximum_imbalance))
    upper = optimum * (1.0 + maximum_imbalance)

    cuts = [offset]
    for size in _equidistant_chunks(number_of_leaves, number_of_subtrees):
        cuts.append(cuts[-1] + size)

    largest_exponent = 0
    while 3 ** (dimension * largest_exponent) < optimum:
        largest_exponent += 1

    fixed = set()
    for exponent in range(largest_exponent, 0, -1):
        step = 3 ** (dimension * exponent)
        for i in range(1, number_of_subtrees):
            if i in fixed:
                continue
            # Positions of this cut for which both adjacent chunks are within the window
            first = max(cuts[i - 1] + lower, cuts[i + 1] - upper)
            last = min(cuts[i - 1] + upper, cuts[i + 1] - lower)
            first_multiple = math.ceil(first / step)
            last_multiple = math.floor(last / step)
            if first_multiple <= last_multiple:
                nearest = min(max(round(cuts[i] / step), first_multiple), last_multiple)
                cuts[i] = nearest * step
                fixed.add(i)

    return ChunkSizes(
        [right - left for left, right in zip(cuts[:-1], cuts[1:])],
        fixed_ends=[cuts[i] - offset for i in sorted(fixed)],
    )


def quantised_splitting(
    peano_tree: Tree,
    number_of_subtrees: int,
    maximum_imbalance: float = 0.2,
    verbose=False,
    balance_neighbours: bool = True,
):
    """!

    Quantised splitting

    This is the first pass of the quantised decomposition (see the ADR
    toolbox/loadbalancing/adrs/0003). It cuts the space-filling curve equidistantly and then
    moves the cuts onto multiples of @f$ 3^{kd} @f$ leaves, the coarsest ones first, as far as
    maximum_imbalance allows. The details are in quantised_chunk_sizes(). The moved cuts are
    fixed, i.e. the post-smoothing does not move them again.

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree to decompose. Only its number of leaves is used.

    @param number_of_subtrees: int
      Number of trees.

    @param maximum_imbalance: float
      Relative deviation from the optimum which we tolerate for the quantised chunks.

    @param verbose: bool
      Print the plan.

    @param balance_neighbours: bool
      Move cells between neighbouring trees afterwards, see NeighbourBalancing.

    @return ChunkSizes
      Number of leaves per tree. Tree 0 gets the last chunk along the curve.
    """
    if number_of_subtrees <= 1:
        return no_split_result(
            f"No splitting requested (number_of_subtrees = {number_of_subtrees})."
        )

    total_leaves = int(peano_tree.number_of_leaves)

    if total_leaves == 0:
        print("No leaf nodes found in subtree 0 to split.")
        return (False, [])

    chunks = quantised_chunk_sizes(
        total_leaves, number_of_subtrees, peano_tree._dimension, maximum_imbalance
    )
    # Tree j>0 gets the jth chunk along the curve, tree 0 the last one
    decomposition = chunks[-1:] + chunks[:-1]
    assert sum(decomposition) == total_leaves, "{} vs {}".format(
        sum(decomposition), total_leaves
    )

    if verbose:
        print(
            f"Splitting tree '{peano_tree._name}' into "
            f"{number_of_subtrees} subtrees (quantised, maximum imbalance {maximum_imbalance})"
        )
        print(f"Found {total_leaves} leaf nodes across all levels for decomposition")
        print(
            f"Target decomposition: {total_leaves / number_of_subtrees} leaves per subtree"
        )
        print(f"Fixed cuts: {chunks.fixed_ends}")
        print(f"Decomposition plan: {decomposition}")

    return ChunkSizes(decomposition, balance_neighbours, chunks.fixed_ends)


def _cuts_onto_transitions(
    cuts: list[int], transitions: list[int], lower: float, upper: float, elsewhere: int
) -> tuple[list[int], list[int]]:
    """!
    Move the cuts of all chunks which span a resolution transition onto a transition

    We run through the chunks along the curve and try to move the left and the right cut of
    each chunk which has a transition inside. The candidates are the transitions for which
    both chunks next to the cut stay within [lower, upper]. Among them, we take the one which
    borders the longest stretch of a single resolution, and the closest one if there are
    several. The cut then is fixed, i.e. does not move again. Without a candidate, the cut
    stays where it is and is not fixed.

    The closest transition would not do: A refined region is full of small coarse gaps, and
    a cut would end up at one of them instead of the boundary of the region.

    ## Arguments:

    @param cuts: [int]
      Start of the first chunk, the cuts, and the end of the last chunk.

    @param transitions: [int]
      Sorted positions along the curve where the resolution changes.

    @param lower: float
      Smallest admissible chunk.

    @param upper: float
      Largest admissible chunk.

    @param elsewhere: int
      Leaves of the last chunk which are not part of the curve.

    ## Returns:

    The new cuts and the sorted numbers (indices into cuts) of the fixed ones.

    """
    ends_of_stretches = [0] + transitions + [cuts[-1]]
    stretch = {
        transition: max(transition - before, after - transition)
        for before, transition, after in zip(
            ends_of_stretches, transitions, ends_of_stretches[2:]
        )
    }
    spanning = [
        chunk
        for chunk, (left, right) in enumerate(zip(cuts[:-1], cuts[1:]))
        if any(left < transition < right for transition in transitions)
    ]
    cuts = list(cuts)
    fixed = set()
    for chunk in spanning:
        for i in (chunk, chunk + 1):
            if i == 0 or i == len(cuts) - 1 or i in fixed:
                continue
            tail = elsewhere if i + 1 == len(cuts) - 1 else 0
            candidates = [
                transition
                for transition in transitions
                if all(
                    size >= 1 and lower <= size <= upper
                    for size in (
                        transition - cuts[i - 1],
                        cuts[i + 1] - transition + tail,
                    )
                )
            ]
            if candidates:
                cuts[i] = max(
                    candidates,
                    key=lambda transition: (
                        stretch[transition],
                        -abs(transition - cuts[i]),
                    ),
                )
                fixed.add(i)
    return cuts, sorted(fixed)


def multiscale_quantised_splitting(
    peano_tree: Tree,
    number_of_subtrees: int,
    maximum_imbalance: float = 0.5,
    verbose=False,
    balance_neighbours: bool = True,
    periodic_BC: list[bool] | None = None,
):
    """!

    Multiscale quantised splitting

    A variant of quantised_splitting() for adaptive meshes. quantised_splitting() knows the
    number of leaves only, so its trees can straddle a change of the resolution although a cut
    onto it would be affordable. This variant:

    - Start with the equidistant cuts along the space-filling curve.
    - For each chunk which spans a resolution transition, move its left and right cut onto a
      transition such that the chunks next to the cut remain within (1 plus/minus
      maximum_imbalance) times the optimal size. Among these transitions, take the one which
      borders the longest stretch of a single resolution. These cuts are fixed.
    - A cut remains fixed only if most leaves of the two chunks next to it differ in their
      level, see LeavesAlongSFC.ends_on_transitions(). A cut at a few coarse cells within a
      refined region hence is not fixed.
    - Each section between two fixed cuts keeps its number of trees and is split with
      quantised_chunk_sizes(), where the admissible window still refers to the optimum of the
      whole mesh.

    The multiples of quantised_chunk_sizes() refer to the positions along the whole curve,
    and the cuts which it moves are fixed, too.

    ## Arguments:

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree to decompose. All leaves belong to tree 0.

    @param number_of_subtrees: int
      Number of trees.

    @param maximum_imbalance: float
      Relative deviation from the optimum which we tolerate.

    @param verbose: bool
      Print the plan.

    @param balance_neighbours: bool
      Move the cuts which are not fixed afterwards, see NeighbourBalancing.

    @param periodic_BC: [bool] or None
      One flag per axis. Has to match the argument of SplitTrees.split_tree().

    @return ChunkSizes
      Number of leaves per tree. Tree 0 gets the last chunk along the curve.
    """
    # LeavesAlongSFC imports this module
    from . import LeavesAlongSFC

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
    # Cuts have to be between two atoms
    transitions = [
        i
        for i in range(1, len(sequence))
        if sequence[i][0] != sequence[i - 1][0] and atoms[i] != atoms[i - 1]
    ]

    # Equidistant cuts. Tree j>0 gets the jth chunk, tree 0 the last one
    equidistant = _equidistant_chunks(total_leaves, number_of_subtrees)
    ends = LeavesAlongSFC._atomic_chunk_ends(atoms, equidistant[1:])
    optimum = total_leaves / number_of_subtrees
    cuts, fixed = _cuts_onto_transitions(
        [0] + ends + [len(sequence)],
        transitions,
        optimum * (1.0 - maximum_imbalance),
        optimum * (1.0 + maximum_imbalance),
        elsewhere,
    )
    on_transitions = set(LeavesAlongSFC.ends_on_transitions(sequence, cuts[1:-1]))
    fixed = [i for i in fixed if cuts[i] in on_transitions]

    chunks = []
    fixed_ends = [cuts[i] for i in fixed]
    sections = [0] + fixed + [number_of_subtrees]
    for first, last in zip(sections[:-1], sections[1:]):
        leaves = cuts[last] - cuts[first]
        if last == number_of_subtrees:
            leaves += elsewhere
        section = quantised_chunk_sizes(
            leaves,
            last - first,
            peano_tree._dimension,
            maximum_imbalance,
            optimum,
            offset=cuts[first],
        )
        chunks += section
        fixed_ends += [cuts[first] + end for end in section.fixed_ends]

    decomposition = chunks[-1:] + chunks[:-1]
    fixed_ends.sort()

    if verbose:
        print(f"Found {len(transitions)} resolution transitions")
        print(f"Fixed cuts: {fixed_ends}")
        print(f"Decomposition plan: {decomposition}")

    return ChunkSizes(decomposition, balance_neighbours, fixed_ends)
