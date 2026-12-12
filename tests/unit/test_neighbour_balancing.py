# This file is part of the Peano project. For conditions of distribution and
# use, please see the copyright notice at www.peano-framework.org
"""!

Tests of the post-smoothing of the decompositions, see
toolbox.loadbalancing.api.strategies.NeighbourBalancing and the ADR
toolbox/loadbalancing/adrs/0006.

"""

import random

import pytest

import toolbox.loadbalancing.api.input.RegularGridGenerator as RegularGridGenerator
import toolbox.loadbalancing.api.strategies.Decomposition as Decomposition
import toolbox.loadbalancing.api.strategies.MultiscaleTreeTopology as MultiscaleTreeTopology
import toolbox.loadbalancing.api.strategies.LeavesAlongSFC as LeavesAlongSFC
import toolbox.loadbalancing.api.strategies.NeighbourBalancing as NeighbourBalancing
import toolbox.loadbalancing.api.strategies.SplitTrees as SplitTrees
import toolbox.loadbalancing.api.strategies.TreeArrays as TreeArrays

balance = NeighbourBalancing.balance_neighbouring_chunks


def sizes_of(ends, number_of_cells, elsewhere=0):
    cuts = [0] + list(ends) + [number_of_cells]
    sizes = [right - left for left, right in zip(cuts[:-1], cuts[1:])]
    sizes[-1] += elsewhere
    return sizes


def test_chain_move_passes_cells_through_the_chunk_in_between():
    history = []
    ends = balance([20, 30], range(31 + 5), 35, history=history)
    assert max(sizes_of(ends, 35)) - min(sizes_of(ends, 35)) <= 1
    # Chunk 0 is far too big, chunk 1 holds 10 cells, chunk 2 holds 5
    assert any(abs(donor - receiver) == 2 for donor, receiver, _ in history)


def test_cuts_move_to_the_given_boundaries_only():
    ends = balance([81], range(0, 109, 27), 108)
    assert ends == [54]


def test_no_cut_jumps_over_a_barrier():
    ends = balance([80], range(101), 100, barriers=[70])
    assert ends == [70]


def test_cells_elsewhere_count_for_the_last_chunk():
    ends = balance([50], range(101), 100, cells_of_last_chunk_elsewhere=20)
    assert sizes_of(ends, 100, 20) == [60, 60]


def test_only_the_chains_with_the_largest_or_smallest_chunk_are_balanced():
    # Chains of two chunks each: sizes (50, 10), (24, 16), (22, 5)
    ends = balance([50, 60, 84, 100, 122], range(128), 127, barriers=[60, 100])
    assert sizes_of(ends, 127) == [30, 30, 24, 16, 14, 13]


def test_chains_are_balanced_until_the_extremes_do_not_move_anymore():
    # (40, 10) hosts the maximum. Once balanced, (24, 6) hosts both extremes
    ends = balance([40, 50, 74], range(81), 80, barriers=[50])
    assert sizes_of(ends, 80) == [25, 25, 15, 15]


def test_split_tree_keeps_cuts_on_resolution_transitions():
    # Coarse cells of level 0, the first three of which along the curve are refined
    tree = RegularGridGenerator.RegularGridGenerator(
        name="pytest-transition",
        max_level=2,
        dimensions=2,
        domain_offset=[0.0, 0.0],
        domain_size=[1.0, 1.0],
    )
    for a in range(9):
        for b in range(9):
            if LeavesAlongSFC.Cartesian_to_Peano_2d((a // 3, b // 3), 3) >= 3:
                tree._tree_arrays[1][a][b] = (0, 0)
    tree.update_split_pattern()
    weights, colours = TreeArrays.read_arrays(tree)
    sequence, _, _ = LeavesAlongSFC.leaves_along_curve(tree, weights, colours)
    transition = next(
        i for i in range(1, len(sequence)) if sequence[i][0] != sequence[i - 1][0]
    )
    # Tree 1 gets the leaves up to the transition, tree 0 the rest
    sizes = [len(sequence) - transition, transition]
    assert min(sizes) < max(sizes) // 2

    _, result = LeavesAlongSFC.distribute_leaves_along_sfc(
        tree,
        Decomposition.ChunkSizes(sizes, balance_neighbours=True),
        align_with_coarse_cells=True,
    )
    assert result == sizes


def test_a_few_coarse_cells_within_a_refined_region_are_no_transition():
    fine, coarse = (3, ()), (2, ())
    # Coarse region, then a refined one with a gap of two coarse cells at 30
    sequence = [coarse] * 10 + [fine] * 18 + [coarse] * 2 + [fine] * 20
    assert LeavesAlongSFC.ends_on_transitions(sequence, [10, 30]) == [10]
    # The cut at the edge of the refined region stays fixed if the other one moves
    assert LeavesAlongSFC.ends_on_transitions(sequence, [10, 28]) == [10]


@pytest.mark.parametrize("seed", range(50))
def test_random_input_terminates_and_never_gets_worse(seed):
    generator = random.Random(seed)
    number_of_cells = generator.randint(1, 500)
    cuts = sorted(
        generator.randint(0, number_of_cells) for _ in range(generator.randint(1, 8))
    )
    boundaries = sorted(
        {0, number_of_cells}
        | {generator.randint(0, number_of_cells) for _ in range(40)}
    )
    barriers = [generator.choice(boundaries)]
    before = sizes_of(cuts, number_of_cells)

    ends = balance(cuts, boundaries, number_of_cells, barriers=barriers)

    after = sizes_of(ends, number_of_cells)
    assert sum(after) == number_of_cells
    assert all(size >= 0 for size in after)
    assert min(after) >= min(before)
    assert sorted(after, reverse=True) <= sorted(before, reverse=True)
    # A second run finds nothing to do
    assert balance(ends, boundaries, number_of_cells, barriers=barriers) == ends


def regular_grid():
    return RegularGridGenerator.RegularGridGenerator(
        name="pytest-balancing",
        max_level=3,
        dimensions=2,
        domain_offset=[0.0, 0.0],
        domain_size=[1.0, 1.0],
    )


@pytest.mark.parametrize(
    "splitting",
    [
        Decomposition.equidistant_splitting,
        Decomposition.multiscale_quantised_splitting,
    ],
)
def test_equidistant_and_quantised_cuts_are_never_smoothed(splitting):
    tree = regular_grid()
    assert not splitting(tree, 4).balance_neighbours
    with pytest.raises(TypeError):
        splitting(tree, 4, balance_neighbours=True)


align = NeighbourBalancing.align_with_coarse_cells


def curve_of_three_coarse_cells():
    """! 27 cells in three coarse cells of nine cells each"""
    return [(1, (i // 3, i % 3)) for i in range(27)]


def test_cut_moves_to_the_edge_of_a_coarse_cell_if_min_and_max_allow_it():
    # Sizes 10, 9, 8: the first cut can go to 9, which yields 9, 10, 8
    assert align([10, 19], curve_of_three_coarse_cells()) == [9, 18]


def test_cut_stays_if_the_largest_or_smallest_chunk_got_worse():
    # Sizes 13, 14: both edges of the coarse cell yield sizes 9 and 18
    assert align([13], curve_of_three_coarse_cells()) == [13]


@pytest.mark.parametrize("multiscale", [False, True])
def test_split_tree_aligns_with_the_multiscale_tree_topology_only(multiscale):
    tree = RegularGridGenerator.RegularGridGenerator(
        name="pytest-alignment",
        max_level=3,
        dimensions=2,
        domain_offset=[0.0, 0.0],
        domain_size=[1.0, 1.0],
    )
    sizes = Decomposition.ChunkSizes([242, 244, 243])
    SplitTrees.split_tree(
        tree,
        decomposition=sizes,
        multiscale_tree_topology=(
            MultiscaleTreeTopology.Mode.On
            if multiscale
            else MultiscaleTreeTopology.Mode.Off
        ),
    )
    result = sorted(int(size) for size in tree._split_pattern)
    assert result == ([243, 243, 243] if multiscale else [242, 243, 244])


smooth_extremes = NeighbourBalancing.balance_extreme_chunks_with_relatives


def recording_veto(checks):
    """! accept() which rejects everything and records the ends it is asked about"""

    def accept(ends):
        checks.append(ends)
        return False

    return accept


def test_extreme_chunks_ask_their_two_neighbours_only():
    # Sizes 10, 20, 10, 2, 10, all siblings of each other below chunk 4
    ends = [10, 30, 40, 42]
    checks = []
    result = smooth_extremes(
        ends, list(range(53)), 52, [4, 4, 4, 4, None], recording_veto(checks)
    )
    assert result == ends
    # The largest chunk 1 gives to 0 and 2, the smallest chunk 3 takes from 2 and 4
    assert checks == [
        [15, 30, 40, 42],
        [10, 25, 40, 42],
        [10, 30, 36, 42],
        [10, 30, 40, 46],
    ]


@pytest.mark.parametrize("parent", [[1, None], [None, 0]])
def test_extreme_chunks_exchange_cells_between_parent_and_child(parent):
    assert smooth_extremes([14], list(range(21)), 20, parent, lambda _: True) == [10]


def test_extreme_chunks_skip_neighbours_which_are_no_relatives():
    checks = []
    smooth_extremes([14, 20], list(range(27)), 26, [None] * 3, recording_veto(checks))
    assert checks == []


def test_extreme_chunks_try_each_move_once():
    # Only one cell could move, but half of the difference is not admissible
    checks = []
    smooth_extremes([14], list(range(21)), 20, [1, None], recording_veto(checks))
    assert checks == [[10]]
