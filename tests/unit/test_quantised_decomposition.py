"""
The three passes of the quantised decomposition (ADR src/toolbox/loadbalancing/adrs/0003):
quantised chunk sizes, bottom-up propagation and multiscale tree topology.
"""

import random

import pytest

from toolbox.loadbalancing.api.input.RegularGridGenerator import RegularGridGenerator
import toolbox.loadbalancing.api.output.Hardcoded as Hardcoded
import toolbox.loadbalancing.api.strategies.MultiscaleTreeTopology as MultiscaleTreeTopology
import toolbox.loadbalancing.api.strategies.Decomposition as Decomposition
import toolbox.loadbalancing.api.strategies.LeavesAlongSFC as LeavesAlongSFC
import toolbox.loadbalancing.api.strategies.BottomUpPropagation as BottomUpPropagation
import toolbox.loadbalancing.api.strategies.SplitPlan as SplitPlan
import toolbox.loadbalancing.api.strategies.SplitTrees as SplitTrees
import toolbox.loadbalancing.api.strategies.TreeArrays as TreeArrays


def regular_tree(dimension, levels):
    return RegularGridGenerator(
        name="pytest-quantised",
        max_level=levels,
        dimensions=dimension,
        domain_offset=[0.0] * dimension,
        domain_size=[27.0] * dimension,
    )


def leaves_per_tree(tree):
    return [int(count) for count in tree._split_pattern]


# Pass 1


@pytest.mark.parametrize(
    "leaves,trees,dimension",
    [
        (19683, 12, 3),
        (26833, 12, 3),
        (729, 4, 2),
        (1000, 7, 2),
        (19683, 8, 3),
        (19683, 2, 3),
        (5, 3, 2),
    ],
)
def test_chunks_sum_up_and_stay_within_the_tolerance(leaves, trees, dimension):
    chunks = Decomposition.quantised_chunk_sizes(
        leaves, trees, dimension, maximum_imbalance=0.1
    )
    assert len(chunks) == trees
    assert sum(chunks) == leaves
    assert all(chunk >= 1 for chunk in chunks)
    assert max(chunks) <= leaves / trees * 1.1 + 1.0


def test_random_chunks_respect_the_tolerance():
    generator = random.Random(42)
    for _ in range(200):
        dimension = generator.choice([2, 3])
        trees = generator.randint(2, 60)
        leaves = generator.randint(trees, 40000)
        tolerance = generator.choice([0.0, 0.05, 0.1, 0.3])
        chunks = Decomposition.quantised_chunk_sizes(
            leaves, trees, dimension, tolerance
        )
        assert sum(chunks) == leaves
        assert min(chunks) >= 1
        assert max(chunks) <= leaves / trees * (1.0 + tolerance) + 1.0


def test_zero_tolerance_is_the_equidistant_decomposition():
    chunks = Decomposition.quantised_chunk_sizes(19683, 12, 3, maximum_imbalance=0.0)
    assert sorted(chunks) == sorted(Decomposition._equidistant_chunks(19683, 12))


def test_perfectly_quantised_mesh_gets_the_coarsest_granularity():
    # 19683 leaves over 27 trees: 729 = 27^2 leaves each, i.e. one cell of the coarsest level
    assert Decomposition.quantised_chunk_sizes(19683, 27, 3) == [729] * 27


def test_the_coarsest_granularity_which_fits_the_window_is_used():
    # The optimum is 1640.25. The multiples of 729 (1458, 2187) are outside of the window of ten percent,
    # i.e. we use multiples of 27, and all chunks except the last are multiples of 27.
    chunks = Decomposition.quantised_chunk_sizes(19683, 12, 3)
    assert all(chunk % 27 == 0 for chunk in chunks)
    # With a window of 25 percent, 1458 = 2 * 729 is admissible
    wide = Decomposition.quantised_chunk_sizes(19683, 12, 3, maximum_imbalance=0.25)
    assert wide.count(1458) > 0
    assert max(wide) <= 19683 / 12 * 1.25 + 1


def test_chunks_start_at_multiples_of_their_granularity():
    # Coarse chunks first: the offset of each chunk is a multiple of the granularity of its chunk
    chunks = Decomposition.quantised_chunk_sizes(26833, 12, 3, maximum_imbalance=0.1)
    offset = 0
    for chunk in chunks[:-1]:
        granularity = 1
        while chunk % (granularity * 27) == 0:
            granularity *= 27
        assert offset % granularity == 0
        offset += chunk


def test_old_decomposition_was_worse_than_the_new_one():
    # The old algorithm gave 1.33 times the optimum for these numbers
    chunks = Decomposition.quantised_chunk_sizes(19683, 12, 3)
    assert max(chunks) / (19683 / 12) < 1.01


def test_cuts_move_onto_the_coarsest_multiples_first():
    # 3d, 12 trees of 1640.25 leaves: k=3 (19683) has no multiple in any window. Eight cuts reach a
    # multiple of 729 (k=2), the other three only one of 27 (k=1).
    chunks = Decomposition.quantised_chunk_sizes(19683, 12, 3, maximum_imbalance=0.2)
    assert len(chunks.fixed_ends) == 11
    assert all(end % 27 == 0 for end in chunks.fixed_ends)
    assert sum(1 for end in chunks.fixed_ends if end % 729 == 0) == 8
    assert all(0.8 * 19683 / 12 <= chunk <= 1.2 * 19683 / 12 for chunk in chunks)


def test_multiples_refer_to_the_position_along_the_whole_curve():
    chunks = Decomposition.quantised_chunk_sizes(729, 4, 2, 0.2, offset=100)
    assert len(chunks.fixed_ends) > 0
    assert all((100 + end) % 9 == 0 for end in chunks.fixed_ends)


def test_quantised_splitting_of_a_tree():
    tree = regular_tree(2, 3)
    chunks = Decomposition.quantised_splitting(tree, number_of_subtrees=4)
    assert sum(chunks) == 729
    # Cuts along the curve at 162, 369 and 567, i.e. multiples of 9; tree 0 has the last chunk
    assert chunks == [162, 162, 207, 198]
    assert chunks.fixed_ends == [162, 369, 567]
    assert Decomposition.quantised_splitting(tree, number_of_subtrees=1) == ("", "")


# Along the curve


def test_sfc_distribution_gives_tree_zero_the_tail():
    tree = regular_tree(2, 3)
    SplitTrees.split_tree(tree, decomposition=[100, 200, 200, 229])
    assert leaves_per_tree(tree) == [100, 200, 200, 229]
    weights, colours = TreeArrays.read_arrays(tree)
    to_peano = LeavesAlongSFC.Cartesian_to_Peano_2d
    colour_along_curve = [None] * 729
    for x in range(27):
        for y in range(27):
            colour_along_curve[to_peano((x, y), 27)] = int(colours[2][x][y])
    # tree 1 first, then 2, 3, and tree 0 at the end
    assert colour_along_curve == [1] * 200 + [2] * 200 + [3] * 229 + [0] * 100


def test_sfc_distribution_cuts_between_atoms_on_an_adaptive_mesh():
    # Finest complete level 2 (27 x 27 cells in 2d). Refine one of its cells into 9 children.
    tree = regular_tree(2, 4)
    weights, colours = TreeArrays.read_arrays(tree)
    assert tree._max_level == 4
    # Remove the cells of level 3 except the 9 children of the cell (5, 5) of level 2
    for x in range(81):
        for y in range(81):
            if (x // 3, y // 3) != (5, 5):
                tree._tree_arrays[3][x][y] = (0, 0)
    tree.update_split_pattern()
    assert tree.number_of_leaves == 729 - 1 + 9
    atoms = LeavesAlongSFC.atomic_level(tree)
    assert atoms == 2
    SplitTrees.split_tree(tree, decomposition=[300, 100, 100, 229 + 8])
    # Whatever the tree sizes are, no refined cell is cut: its nine children share a tree
    weights, colours = TreeArrays.read_arrays(tree)
    children = {int(colours[3][15 + i][15 + j]) for i in range(3) for j in range(3)}
    assert len(children) == 1


# Pass 2


def test_bottom_up_propagation_hands_complete_blocks_to_their_tree():
    tree = regular_tree(2, 3)
    # The leaves only, i.e. split_tree() without its bottom-up propagation
    LeavesAlongSFC.distribute_leaves_along_sfc(tree, [180, 180, 180, 189])
    tree._subtree_count = 4
    tree.update_split_pattern()
    weights, colours = TreeArrays.read_arrays(tree)
    assert (colours[1] == 0).all() and (colours[0] == 0).all()

    changed = BottomUpPropagation.bottom_up_propagation(tree)
    assert changed > 0
    weights, colours = TreeArrays.read_arrays(tree)
    # The leaves are unchanged
    assert leaves_per_tree(tree) == [180, 180, 180, 189]
    # Each cell of level 1 (9 leaves) is coloured as its leaves are, if they agree
    for x in range(9):
        for y in range(9):
            leaf_colours = {
                int(colours[2][3 * x + i][3 * y + j])
                for i in range(3)
                for j in range(3)
            }
            if len(leaf_colours) == 1:
                assert int(colours[1][x][y]) == leaf_colours.pop()
    # A second run does not change anything
    assert BottomUpPropagation.bottom_up_propagation(tree) == 0


def test_multiscale_split_plan_hands_over_cells_of_a_coarse_level():
    tree = regular_tree(2, 3)
    SplitTrees.split_tree(
        tree,
        decomposition=[180, 180, 180, 189],
    )
    plan = SplitPlan.extract_split_plan(tree)
    assert [split.target for split in plan] == [1, 2, 3]
    assert all(split.parent == 0 for split in plan)
    # 180 leaves are 20 cells of level 1 (9 leaves each), 189 leaves are 21 cells. Cells of level 0 hold 81 leaves.
    assert all(split.level == 1 for split in plan)
    assert [split.number_of_cells for split in plan] == [20, 20, 21]
    assert SplitPlan.curve_order_violations(tree) == []


def test_split_plan_counts_cells_of_the_finest_root_level():
    tree = regular_tree(2, 3)
    # 90 = one cell of level 0 (81 leaves) and one cell of level 1 (9 leaves)
    SplitTrees.split_tree(tree, decomposition=[549, 90, 90])
    plan = SplitPlan.extract_split_plan(tree)
    first = plan[0]
    assert first.level == 1
    assert first.roots_per_level == {0: 1, 1: 1}
    assert first.number_of_cells == 10


def test_trees_are_numbered_in_the_order_of_their_issue():
    tree = regular_tree(2, 3)
    SplitTrees.split_tree(tree, decomposition=[549, 90, 90])
    weights, colours = TreeArrays.read_arrays(tree)
    # Hand tree 2 a cell of level 0, and give tree 1 the ragged leaves: tree 1 has to fork later
    for x in range(27):
        for y in range(27):
            colours[2][x][y] = 0
    for x in range(9):
        for y in range(9):
            colours[2][x][y] = 1
    for x in range(9, 18):
        for y in range(9):
            colours[2][x][y] = 2
    TreeArrays.write_colours(tree, weights, colours)
    BottomUpPropagation.bottom_up_propagation(tree)
    before = SplitPlan.extract_split_plan(tree)
    assert [(split.level, split.target) for split in before] == sorted(
        (split.level, split.target) for split in before
    )
    SplitPlan.renumber_in_issue_order(tree)
    after = SplitPlan.extract_split_plan(tree)
    assert [split.target for split in after] == list(range(1, len(after) + 1))
    assert [split.level for split in after] == sorted(split.level for split in after)


def test_hardcoded_string_forks_on_the_level_of_the_roots():
    tree = regular_tree(2, 3)
    SplitTrees.split_tree(
        tree,
        decomposition=[180, 180, 180, 189],
    )
    configuration, mode = Hardcoded.create_constructor_initialisation_string(
        tree, Hardcoded.assign_trees_to_ranks_round_Robin(4, 1), number_of_ranks=1
    )
    assert "{0, 0, 0}, {20, 20, 21}, {0, 0, 0}" in configuration
    assert mode == "peano4::SplitInstruction::Mode::BottomUp"
    # Level 1 of the tree arrays has 9 cells per axis
    assert "{3.0, 3.0, 3.0}" in configuration


# Pass 3


def two_trees_per_cell(extra_trees):
    """Eight cells of level 0 (81 leaves each, 2d) which hold two trees each (36 and 45 leaves), and tree 0"""
    sizes = []
    for _ in range(extra_trees):
        sizes += [36, 45]
    tree = regular_tree(2, 3)
    SplitTrees.split_tree(
        tree,
        decomposition=[729 - sum(sizes)] + sizes,
        multiscale_tree_topology=True,
    )
    return tree


def test_multiscale_tree_topology_forks_one_cell_and_split_again():
    tree = two_trees_per_cell(8)
    plan = SplitPlan.extract_split_plan(tree)
    assert len(plan) == 16
    heads = [split for split in plan if split.parent == 0]
    followers = [split for split in plan if split.parent != 0]
    assert len(heads) == 8 and len(followers) == 8
    # The head forks one cell of level 0. The follower forks later from the head and hands over cells of level 1
    assert all(split.level == 0 and split.number_of_cells == 1 for split in heads)
    assert all(split.level == 1 for split in followers)
    head_numbers = {split.target for split in heads}
    assert all(split.parent in head_numbers for split in followers)
    assert SplitPlan.topology_depth(plan) == 2
    # The parent is created before its children, and tree numbers are the order of issue
    assert [split.target for split in plan] == list(range(1, 17))
    assert all(split.parent < split.target for split in plan)
    assert SplitPlan.curve_order_violations(tree) == []


def test_chain_cells_keep_the_leaves_of_the_trees():
    tree = two_trees_per_cell(8)
    assert sorted(leaves_per_tree(tree)) == sorted([729 - 8 * 81] + [36, 45] * 8)
    assert sum(leaves_per_tree(tree)) == 729


def test_chain_never_contains_tree_zero():
    # Tree 0 holds the tail: the last cell of level 0 holds tree 0 and cannot be a chain
    sizes = [36, 45] * 8 + [36]
    tree = regular_tree(2, 3)
    SplitTrees.split_tree(tree, decomposition=[729 - sum(sizes)] + sizes)
    chains = MultiscaleTreeTopology.multiscale_tree_topology(tree)
    assert len(chains) == 8
    for chain in chains:
        assert 0 not in chain.trees
        assert chain.level == 0


def test_no_chain_if_a_tree_leaves_the_cell():
    # Chunks of 60 leaves cut through the cells of level 0 (81 leaves)
    tree = regular_tree(2, 3)
    SplitTrees.split_tree(tree, decomposition=[9] + [60] * 12)
    assert (
        MultiscaleTreeTopology.multiscale_tree_topology(tree, adopt_cells=False) == []
    )
    plan = SplitPlan.extract_split_plan(tree)
    assert SplitPlan.topology_depth(plan) == 1


def test_mixed_cells_without_tree_zero_get_a_parent_among_their_trees():
    # Chunks of 45 leaves cut through the cells of level 0 (81 leaves), i.e. there is no chain. Mixed cells
    # without tree 0 still have a tree which can fork the others.
    sizes = [54] + [45] * 15
    tree = regular_tree(2, 3)
    SplitTrees.split_tree(tree, decomposition=sizes)
    SplitPlan.renumber_in_issue_order(tree)
    assert SplitPlan.topology_depth(SplitPlan.extract_split_plan(tree)) == 1

    tree = regular_tree(2, 3)
    SplitTrees.split_tree(tree, decomposition=sizes, multiscale_tree_topology=True)
    plan = SplitPlan.extract_split_plan(tree)
    assert SplitPlan.topology_depth(plan) == 2
    assert sum(1 for split in plan if split.parent != 0) == 3
    assert SplitPlan.is_tree_topology(plan)
    assert all(split.parent < split.target for split in plan)
    assert SplitPlan.curve_order_violations(tree) == []
    assert sorted(leaves_per_tree(tree)) == sorted(sizes)  # leaves do not move


def test_split_plan_names_all_parents_of_a_tree():
    # 2d tree with 81 leaves. Tree 2 holds one cell of level 0 below tree 0, and one cell of level 1
    # within a cell of level 0 which belongs to tree 1.
    tree = regular_tree(2, 2)
    weights, colours = TreeArrays.read_arrays(tree)
    colours[0][0, 0] = 1
    colours[1][0:3, 0:3] = 1
    colours[1][0, 0] = 2
    colours[0][1, 1] = 2
    colours[1][3:6, 3:6] = 2
    plan = {
        split.target: split
        for split in SplitPlan.split_plan_of_colouring(tree, weights, colours)
    }
    assert plan[1].parents == [0]
    assert plan[2].parents == [0, 1]
    assert plan[2].parent == 0
    assert not SplitPlan.is_tree_topology(list(plan.values()))


def test_is_tree_topology_rejects_cycles():
    def split(target, parent):
        return SplitPlan.Split([parent], target, 0, 1, {0: 1})

    assert SplitPlan.is_tree_topology([])
    assert SplitPlan.is_tree_topology([split(1, 0), split(2, 1)])
    assert not SplitPlan.is_tree_topology([split(1, 2), split(2, 1)])


def test_cells_with_tree_zero_stay_with_tree_zero():
    tree = regular_tree(2, 3)
    SplitTrees.split_tree(tree, decomposition=[54] + [45] * 15)
    weights, colours = TreeArrays.read_arrays(tree)
    before = [colour.copy() for colour in colours]
    assert MultiscaleTreeTopology.adopt_mixed_cells(tree) > 0
    _, after = TreeArrays.read_arrays(tree)
    leaf_mask = TreeArrays.leaf_masks(weights)
    for level in range(len(weights)):
        # Leaves never change their colour
        assert (before[level][leaf_mask[level]] == after[level][leaf_mask[level]]).all()
    assert sum((b != a).sum() for b, a in zip(before, after)) > 0


def test_multiscale_tree_topologies_nest():
    # Level 0 of a 2d tree with four levels: 729 leaves per cell, 81 per cell of level 1.
    # One cell of level 0 holds the trees 40, 41 (together one cell of level 1), and eight trees of one cell of level 1 each.
    tree = regular_tree(2, 4)
    sizes = [40, 41] + [81] * 8
    rest = 6561 - sum(sizes)
    SplitTrees.split_tree(
        tree,
        decomposition=[rest] + sizes,
        multiscale_tree_topology=True,
    )
    plan = SplitPlan.extract_split_plan(tree)
    assert SplitPlan.topology_depth(plan) == 3
    by_target = {split.target: split for split in plan}
    inner = [
        split
        for split in plan
        if by_target.get(split.parent) is not None
        and by_target[split.parent].parent != 0
    ]
    assert len(inner) == 1
    assert inner[0].level == 3  # 40 leaves: four cells of level 2 and four leaves
    assert SplitPlan.curve_order_violations(tree) == []


def test_chain_hardcoded_string_names_the_heads_as_parents():
    tree = two_trees_per_cell(2)
    plan = SplitPlan.extract_split_plan(tree)
    configuration, _ = Hardcoded.create_constructor_initialisation_string(
        tree,
        Hardcoded.assign_trees_to_ranks_round_Robin(tree.number_of_subtrees, 1),
        number_of_ranks=1,
    )
    parents = [split.parent for split in plan]
    assert "{" + ", ".join(str(p) for p in parents) + "}" in configuration
    assert any(parent != 0 for parent in parents)


# Multiscale quantised splitting


def test_markers_of_a_cell():
    cuts = [0, 100, 200, 300]
    # The chunks belong to the trees 1, 2 and 0
    assert Decomposition._markers(cuts, 0, 100, False) == {1}
    assert Decomposition._markers(cuts, 90, 210, False) == {1, 2, 0}
    assert Decomposition._markers(cuts, 110, 190, True) == {2, 0}


def move(cells, lower, upper, cuts=(0, 100, 200, 300)):
    return Decomposition._move_cuts_out_of_cells(
        list(cuts), cells, lower, upper, 100, 0
    )


def test_cuts_leave_a_cell_within_the_window():
    cell = [(0, 90, 210, False)]
    # Both cuts can move to the edges, and one tree remains
    assert move(cell, 80, 120) == ([0, 90, 210, 300], [1, 2])
    # Only one of them can move, i.e. from three trees to two
    cuts, moved = move(cell, 85, 115)
    assert len(moved) == 1
    assert len(Decomposition._markers(cuts, 90, 210, False)) == 2
    # Neither of them can move
    assert move(cell, 95, 105) == ([0, 100, 200, 300], [])


def test_cuts_move_out_of_coarse_cells_first_and_stay_there():
    cells = [(0, 90, 300, False), (1, 90, 130, False)]
    # The cut at 100 leaves the coarse cell and hence its child, too
    assert move(cells, 80, 120, cuts=(0, 100, 200, 300)) == ([0, 90, 200, 300], [1])


def test_cell_intervals_of_a_regular_tree():
    tree = regular_tree(2, 3)
    weights, colours = TreeArrays.read_arrays(tree)
    sequence, _, _ = LeavesAlongSFC.leaves_along_curve(tree, weights, colours)
    cells = Decomposition._cell_intervals(weights, sequence, colours)
    for level, size in enumerate([81, 9, 1]):
        assert [(start, end) for l, start, end, _ in cells if l == level] == [
            (i * size, (i + 1) * size) for i in range(729 // size)
        ]


def shared_cells(tree, chunks):
    """Number of (tree, cell) pairs beyond the first tree of each cell, per level"""
    weights, colours = TreeArrays.read_arrays(tree)
    sequence, _, elsewhere = LeavesAlongSFC.leaves_along_curve(tree, weights, colours)
    cuts = [0]
    for size in chunks[1:]:
        cuts.append(cuts[-1] + size)
    cuts.append(len(sequence))
    result = [0] * tree._max_level
    for level, start, end, flag in Decomposition._cell_intervals(
        weights, sequence, colours
    ):
        result[level] += len(Decomposition._markers(cuts, start, end, flag)) - 1
    return result


def test_multiscale_quantised_splitting_on_an_adaptive_mesh():
    tree = regular_tree(2, 4)
    # Refine the first 300 cells of level 2 along the curve only
    to_peano = LeavesAlongSFC.Cartesian_to_Peano_2d
    for x in range(81):
        for y in range(81):
            if to_peano((x // 3, y // 3), 27) >= 300:
                tree._tree_arrays[3][x][y] = (0, 0)
    tree.update_split_pattern()
    leaves = 300 * 9 + 429
    assert tree.number_of_leaves == leaves

    equidistant = Decomposition.equidistant_splitting(tree, number_of_subtrees=4)
    chunks = Decomposition.multiscale_quantised_splitting(
        tree, number_of_subtrees=4, maximum_imbalance=0.5
    )
    assert sum(chunks) == leaves
    assert all(0.5 * leaves / 4 <= chunk <= 1.5 * leaves / 4 for chunk in chunks)
    assert shared_cells(tree, chunks) < shared_cells(tree, equidistant)
    SplitTrees.split_tree(tree, decomposition=chunks, multiscale_tree_topology=True)
    assert leaves_per_tree(tree) == list(chunks)
