# This file is part of the Peano project. For conditions of distribution and
# use, please see the copyright notice at www.peano-framework.org
"""!

Third pass of the quantised decomposition: multiscale tree topology (chains of partitions)

See the ADR toolbox/loadbalancing/adrs/0003. After the bottom-up propagation, each tree is
a union of few root cells, and tree 0 hands over all of them. If a sequence of trees
holds exactly the leaves of one coarse cell c (the trees of i_1 3^(kd), i_2 3^(kd), ...
leaves whose sum is a multiple of 3^((k+1)d), along the space-filling curve), tree 0 does
not have to fork all of them. It can fork a single tree, the head of the chain, which owns c as one cell.
This tree unfolds together with the mesh and splits the other trees of the chain off
once their cells exist: The tree topology over the ranks is no longer flat.

The colouring encodes the topology. The cell c and all cells below c which hold
leaves of several trees get the number of the head. The cells of the other trees then are
roots below a cell of the head, and extract_split_plan() names the head as their parent.

Chains nest: Within the cell of a chain, the trees of a smaller cell can form a chain of their own,
and the head of the outer chain forks the head of the inner one.

"""

from dataclasses import dataclass, field

import numpy as np

from ..Tree import Tree
from . import TreeArrays
from .BottomUpPropagation import bottom_up_propagation


@dataclass
class Chain:
    """!
    A cell whose leaves belong to a few trees only, and which is forked as one cell

    @param level: int
      Level of the cell c.

    @param coordinates: tuple
      Coordinates of c on this level.

    @param head: int
      Tree which owns c, and which forks the other trees of the chain.

    @param trees: [int]
      All trees which hold leaves in c, the head included.

    @param nested: [Chain]
      Maximal chains within c. Their head belongs to the trees of this chain, too.
    """

    level: int
    coordinates: tuple
    head: int
    trees: list
    nested: list = field(default_factory=list)


def _ancestor(level: int, coordinates, target_level: int) -> tuple:
    """! Coordinates of the ancestor of a cell on a coarser level"""
    factor = 3 ** (level - target_level)
    return tuple(int(c) // factor for c in coordinates)


def _lowest_common_cell(leaves: list) -> tuple:
    """!
    Smallest cell which holds all leaves of a tree

    @param leaves: [(level, coordinates)]
      Leaves of the tree.

    @return (level, coordinates)
      The level is -1 if the leaves have no common ancestor, i.e. if the tree is not
      within a cell of level 0.
    """
    finest_common = min(level for level, _ in leaves)
    for target_level in range(finest_common, -1, -1):
        ancestors = {
            _ancestor(level, coordinates, target_level) for level, coordinates in leaves
        }
        if len(ancestors) == 1:
            return target_level, next(iter(ancestors))
    return -1, ()


def _contains(level: int, coordinates, inner_level: int, inner_coordinates) -> bool:
    """! Does the cell contain the (other) cell, which may be the cell itself?"""
    return inner_level >= level and _ancestor(
        inner_level, inner_coordinates, level
    ) == tuple(coordinates)


def _trees_below(level: int, coordinates, leaf_mask, colours) -> dict:
    """! Number of leaves of each tree below a cell (the cell itself counts if it is a leaf)"""
    result: dict[int, int] = {}
    for finer in range(level, len(colours)):
        width = 3 ** (finer - level)
        block = tuple(slice(c * width, (c + 1) * width) for c in coordinates)
        numbers, counts = np.unique(
            colours[finer][block][leaf_mask[finer][block]], return_counts=True
        )
        for number, count in zip(numbers, counts):
            result[int(number)] = result.get(int(number), 0) + int(count)
    return result


def _is_tree_topology(weights, colours) -> bool:
    """!
    Do the trees of a colouring form a tree?

    ## Arguments:

    @param weights: [numpy.ndarray]
      As returned by TreeArrays.read_arrays().

    @param colours: [numpy.ndarray]
      Colouring to check, as returned by TreeArrays.read_arrays().

    ## Returns:

    True if all roots of each tree (cells whose parent has another colour) have parents of one
    and the same colour, i.e. each tree has exactly one parent tree, and if the parents of each
    tree lead to tree 0.
    """
    parents: dict[int, int] = {}
    for level in range(1, len(weights)):
        parent_colours = colours[level - 1]
        for axis in range(parent_colours.ndim):
            parent_colours = np.repeat(parent_colours, 3, axis=axis)
        root = (
            (weights[level] == 1)
            & (colours[level] != parent_colours)
            & (colours[level] > 0)
        )
        pairs = np.unique(
            np.stack([colours[level][root], parent_colours[root]], axis=1), axis=0
        )
        for tree, parent in pairs.tolist():
            if parents.setdefault(tree, parent) != parent:
                return False
    # The roots on level 0 are children of tree 0
    for tree in np.unique(colours[0][(weights[0] == 1) & (colours[0] > 0)]).tolist():
        if parents.setdefault(tree, 0) != 0:
            return False
    for tree in parents:
        seen = set()
        while tree != 0:
            if tree in seen:
                return False
            seen.add(tree)
            tree = parents.get(tree, 0)
    return True


def adopt_mixed_cells(peano_tree: Tree) -> int:
    """!
    Let one tree of a mixed cell become the parent of the others

    The bottom-up propagation gives a cell with the leaves of several trees to tree 0. If
    tree 0 holds none of these leaves, it is no parent of the trees in this cell by necessity:
    One of them can own the cell, and the roots of the others then lie below a cell of this tree.
    The routine runs from the finest to the coarsest level. In a cell which still has colour 0
    and holds leaves of at least two trees but none of tree 0, it picks the tree with most leaves
    in the cell (the smaller number wins a tie) as head and colours the cell with it. The other mixed
    cells below an adopted cell go to the head, too.

    The trees have to form a tree afterwards (_is_tree_topology()). A head is vetoed if, with its
    colour in this cell, a tree has roots below two different trees, e.g. because it has cells
    both inside and outside of the cell, or becomes its own ancestor. The routine then tries the
    next tree of the cell. If all are vetoed, the cell stays with tree 0.

    The head of a coarse cell forks before the siblings which fork on finer levels, even if its cells
    lie later along the curve: SplitPlan.curve_order_violations() then reports the plan (see ADR 0003).
    Cells which hold leaves of tree 0 stay with tree 0, which is the parent already.

    ## Arguments:

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree after the bottom-up propagation (modified in place).

    ## Returns:

    Number of cells which have been given to a tree.
    """
    weights, colours = TreeArrays.read_arrays(peano_tree)
    leaf_mask = TreeArrays.leaf_masks(weights)
    adopted = 0
    for level in range(len(weights) - 1, -1, -1):
        candidates = weights[level] == 1
        candidates &= ~leaf_mask[level]
        candidates &= colours[level] == 0
        for index in np.argwhere(candidates):
            index = tuple(int(i) for i in index)
            leaves = _trees_below(level, index, leaf_mask, colours)
            if len(leaves) < 2 or 0 in leaves:
                continue
            for head in sorted(leaves, key=lambda tree: (-leaves[tree], tree)):
                proposal = [colour.copy() for colour in colours]
                proposal[level][index] = head
                for finer in range(level + 1, len(weights)):
                    width = 3 ** (finer - level)
                    block = tuple(slice(c * width, (c + 1) * width) for c in index)
                    inner = (
                        (weights[finer][block] == 1)
                        & ~leaf_mask[finer][block]
                        & (proposal[finer][block] == 0)
                    )
                    proposal[finer][block][inner] = head
                if not _is_tree_topology(weights, proposal):
                    continue
                colours = proposal
                adopted += 1
                break
    if adopted > 0:
        TreeArrays.write_colours(peano_tree, weights, colours)
    return adopted


def multiscale_tree_topology(
    peano_tree: Tree, minimum_chain_length: int = 2, adopt_cells: bool = True
) -> list[Chain]:
    """!
    Find the chains of the multiscale tree topology and give the cells of a chain to its head

    A cell c forms a chain if

    - all leaves below c belong to trees other than tree 0,
    - none of these trees has a leaf outside of c, and
    - it holds leaves of at least minimum_chain_length trees.

    The routine picks the maximal such cells, and in each of them the maximal chains
    which are nested. The head of a chain is a tree of the chain which does not
    belong to a nested chain. If all trees belong to nested chains, c is no chain:
    A head without cells of its own is not a tree. In the cell c of a chain, all cells which hold the leaves
    of several trees, and which are not part of a nested chain, get the number of the head.
    This colouring makes the head the parent of the other trees. The routine runs
    the bottom-up propagation first if the tree has not been coloured yet, as only the complete blocks of
    this colouring are root cells.

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree after the distribution of the leaves (modified in place).

    @param minimum_chain_length: int
      Smallest number of trees which a chain has to join.

    @param adopt_cells: bool
      Run adopt_mixed_cells() afterwards, i.e. let a tree of each remaining mixed cell become
      the parent of the other trees there.

    @return [Chain]
      The maximal chains (the nested ones are attached to them).
    """
    bottom_up_propagation(peano_tree)
    chains = _find_chains(peano_tree, minimum_chain_length)
    if adopt_cells:
        adopt_mixed_cells(peano_tree)
    return chains


def _find_chains(peano_tree: Tree, minimum_chain_length: int) -> list[Chain]:
    """! Find the chains and colour their cells, see multiscale_tree_topology()"""

    weights, colours = TreeArrays.read_arrays(peano_tree)
    leaf_mask = TreeArrays.leaf_masks(weights)
    leaf_counts = TreeArrays.leaf_counts_below(weights)

    leaves_of_tree: dict[int, list] = {}
    for level, mask in enumerate(leaf_mask):
        for index in np.argwhere(mask & (colours[level] > 0)):
            index = tuple(int(i) for i in index)
            leaves_of_tree.setdefault(int(colours[level][index]), []).append(
                (level, index)
            )

    common_cell = {
        tree: _lowest_common_cell(leaves) for tree, leaves in leaves_of_tree.items()
    }
    number_of_leaves = {tree: len(leaves) for tree, leaves in leaves_of_tree.items()}
    trees_with_cell = [tree for tree, (level, _) in common_cell.items() if level >= 0]

    candidates = set()
    for tree in trees_with_cell:
        level, coordinates = common_cell[tree]
        for coarser in range(level + 1):
            candidates.add((coarser, _ancestor(level, coordinates, coarser)))

    valid = {}
    for level, coordinates in candidates:
        inside = [
            tree
            for tree in trees_with_cell
            if _contains(level, coordinates, *common_cell[tree])
        ]
        if len(inside) < minimum_chain_length:
            continue
        if sum(number_of_leaves[tree] for tree in inside) == int(
            leaf_counts[level][coordinates]
        ):
            valid[(level, coordinates)] = sorted(inside)

    # From the finest to the coarsest cell: which valid cells are chains, and what do they nest?
    chains: dict[tuple, Chain] = {}
    uncontained: list[tuple] = []
    for key in sorted(valid, key=lambda key: -key[0]):
        level, coordinates = key
        nested = [
            other
            for other in uncontained
            if other[0] > level and _contains(level, coordinates, *other)
        ]
        covered = {tree for other in nested for tree in chains[other].trees}
        heads = [tree for tree in valid[key] if tree not in covered]
        if not heads:
            continue
        head = max(heads, key=lambda tree: (number_of_leaves[tree], -tree))
        chains[key] = Chain(
            level, coordinates, head, valid[key], [chains[other] for other in nested]
        )
        uncontained = [other for other in uncontained if other not in nested] + [key]

    if not chains:
        return []

    # The deepest chain owns a cell. Coarser chains own what is not owned by a finer one.
    owner = [np.full(weight.shape, -1, dtype=np.int64) for weight in weights]
    ordered = sorted(chains, key=lambda key: key[0])
    for number, (level, coordinates) in enumerate(ordered):
        for finer in range(level, peano_tree._max_level):
            width = 3 ** (finer - level)
            block = tuple(slice(c * width, (c + 1) * width) for c in coordinates)
            owner[finer][block] = number

    # Cells which hold the leaves of several trees
    smallest = [None] * len(weights)
    largest = [None] * len(weights)
    for level in range(len(weights) - 1, -1, -1):
        low = np.where(leaf_mask[level], colours[level], np.iinfo(np.int64).max)
        high = np.where(leaf_mask[level], colours[level], TreeArrays.NoColour)
        if level < len(weights) - 1:
            child_low = TreeArrays.children_view(smallest[level + 1]).min(axis=-1)
            child_high = TreeArrays.children_view(largest[level + 1]).max(axis=-1)
            low = np.minimum(low, child_low)
            high = np.maximum(high, child_high)
        smallest[level] = low
        largest[level] = high

    for number, key in enumerate(ordered):
        head = chains[key].head
        for level in range(len(weights)):
            mixed = (
                (weights[level] == 1)
                & (owner[level] == number)
                & (smallest[level] != largest[level])
            )
            colours[level][mixed] = head

    TreeArrays.write_colours(peano_tree, weights, colours)
    return [chains[key] for key in uncontained]
