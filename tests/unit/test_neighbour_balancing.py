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
import toolbox.loadbalancing.api.strategies.NeighbourBalancing as NeighbourBalancing
import toolbox.loadbalancing.api.strategies.SplitTrees as SplitTrees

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


def test_cuts_move_by_whole_blocks_only():
    ends = balance([81], range(0, 109, 27), 108)
    assert ends == [54]


def test_no_cut_jumps_over_a_barrier():
    ends = balance([80], range(101), 100, barriers=[70])
    assert ends == [70]


def test_cells_elsewhere_count_for_the_last_chunk():
    ends = balance([50], range(101), 100, cells_of_last_chunk_elsewhere=20)
    assert sizes_of(ends, 100, 20) == [60, 60]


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


@pytest.mark.parametrize(
    "splitting",
    [
        Decomposition.equidistant_splitting,
        Decomposition.level_wise_bottom_up_splitting,
        Decomposition.quantised_splitting,
    ],
)
def test_splittings_smooth_by_default_and_can_be_told_not_to(splitting):
    tree = RegularGridGenerator.RegularGridGenerator(
        name="pytest-balancing",
        max_level=3,
        dimensions=2,
        domain_offset=[0.0, 0.0],
        domain_size=[1.0, 1.0],
    )
    assert splitting(tree, 4).balance_neighbours
    unbalanced = splitting(tree, 4, balance_neighbours=False)
    assert not unbalanced.balance_neighbours

    SplitTrees.split_tree(tree, decomposition=splitting(tree, 4))
    sizes = [int(size) for size in tree._split_pattern]
    assert sum(sizes) == 729
    assert max(sizes) <= max(unbalanced)
