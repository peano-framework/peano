"""!

Tests of the level-wise bottom-up decomposition, see
toolbox.loadbalancing.api.strategies.LeavesAlongSFC.distribute_leaves_along_sfc()

"""

from toolbox.loadbalancing.api.input.RegularGridGenerator import RegularGridGenerator
import toolbox.loadbalancing.api.strategies.Decomposition as Decomposition
import toolbox.loadbalancing.api.strategies.SplitTrees as SplitTrees
from toolbox.loadbalancing.api.strategies import TreeArrays


def adaptive_tree():
    """!
    2d mesh with 72 leaves on level 1 and 81 leaves on level 2

    Level 0 (9 cells) and level 1 (81 cells) are complete, and the central cell
    of level 0 is refined once more.
    """
    tree = RegularGridGenerator(
        name="level-wise",
        max_level=3,
        dimensions=2,
        domain_offset=[0.0, 0.0],
        domain_size=[1.0, 1.0],
    )
    for a in range(27):
        for b in range(27):
            if not (9 <= a < 18 and 9 <= b < 18):
                tree._tree_arrays[2][a][b] = (0, 0)
    # The tree caches its number of leaves
    tree._subtree_count = 1
    tree.update_split_pattern()
    return tree


def leaves_per_tree_and_level(tree, number_of_trees):
    weights, colours = TreeArrays.read_arrays(tree)
    return [
        [
            int(((colour == t) & mask).sum())
            for mask, colour in zip(TreeArrays.leaf_masks(weights), colours)
        ]
        for t in range(number_of_trees)
    ]


def split(number_of_trees):
    tree = adaptive_tree()
    decomposition = Decomposition.level_wise_bottom_up_splitting(
        tree, number_of_trees, balance_neighbours=False
    )
    SplitTrees.split_tree(tree, decomposition=decomposition)
    return decomposition, leaves_per_tree_and_level(tree, number_of_trees)


def test_a_tree_does_not_continue_on_the_next_coarser_level():
    # 153 leaves, 5 trees: trees 1 and 2 fill up from the finest level, tree 3
    # gets the remaining 19 fine leaves, tree 4 is full on level 1, and tree 0
    # takes the rest. The trees are numbered in the order in which they fork,
    # i.e. the coarse tree 4 of the decomposition becomes tree 1.
    decomposition, leaves = split(5)
    assert decomposition == [42, 31, 31, 19, 30]
    assert leaves == [
        [0, 42, 0],
        [0, 30, 0],
        [0, 0, 31],
        [0, 0, 31],
        [0, 0, 19],
    ]


def test_tree_zero_takes_all_levels_if_there_are_no_trees_left():
    decomposition, leaves = split(2)
    assert decomposition == [77, 76]
    assert leaves == [[0, 72, 5], [0, 0, 76]]
