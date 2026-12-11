# This file is part of the Peano project. For conditions of distribution and
# use, please see the copyright notice at www.peano-framework.org
"""!

Distribute the leaves along Peano's space-filling curve in the order in which Peano forks the trees

See the ADR toolbox/loadbalancing/adrs/0003. If a tree forks early, it does not get the cells of the
offline plan but the next cells along the curve: Hardcoded issues its splits in the order of the list,
and each split hands the first cells of the splitting tree along the curve (as the mesh looks at the time of the split) to the new
tree. The plan only predicts what happens if it hands out the leaves in the same way: Tree 1 gets the
first chunk of the curve, tree 2 the second one and so forth, and tree 0 keeps the rest.

The routine also solves a problem of adaptive meshes: Peano forks a tree before the adaptivity criterion has
refined the mesh. The new tree receives a number of cells of the regular mesh, and it can only unfold
into the leaves of the plan if the plan cuts the mesh between these cells. We call the cells of the
finest level which is complete (all cells exist) atomic and let the chunks begin and end between atoms. A chunk
then consists of whole atoms and still balances the leaves, as the atoms carry their leaves along as weight.

The level-wise bottom-up decomposition uses the same curve, but it exhausts the finest level before it
continues with the next coarser one (see distribute_leaves_along_sfc()).

"""

from collections import Counter

import numpy as np

from ..Tree import Tree
from . import TreeArrays
from . import NeighbourBalancing
from .Decomposition import ChunkSizes, LevelWiseDecomposition
from .SFC import Cartesian_to_Peano_2d, Cartesian_to_Peano_3d


def _along_periodic_boundary(level: int, coordinates, periodic_BC) -> bool:
    if periodic_BC is None:
        return False
    size = 3 ** (level + 1)
    return any(
        is_periodic and (coordinate == 0 or coordinate == size - 1)
        for coordinate, is_periodic in zip(coordinates, periodic_BC)
    )


def atomic_level(peano_tree: Tree) -> int:
    """!
    Finest level on which all cells exist

    The cells of this level are the atoms of the decomposition. Level 0 is the coarsest.
    If not even the coarsest level is complete, we return 0.

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree.
    """
    weights, _ = TreeArrays.read_arrays(peano_tree)
    result = 0
    for level, weight in enumerate(weights):
        if (weight == 1).all():
            result = level
    return result


def leaves_along_curve(
    peano_tree: Tree,
    weights,
    colours,
    periodic_BC: list[bool] | None = None,
    atomic_cells: bool = True,
):
    """!
    Leaves of tree 0 in their order along the space-filling curve

    ## Arguments:

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree.

    @param weights: [numpy array]
      As returned by TreeArrays.read_arrays().

    @param colours: [numpy array]
      As returned by TreeArrays.read_arrays().

    @param periodic_BC: [bool] or None
      One flag per axis. The leaves along periodic boundaries are not part of the curve.

    @param atomic_cells: bool
      The atom of a leaf is its ancestor on the finest complete level. Otherwise, each leaf
      is its own atom.

    ## Returns:

    The leaves as (level, index), the atom of each of these leaves, and the number of
    leaves of tree 0 which are not part of the curve.

    """
    dimension = peano_tree._dimension
    maximum_level = peano_tree._max_level
    to_peano = Cartesian_to_Peano_2d if dimension == 2 else Cartesian_to_Peano_3d
    leaf_masks = TreeArrays.leaf_masks(weights)
    atoms_level = atomic_level(peano_tree) if atomic_cells else None

    keys = []
    leaves = []
    for level, mask in enumerate(leaf_masks):
        for index in np.argwhere(mask & (colours[level] == 0)):
            index = tuple(int(i) for i in index)
            size = 3 ** (level + 1)
            key = to_peano(index, size) * 3 ** (dimension * (maximum_level - 1 - level))
            keys.append(key)
            leaves.append((level, index))

    order = np.argsort(np.array(keys, dtype=object), kind="stable")
    leaves_elsewhere = 0
    sequence = []
    atom_of_leaf = []
    for position in order:
        level, index = leaves[position]
        if _along_periodic_boundary(level, index, periodic_BC):
            leaves_elsewhere += 1
            continue
        sequence.append((level, index))
        if atoms_level is None or level <= atoms_level:
            atom_of_leaf.append((level, index))
        else:
            atom_of_leaf.append(
                (atoms_level, tuple(i // 3 ** (level - atoms_level) for i in index))
            )
    return sequence, atom_of_leaf, leaves_elsewhere


def _atomic_chunk_ends(atom_of_leaf, chunks) -> list[int]:
    """!
    End of each chunk, moved to the closest boundary between two atoms

    @param atom_of_leaf: list
      Atom of each leaf along the curve.

    @param chunks: [int]
      Prescribed number of leaves per chunk.
    """
    atom_ends = []
    for position, atom in enumerate(atom_of_leaf):
        if position == len(atom_of_leaf) - 1 or atom_of_leaf[position + 1] != atom:
            atom_ends.append(position + 1)
    boundaries = np.array([0] + atom_ends)

    ends = []
    previous = 0
    cumulative = 0
    for chunk in chunks:
        cumulative += chunk
        nearest = int(np.abs(boundaries - cumulative).argmin())
        end = max(int(boundaries[nearest]), previous)
        end = min(end, len(atom_of_leaf))
        ends.append(end)
        previous = end
    return ends


def _level_wise_chunk_ends(sequence, chunks) -> list[int]:
    """!
    End of each chunk if no chunk may cross the boundary between two levels

    @param sequence: [(int, tuple)]
      Leaves as (level, index), sorted by level.

    @param chunks: [int]
      Largest number of leaves per chunk.
    """
    ends = []
    start = 0
    for chunk in chunks:
        end = start
        while (
            end < len(sequence)
            and end - start < chunk
            and sequence[end][0] == sequence[start][0]
        ):
            end += 1
        ends.append(end)
        start = end
    return ends


def _predominant_level(leaves):
    """!
    Level which most of the leaves have, or None without leaves

    The finer level wins a tie.

    @param leaves: [(int, tuple)]
      Leaves as (level, index).
    """
    counts = Counter(level for level, _ in leaves)
    return max(counts, key=lambda level: (counts[level], level), default=None)


def ends_on_transitions(sequence, ends) -> list[int]:
    """!
    Chunk ends which sit on a resolution transition

    The leaves left and right of such an end have different levels, and so have most leaves
    of the two chunks which meet there. The first condition alone is not enough: the curve
    leaves a refined region for a few coarse cells and comes back, which is no boundary
    between two resolutions.

    ## Arguments:

    @param sequence: [(int, tuple)]
      Leaves as (level, index) in the order in which they are handed out.

    @param ends: [int]
      End of each chunk but the last one.
    """
    cuts = [0] + list(ends) + [len(sequence)]
    return [
        cut
        for left, cut, right in zip(cuts, cuts[1:], cuts[2:])
        if 0 < cut < len(sequence)
        and sequence[cut - 1][0] != sequence[cut][0]
        and _predominant_level(sequence[left:cut])
        != _predominant_level(sequence[cut:right])
    ]


def _block_of(cell, dimension: int):
    """!
    Cell NeighbourBalancing.BLOCK_LEVEL levels above a cell, as (level, index)

    @param cell: (int, tuple)
      Level and index of the cell.

    @param dimension: int
      Spatial dimension.
    """
    level, index = cell
    block_level = max(level - NeighbourBalancing.BLOCK_LEVEL, 0)
    return (
        block_level,
        tuple(i // 3 ** (level - block_level) for i in index[:dimension]),
    )


def _balance_chunk_ends(
    ends,
    cells,
    dimension: int,
    level_wise: bool,
    cells_of_tree_0_elsewhere: int,
    fixed_ends=(),
):
    """!
    Post-smooth the chunk ends, see NeighbourBalancing.balance_neighbouring_chunks()

    @param ends: [int]
      End of each chunk of the trees 1, 2, ...

    @param cells: [(int, tuple)]
      Per leaf along the curve, the cell between which the decomposition cuts, i.e. the
      atom or, for a level-wise decomposition, the leaf itself.

    @param dimension: int
      Spatial dimension.

    @param level_wise: bool
      The cuts must not cross the boundary between two levels.

    @param cells_of_tree_0_elsewhere: int
      Cells of tree 0 which are not part of the curve.

    @param fixed_ends: [int]
      Ends which must not move.
    """
    keys = [(cell[0], _block_of(cell, dimension)) for cell in cells]
    boundaries = (
        [0] + [i for i in range(1, len(keys)) if keys[i] != keys[i - 1]] + [len(keys)]
    )
    barriers = (
        [i for i in range(1, len(cells)) if cells[i][0] != cells[i - 1][0]]
        if level_wise
        else []
    )
    return NeighbourBalancing.balance_neighbouring_chunks(
        ends,
        boundaries,
        len(cells),
        barriers=barriers + list(fixed_ends),
        cells_of_last_chunk_elsewhere=cells_of_tree_0_elsewhere,
    )


def distribute_leaves_along_sfc(
    peano_tree: Tree,
    decomposition,
    periodic_BC: list[bool] | None = None,
    atomic_cells: bool = True,
    align_with_coarse_cells: bool = False,
) -> tuple[bool, list[int]]:
    """!
    Hand the leaves of tree 0 out in chunks along the space-filling curve

    Tree j with j>0 gets the jth chunk of the curve, and tree 0 keeps the rest, i.e. the tail of the
    curve, and the leaves along periodic boundaries, which Peano never hands out. The size of a chunk is the size of the decomposition, i.e. tree 0 receives
    what the decomposition prescribes for tree 0 in total only if the leaves along the periodic
    boundaries are not counted twice. The chunks end between atoms (see atomic_level()) if atomic_cells holds: The
    end of a chunk is the boundary between two atoms which is closest to the prescribed end. Without
    atomic cells, a chunk ends after exactly the prescribed number of leaves.

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree to update (modified in place). All leaves belong to tree 0.

    @param decomposition: [int]
      Number of leaves per tree. With a Decomposition.LevelWiseDecomposition, the routine runs along
      the curve level by level, from the finest to the coarsest level, and no tree but tree 0
      gets leaves of two levels. If it is a Decomposition.ChunkSizes with balance_neighbours,
      NeighbourBalancing moves the chunk ends afterwards, i.e. the trees do not get exactly
      the prescribed sizes. Ends on a resolution transition (see ends_on_transitions()), and
      the ends listed in its fixed_ends, do not move in this or in the alignment with coarse cells.

    @param periodic_BC: [bool] or None
      One flag per axis. The leaves along periodic boundaries stay on tree 0.

    @param atomic_cells: bool
      Cut between the cells of the finest complete level only. Ignored with a LevelWiseDecomposition.

    @param align_with_coarse_cells: bool
      Move cuts to the edges of coarse cells afterwards, see
      NeighbourBalancing.align_with_coarse_cells(). Like the balancing of the sizes, this
      applies to a Decomposition.ChunkSizes only, i.e. never to a plain list.

    @return (bool, [int])
      Whether there were leaves, and the number of leaves per tree.
    """
    dimension = peano_tree._dimension
    weights, colours = TreeArrays.read_arrays(peano_tree)
    sequence, atom_of_leaf, leaves_elsewhere = leaves_along_curve(
        peano_tree, weights, colours, periodic_BC, atomic_cells
    )
    if not sequence and not leaves_elsewhere:
        return (False, [0] * len(decomposition))

    moved_nodes = [0] * len(decomposition)
    moved_nodes[0] = leaves_elsewhere
    fixed_ends = getattr(decomposition, "fixed_ends", [])

    # Tree j > 0 gets [ends[j-1], ends[j]); tree 0 gets the rest
    level_wise = isinstance(decomposition, LevelWiseDecomposition)
    if level_wise:
        # Finest level first. The sort is stable, i.e. keeps the curve order within a level
        sequence.sort(key=lambda leaf: -leaf[0])
        ends = _level_wise_chunk_ends(sequence, decomposition[1:])
    else:
        ends = _atomic_chunk_ends(atom_of_leaf, decomposition[1:])

    # Neither of the two passes below moves a cut which sits on a resolution transition
    fixed_ends = fixed_ends + ends_on_transitions(sequence, ends)

    if getattr(decomposition, "balance_neighbours", False):
        ends = _balance_chunk_ends(
            ends,
            sequence if level_wise else atom_of_leaf,
            dimension,
            level_wise,
            moved_nodes[0],
            fixed_ends,
        )

    if align_with_coarse_cells and isinstance(decomposition, ChunkSizes):
        ends = NeighbourBalancing.align_with_coarse_cells(
            ends,
            sequence if level_wise else atom_of_leaf,
            level_wise,
            moved_nodes[0],
            fixed_ends,
        )

    start = 0
    for subtree, end in enumerate(ends, start=1):
        for level, index in sequence[start:end]:
            colours[level][index] = subtree
        moved_nodes[subtree] += end - start
        start = end
    moved_nodes[0] += len(sequence) - start

    TreeArrays.write_colours(peano_tree, weights, colours)
    return (True, moved_nodes)
