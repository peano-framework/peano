# This file is part of the Peano load balancing toolbox. For conditions of
# distribution and use, please see the copyright notice at www.peano-framework.org
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from toolbox.loadbalancing.api.Tree import Tree


TopDown = "top-down"
BottomUp = "bottom-up"

_CppModes = {
    TopDown: "peano4::SplitInstruction::Mode::AggressiveTopDown",
    BottomUp: "peano4::SplitInstruction::Mode::BottomUp",
}


def assign_trees_to_ranks_round_Robin(
    number_of_subtrees: int,
    max_ranks: int,
):
    """!

    Take the trees and assign them to the ranks in a round-robin fashion

    Round robin is the only assignment that the offline load balancing
    supports, as Peano numbers its trees round robin, too: Tree t always
    lives on rank t%R for R ranks. See _validate_round_robin() and the
    documentation of toolbox::loadbalancing::strategies::Hardcoded.

    Note that we implicitly assume that the first tree remains on rank 0,
    so we really only assign number_of_subtrees-1 entries.

    """
    result = []
    for i in range(1, number_of_subtrees):
        result.append(i % max_ranks)
    return result


def _mesh_width_of_level(peano_tree: "Tree", level: int) -> float:
    """!
    Mesh width of the cells of one level of the tree arrays

    Level k of the tree arrays (k=0 is the coarsest) has 3^(k+1) cells per axis.

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree after the split.

    @param level: int
      Level of the tree arrays.
    """
    return peano_tree._domain_size[0] / 3 ** (level + 1)


def _cell_centre(peano_tree: "Tree", level: int, index: tuple) -> list[float]:
    """!
    Centre of one cell of the tree arrays

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree after the split.

    @param level: int
      Level of the tree arrays.

    @param index: tuple
      Index of the cell within the array of this level, one entry per axis.
    """
    cells_per_axis = 3 ** (level + 1)
    return [
        float(offset + (i + 0.5) * size / cells_per_axis)
        for offset, size, i in zip(
            peano_tree._domain_offset, peano_tree._domain_size, index
        )
    ]


def _format_splits(
    parent_trees,
    subpartition_sizes,
    destination_ranks,
    markers,
    mesh_widths,
    first_cells,
    last_cells,
):
    """!
    Turn the enumerated splits into the C++ initialiser list of Hardcoded

    The list holds one Hardcoded::Split per split, whose entries follow the order of the
    attributes of this struct.

    @param parent_trees: [int]
      Tree which splits in the kth split.

    @param subpartition_sizes: [int]
      Number of cells that the kth split hands over.

    @param destination_ranks: [int]
      Rank which receives the new tree of the kth split.

    @param markers: [str]
      Split mode of the kth split.

    @param mesh_widths: [float]
      Maximum mesh width of the kth split.

    @param first_cells: [[float]]
      Centre of the first cell of the new tree of the kth split.

    @param last_cells: [[float]]
      Centre of the last cell of the new tree of the kth split.
    """
    columns = [
        parent_trees,
        subpartition_sizes,
        destination_ranks,
        markers,
        mesh_widths,
        first_cells,
        last_cells,
    ]
    assert len({len(column) for column in columns}) == 1

    def braces(values):
        return "{" + ", ".join(values) + "}"

    return braces(
        braces(
            [
                str(parent),
                str(size),
                str(rank),
                _CppModes[marker],
                repr(width),
                braces(repr(x) for x in first),
                braces(repr(x) for x in last),
            ]
        )
        for parent, size, rank, marker, width, first, last in zip(*columns)
    )


def _normalise_markers(modes, number_of_splits):
    """!
    Turn the user's modes argument into one marker per split

    @param modes: str or [str]
      Either a single marker which holds for all splits, or a sequence with
      one marker per split. Each marker is TopDown ("top-down") or BottomUp
      ("bottom-up").

    @param number_of_splits: int
      Number of splits that the markers have to describe.
    """
    if isinstance(modes, str):
        modes = [modes] * number_of_splits

    modes = list(modes)
    if len(modes) != number_of_splits:
        raise ValueError(
            "got {} split mode(s), but the decomposition requires {} split(s)".format(
                len(modes), number_of_splits
            )
        )
    for mode in modes:
        if mode not in _CppModes:
            raise ValueError(
                "unknown split mode '{}'. Use '{}' or '{}'".format(
                    mode, TopDown, BottomUp
                )
            )
    return modes


def _format_modes(markers):
    """!
    Summary of the split modes of a plan

    The result is a single C++ mode if all splits share the same mode, and a
    list with one mode per split otherwise.

    @param markers: [str]
      One marker per split.
    """
    if not markers:
        return _CppModes[TopDown]
    if len(set(markers)) == 1:
        return _CppModes[markers[0]]
    return "{" + ", ".join(_CppModes[marker] for marker in markers) + "}"


def _normalise_destination_ranks(destination_ranks, subtrees):
    """!
    Normalise destination rank input to one rank per split instruction.

    Accepted input formats:
    1. Per-instruction ranks: len(destination_ranks) == len(subtrees)
    2. Per-subtree ranks (excluding subtree 0): len(destination_ranks) == max(subtrees)
       The rank for subtree s>0 is taken from destination_ranks[s-1] and repeated
       for every occurrence of s in subtrees.
    """
    if len(destination_ranks) == len(subtrees):
        return destination_ranks

    max_subtree_id = max(subtrees, default=0)
    if len(destination_ranks) == max_subtree_id:
        return [destination_ranks[subtree_id - 1] for subtree_id in subtrees]

    raise ValueError(
        "destination_ranks ({}) must either match the number of split instructions ({}) "
        "or provide one rank per subtree excluding subtree 0 ({})".format(
            len(destination_ranks), len(subtrees), max_subtree_id
        )
    )


def _validate_round_robin(subtrees, destination_ranks, number_of_ranks=None):
    """!
    Ensure that the subtrees are assigned to the ranks round robin

    Peano's tree numbers encode the rank which hosts a tree:
    peano4::parallel::Node::getId() gives the nth tree on rank r the number
    n*R+r for R ranks, and peano4::parallel::Node::getRank() hence maps tree
    number t onto rank t%R. The offline plan refers to the trees through its
    subtree numbers, i.e. a split of subtree s is meant to split the tree
    with number s in Peano. This only holds if subtree s lives on rank s%R,
    which is exactly what assign_trees_to_ranks_round_Robin() yields.

    @param subtrees: [int]
      Subtree created by the kth split.

    @param destination_ranks: [int]
      Rank which receives the subtree of the kth split.

    @param number_of_ranks: int or None
      Number of ranks R. None derives R from the largest destination rank.
    """
    if number_of_ranks is None:
        number_of_ranks = max(destination_ranks, default=0) + 1
    for subtree, rank in zip(subtrees, destination_ranks):
        if rank != subtree % number_of_ranks:
            raise ValueError(
                "subtree {} is assigned to rank {}, but Peano can only host a tree with number {} on rank {} "
                "for {} rank(s). Assign the trees to the ranks round robin, e.g. through "
                "assign_trees_to_ranks_round_Robin()".format(
                    subtree, rank, subtree, subtree % number_of_ranks, number_of_ranks
                )
            )


def _short_mode_label(modes_label: str) -> str:
    """! Readable mode for a headline: the C++ enumerator, or 'mixed' for a list of modes"""
    if modes_label.startswith("{"):
        return "mixed"
    return modes_label.split("::")[-1]


def _visualise_if_requested(
    peano_tree: "Tree", modes_label: str, file_name: str | None
):
    """!
    Draw the decomposition if the Peano logger is in visualisation mode

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree after the split.

    @param modes_label: str
      Split mode argument, shown in the headline.

    @param file_name: str or None
      Image file. None derives the name from the name of the tree.
    """
    import peano4.api

    logger = peano4.api.Logger()
    if not logger.is_visualisation:
        return

    from toolbox.loadbalancing.api.visualize.DecompositionVisualizer import (
        plot_decomposition,
    )

    if file_name is None:
        file_name = peano_tree._name + "-decomposition.png"
    plot_decomposition(
        peano_tree,
        file_name,
        title=f"{peano_tree._name}, split mode {_short_mode_label(modes_label)}",
        show=True,
    )
    logger.log("Wrote the decomposition into " + file_name)


def create_constructor_initialisation_string(
    peano_tree: "Tree",
    destination_ranks: list[int],
    verbose: bool = False,
    modes=None,
    number_of_ranks: int | None = None,
    visualisation_file: str | None = None,
) -> tuple[str, str]:
    """!
    Construct the constructor arguments for an instance of Hardcoded

    The routine extracts the enumerated splits from the split tree, i.e.
    a sequence of splits where the kth split reads "tree t hands n cells
    over to a new tree on rank r and uses mode m to select these cells".
    toolbox::loadbalancing::strategies::Hardcoded decides itself when it
    issues the kth split.

    The splits follow ADR 0005 (SplitPlan.extract_split_plan()): Each split gets the mesh
    width of the finest level which holds a root cell of the new tree, i.e. it fires as soon
    as the mesh has reached this level, and it hands over the cells of the new tree on
    this level. The parent of a split can be any tree. The splits are bottom-up unless
    you overwrite the modes through modes.

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree after the split, i.e. after SplitTrees.split_tree().

    @param destination_ranks: [int]
      Either one rank per split or one rank per subtree excluding subtree 0.

    @param verbose: bool
      Print the extracted splits.

    @param modes: None, str or [str]
      None makes all splits bottom-up. Otherwise, pass a single marker
      TopDown ("top-down") or BottomUp ("bottom-up") which holds for all
      splits, or a sequence with one marker per split.

    @param number_of_ranks: int or None
      Number of MPI ranks. None derives it from the largest destination
      rank. See _validate_round_robin() for why we need it.

    @param visualisation_file: str or None
      Only used if peano4.api.Logger() runs with
      peano4.api.LoggerVerbosity.VISUALISATION. The routine then writes an
      image of the decomposition into this file (see
      toolbox.loadbalancing.api.visualize.DecompositionVisualizer.plot_decomposition())
      and opens it in a window. None writes `<name of the tree>-decomposition.png`
      into the current directory. Under any other verbosity, nothing is drawn.

    @return `(hardcoded_config, hardcoded_mode)` where hardcoded_config is the
      complete constructor argument string and hardcoded_mode summarises the
      split modes within this string (one mode, or a list with one per split).
    """
    from toolbox.loadbalancing.api.strategies.SplitPlan import extract_split_plan

    plan = extract_split_plan(peano_tree)
    parent_trees = [split.parent for split in plan]
    subpartition_sizes = [split.number_of_cells for split in plan]
    subtrees = [split.target for split in plan]
    mesh_widths = [_mesh_width_of_level(peano_tree, split.level) for split in plan]
    markers = _normalise_markers(BottomUp if modes is None else modes, len(subtrees))
    hardcoded_mode = _format_modes(markers)

    destination_ranks = _normalise_destination_ranks(destination_ranks, subtrees)
    _validate_round_robin(subtrees, destination_ranks, number_of_ranks)

    if verbose:
        print("Extracted hardcoded parameters:")
        for k in range(len(subtrees)):
            print(
                "  split {}: tree {} hands {} cells over to tree {} on rank {}, {}".format(
                    k,
                    parent_trees[k],
                    subpartition_sizes[k],
                    subtrees[k],
                    destination_ranks[k],
                    markers[k],
                )
            )

    _visualise_if_requested(
        peano_tree, modes_label=hardcoded_mode, file_name=visualisation_file
    )

    hardcoded_config = _format_splits(
        parent_trees,
        subpartition_sizes,
        destination_ranks,
        markers,
        mesh_widths,
        [_cell_centre(peano_tree, split.level, split.first_cell) for split in plan],
        [_cell_centre(peano_tree, split.level, split.last_cell) for split in plan],
    )
    return hardcoded_config, hardcoded_mode
