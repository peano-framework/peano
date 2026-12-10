# This file is part of the ExaHyPE2 project. For conditions of decomposition and
# use, please see the copyright notice at www.peano-framework.org

import yaml
from ..Tree import Tree
from .Utils import no_split_result

from .LeavesAlongSFC import distribute_leaves_along_sfc
from .BottomUpPropagation import bottom_up_propagation as _bottom_up_propagation
from .MultiscaleTreeTopology import (
    multiscale_tree_topology as _multiscale_tree_topology,
)
from .SplitPlan import renumber_in_issue_order


def split_tree(
    peano_tree: Tree,
    decomposition,
    enable_propagate_bottom_up: bool = False,
    enable_optimize_hierarchy: bool = False,
    require_all_children_for_hierarchy_optimization: bool = True,
    periodic_BC: list[bool] | None = None,
    bottom_up_propagation: bool = False,
    multiscale_tree_topology: bool = False,
    #    enable_extract_split_instructions: bool = False,
    #    destination_ranks: list[int] | None = None,
    verbose: bool = False,
) -> tuple[str, str]:
    """
    Split a tree using a staged load-balancing workflow.

    Stages:
    1. distribute_leaves_along_sfc(): Hand the leaves out to the subtrees depth-first
       along the Peano space-filling curve. This is the only traversal order.
    2. _propagate_bottom_up(): Propagate subtree ownership to internal nodes.
    3. _optimize_hierarchy() (optional): Further reduce split complexity by
       promoting complete child sets up the hierarchy.
     4. create_constructor_initialisation_string() (optional): Derive full
         hardcoded constructor configuration from the transformed tree.

    Args:
        peano_tree: Tree to split (modified in place).
        number_of_subtrees: Total number of subtrees to create.
        enable_propagate_bottom_up: If True, enable Stage II bottom-up subtree
            propagation after leaf redecomposition.
        enable_optimize_hierarchy: If True, enable Stage III hierarchical
            optimisation to minimise split operations through hierarchy lifting.
        periodic_BC: One flag per axis. Peano never hands over cells along a
            periodic boundary, so these cells stay on tree 0. If you pass the
            periodic boundary conditions of your experiment, Stage I keeps
            the leaves along periodic boundaries on tree 0, too, and counts
            them towards tree 0's share. None means no periodic boundaries.
        bottom_up_propagation: If True, hand the ancestors of the leaves to the tree of their
            descendants if all of them agree (second pass of the quantised decomposition, see
            BottomUpPropagation.bottom_up_propagation()). The trees then fork as soon as the mesh has
            reached the level of their root cells (create_constructor_initialisation_string(), `early_forks`),
            and the trees are numbered in the order of issue.
        multiscale_tree_topology: If True, additionally fuse the partitions into a multiscale tree topology of trees which fork
            one coarse cell and split again (third pass, MultiscaleTreeTopology.multiscale_tree_topology()).
        require_all_children_for_hierarchy_optimization: Stage III guard for
            parent promotion. If True (default), a parent is only considered if
            all 3^d children exist. If False, Stage III may also promote mixed
            parents with partial child sets.
        enable_extract_split_instructions: If True, run Stage IV and return the
            derived `(hardcoded_config, hardcoded_mode)`.
        destination_ranks: Optional destination rank list for Stage IV. If not
            provided, it defaults to target subtree IDs.
        verbose: If True, Stage IV prints extracted hardcoded parameters.

    Notes:
        - All stages after Stage I are optional.
        - The tree is modified in place by the enabled transformation stages.
        - If number_of_subtrees <= 1, no transformation stage runs.
        - Stage III requires Stage II to have been applied first for correctness.


    @todo Dmitry We have to update the docu once we have converged the codes.
                 So this can wait, but it remains a todo. Also, there has to
                 be a different way to split up the leaves:

    @todo Dmitry At the moment, I do not see how you determine how many cells
                 you assign to each tree? I assume there's a helper somewhere.
                 I'm not sure if we also want to have splittings, where we can
                 configure the min number of cells per tree. Not sure how to
                 best inject that, i.e. will need your advise.


    """
    has_leaves_to_split, moved_nodes = distribute_leaves_along_sfc(
        peano_tree,
        decomposition=decomposition,
        periodic_BC=periodic_BC,
    )

    if not has_leaves_to_split:
        return no_split_result("No leaf nodes found in subtree 0 to split.")

    #    if enable_propagate_bottom_up:
    #        _propagate_bottom_up(peano_tree)

    if enable_optimize_hierarchy:
        _optimize_hierarchy(
            peano_tree,
            require_all_children=require_all_children_for_hierarchy_optimization,
        )

    # Update tree metadata after all stages
    peano_tree._subtree_count = len(decomposition)
    peano_tree.update_split_pattern()
    if bottom_up_propagation or multiscale_tree_topology:
        _bottom_up_propagation(peano_tree)
        if multiscale_tree_topology:
            _multiscale_tree_topology(peano_tree)
        renumber_in_issue_order(peano_tree)

    if verbose:
        print(f"Splitting complete. Subtree count: {peano_tree._subtree_count}")
        print(f"Leaf decomposition: {moved_nodes}")
        print(f"Split pattern: {peano_tree._split_pattern}")

    # if enable_extract_split_instructions:
    #    from toolbox.loadbalancing.api.output.Hardcoded import create_constructor_initialisation_string##

    #    if destination_ranks is None:
    #        _, _, _, subtrees = extract_split_instructions(peano_tree)
    #        destination_ranks = [int(subtree) for subtree in subtrees]

    #    return create_constructor_initialisation_string(
    #        peano_tree,
    #        destination_ranks,
    #        verbose=verbose,
    #    )

    # return ("", "")


def propagate_bottom_up(peano_tree: Tree) -> None:
    """

    Propagate information bottom-up

    This correponds to the second stage of the staged load-balancing workflow.

    Propagate subtree assignments from leaves to internal nodes in a bottom-up pass.
    For each existing non-leaf node, if all existing children belong to the same
    subtree, assign the parent to that subtree.

    ## Implementation

    We work from finest to the coarsest level. On each level, we trigger an
    iterative process (while loop) for each colour (tree number) `k` that we
    find:

    ### Check if all kids of one cell belong to the same tree

    For a cell on level `level`, we run over all 3^d children (counter `child_a`
    and `child_b`). There is a set, and we add all the child tree numbers to this
    set. Once we have visited all children, we can check the set cardinality:
    If the set cardinality equals 1, all children are assigned to the same
    tree. We therefore can assign the parent to this tree number, too.

    ### Make decision if to assign the parent

    If all kids belong to the same tree, we can propagate this ownership one
    level up. However, we do this for a tree `k` if and only if the following
    tests pass:

    There could be multiple nodes `k` within the tree that span all together a
    forest of small trees. Let `max_k` be the maximum level of these root nodes
    within the forest, and let `min_k` be the minimum level.

    We assign an arbitrary node from another tree colour
    the colour `k` if and only if

    - `max_k - min_k` becomes smaller through the assignment, or;
    - `max_k - min_k = 0` and we could group all root nodes of `k` into
      k/3^d coarser nodes.

    ###  Rationale

    The reason is that we don't want to propagate too aggressively bottom-up.
    Eventually, our goal is to introduce a hierarchy over the trees. For this,
    it helps us if all the root nodes of tree `k` are on the same level. In this
    case, we can determine (likely) one parent `k' and then tell `k' to fork x
    times where x is the number of roots within the forest of `k`.

    Therefore, we try to ensure that `max_k - min_k` becomes smaller and smaller.
    This implies that, in an adaptive mesh, we try to group all the fine mesh
    parts together first.

    Eventually, all root nodes of the forest `k` will end up on the one and same
    level. It could now be that we could move all of them one level up. This
    is covered by the second case distinction.

    @todo Dmitry the check above is not implemented yet an causes the algorithm
                 to fail later on
    Args:
        peano_tree: Tree to update (modified in place).

    Returns:
        None.

    Notes:
        - Operates from finest internal level to root.
        - Preserves node existence flags (`weight`).
        - Parents with mixed-child subtree assignments remain unchanged.
        - Intended to run after Stage I (`distribute_leaves_along_sfc()`).
    """
    print("Updating non-leaf node assignments to maintain tree topology...")

    for level in range(
        peano_tree._max_level - 2, -1, -1
    ):  # Skip finest level (only leaves)
        size = 3 ** (level + 1)

        if peano_tree._dimension == 2:
            for a in range(size):
                for b in range(size):
                    current_node = peano_tree._tree_arrays[level][a][b]
                    if current_node[0] == 1:  # Node exists
                        # Check children assignments
                        child_subtrees = set()
                        child_size = 3 ** (level + 2)

                        # Collect subtree IDs of all existing children
                        for child_a in range(3 * a, min(3 * (a + 1), child_size)):
                            for child_b in range(3 * b, min(3 * (b + 1), child_size)):
                                child_node = peano_tree._tree_arrays[level + 1][
                                    child_a
                                ][child_b]
                                if child_node[0] == 1:  # Child exists
                                    child_subtrees.add(child_node[1])

                        # If all children belong to the same subtree, assign parent to that subtree
                        if len(child_subtrees) == 1:
                            target_subtree = list(child_subtrees)[0]
                            peano_tree._tree_arrays[level][a][b] = (1, target_subtree)

        elif peano_tree._dimension == 3:
            for a in range(size):
                for b in range(size):
                    for c in range(size):
                        current_node = peano_tree._tree_arrays[level][a][b][c]
                        if current_node[0] == 1:  # Node exists
                            # Check children assignments
                            child_subtrees = set()
                            child_size = 3 ** (level + 2)

                            # Collect subtree IDs of all existing children
                            for child_a in range(3 * a, min(3 * (a + 1), child_size)):
                                for child_b in range(
                                    3 * b, min(3 * (b + 1), child_size)
                                ):
                                    for child_c in range(
                                        3 * c, min(3 * (c + 1), child_size)
                                    ):
                                        child_node = peano_tree._tree_arrays[level + 1][
                                            child_a
                                        ][child_b][child_c]
                                        if child_node[0] == 1:  # Child exists
                                            child_subtrees.add(child_node[1])

                            # If all children belong to the same subtree, assign parent to that subtree
                            if len(child_subtrees) == 1:
                                target_subtree = list(child_subtrees)[0]
                                peano_tree._tree_arrays[level][a][b][c] = (
                                    1,
                                    target_subtree,
                                )

    print("Non-leaf node assignment update completed.")


def _optimize_hierarchy(peano_tree: Tree, require_all_children: bool = True) -> None:
    """
    Stage III of the staged load-balancing workflow.

        Minimise the total number of split operations whilst preserving load balance
        established by Stage II. The algorithm lifts split decisions up the tree hierarchy
        by promoting a parent on level L-1 to the dominant subtree among its children
        on level L.

        Hierarchy lifting is applicable when:
        - All children of a parent exist (count equals 3^d, where d is the spatial
            dimensions count: d=2 -> 9 children, d=3 -> 27 children)
        - Children are mixed across at least two subtrees
        - A dominant child subtree M exists (largest child count)
        - The dominant subtree differs from the current parent subtree and yields a
            reduction of lower-level split pressure

        When these conditions are met, the parent is reassigned to the dominant subtree.
        Remaining child subtrees stay on level L, but their source parent subtree is now
        the updated one (which effectively moves part of splitting upwards).

    The algorithm operates bottom-up from finest to coarsest level(s), iteratively
    lifting applicable promotions until no further reductions are possible.

    Args:
        peano_tree: Tree to update (modified in place).
        Required precondition: Stage II (bottom-up propagation) must have been
        applied first to ensure non-leaf subtree consistency.
        require_all_children: If True (default), only promote parents whose
        full 3^d child set exists. If False, also allow promotions for mixed
        partial child sets.

    Returns:
        None.

    Notes:
        - This function is intended to run after `_propagate_bottom_up()`.
        - Preserves node existence flags (`weight`).
        - Modifies only subtree assignments to reduce split operation count.
        - Multi-pass iteration allows cascading promotions up the tree.
        - The "all children in one subtree" case is already resolved by Stage II;
          Stage III primarily targets mixed-child parents.
    """
    print("Stage III: Optimising hierarchy to minimise split operations...")

    dimensions = peano_tree._dimension
    max_level = peano_tree._max_level
    children_per_parent = 3**dimensions

    def _dominant_subtree(child_subtrees: list[int], parent_subtree: int) -> int | None:
        """
        Pick a promotion target from mixed child subtree assignments.

        Returns the dominant subtree id when promotion is beneficial, otherwise None.
        """
        if require_all_children and len(child_subtrees) != children_per_parent:
            return None

        counts: dict[int, int] = {}
        for subtree in child_subtrees:
            counts[subtree] = counts.get(subtree, 0) + 1

        if len(counts) <= 1:
            # Stage II already covers this case.
            return None

        # Deterministic tie-break: larger count first, then larger subtree id.
        ranked = sorted(
            counts.items(), key=lambda item: (item[1], item[0]), reverse=True
        )
        dominant_subtree, dominant_count = ranked[0]

        if dominant_subtree == parent_subtree:
            return None

        # Do not move ownership "backward" to an earlier subtree.
        if dominant_subtree < parent_subtree:
            return None

        parent_count = counts.get(parent_subtree, 0)
        if dominant_count <= parent_count:
            return None

        return dominant_subtree

    # Iterate until no more optimisations can be made
    made_changes = True
    pass_count = 0

    while made_changes:
        made_changes = False
        pass_count += 1

        # Work from finest internal level to root (bottom-up)
        for level in range(max_level - 2, -1, -1):
            size = 3 ** (level + 1)

            if dimensions == 2:
                for a in range(size):
                    for b in range(size):
                        parent_node = peano_tree._tree_arrays[level][a][b]
                        if parent_node[0] != 1:  # Parent doesn't exist
                            continue

                        # Collect all children's subtree assignments
                        child_subtrees = []
                        child_size = 3 ** (level + 2)

                        for child_a in range(3 * a, min(3 * (a + 1), child_size)):
                            for child_b in range(3 * b, min(3 * (b + 1), child_size)):
                                child_node = peano_tree._tree_arrays[level + 1][
                                    child_a
                                ][child_b]
                                if child_node[0] == 1:  # Child exists
                                    child_subtrees.append(child_node[1])

                        target_subtree = _dominant_subtree(
                            child_subtrees=child_subtrees,
                            parent_subtree=parent_node[1],
                        )

                        if target_subtree is not None:
                            peano_tree._tree_arrays[level][a][b] = (1, target_subtree)
                            made_changes = True

            elif dimensions == 3:
                for a in range(size):
                    for b in range(size):
                        for c in range(size):
                            parent_node = peano_tree._tree_arrays[level][a][b][c]
                            if parent_node[0] != 1:  # Parent doesn't exist
                                continue

                            # Collect all children's subtree assignments
                            child_subtrees = []
                            child_size = 3 ** (level + 2)

                            for child_a in range(3 * a, min(3 * (a + 1), child_size)):
                                for child_b in range(
                                    3 * b, min(3 * (b + 1), child_size)
                                ):
                                    for child_c in range(
                                        3 * c, min(3 * (c + 1), child_size)
                                    ):
                                        child_node = peano_tree._tree_arrays[level + 1][
                                            child_a
                                        ][child_b][child_c]
                                        if child_node[0] == 1:  # Child exists
                                            child_subtrees.append(child_node[1])

                            target_subtree = _dominant_subtree(
                                child_subtrees=child_subtrees,
                                parent_subtree=parent_node[1],
                            )

                            if target_subtree is not None:
                                peano_tree._tree_arrays[level][a][b][c] = (
                                    1,
                                    target_subtree,
                                )
                                made_changes = True

    print(
        f"Hierarchy optimisation completed in {pass_count} pass(es). "
        f"Total split operations reduced."
    )


def generate_tree_yaml(peano_tree: Tree, output_yaml_file: str) -> None:
    """
    Generate a YAML file describing the complete tree structure with spatial layout.

    ## YAML Structure

    The output contains:
    - **Tree Metadata**: Name, dimensions, domain boundaries, leaf counts
    - **Split Summary**: Distribution statistics across subtrees
    - **Level Data**: Complete spatial arrays for each refinement level

    ## Spatial Array Format

    Each level contains a spatial representation:
    - **2D**: Row-indexed arrays with comma-separated (weight,subtree_id) tuples
    - **3D**: Plane-row indexed arrays with nested structure
    - **Indexing**: 0-based indexing for both rows and planes

    ## Data Format Example

    ```yaml
    tree_structure:
      - level: 1
        size: 3
        data:
          0: "(1,0), (1,0), (1,1)"
          1: "(1,1), (1,1), (1,2)"
          2: "(1,2), (1,2), (1,2)"
    ```

    ## Integration with Peano

    The YAML format is designed for:
    - Direct import into Peano's hardcoded load balancer
    - Visualization tools and analysis scripts
    - Checkpoint/restart mechanisms for offline decomposition

    ## Technical Details

    - Preserves exact spatial relationships from tree arrays
    - Maintains type consistency (all values converted to int)
    - Uses safe YAML dumping to prevent formatting issues

    Args:
        peano_tree: Tree object to generate YAML from
        output_yaml_file: Path to the output YAML file

    Returns:
        None

    Raises:
        IOError: If file cannot be written due to permissions or disk space

    Note:
        Large trees may generate substantial YAML files. Consider file system
        constraints when processing high-resolution adaptive meshes.
    """
    # Convert tree arrays to readable format
    tree_levels = []

    for level in range(peano_tree._max_level):
        size = 3 ** (level + 1)

        # Create dictionary with row numbers as keys
        level_data = {}

        if peano_tree._dimension == 2:
            # Convert 2D array to numbered rows (0-indexed)
            for a in range(size):
                row_data = []
                for b in range(size):
                    weight, subtree_id = peano_tree._tree_arrays[level][a][b]
                    row_data.append(f"({int(weight)},{int(subtree_id)})")
                level_data[a] = ", ".join(row_data)  # Keep 0-indexed rows

        elif peano_tree._dimension == 3:
            # Convert 3D array to numbered planes and rows (0-indexed)
            for a in range(size):
                plane_data = {}
                for b in range(size):
                    row_data = []
                    for c in range(size):
                        weight, subtree_id = peano_tree._tree_arrays[level][a][b][c]
                        row_data.append(f"({int(weight)},{int(subtree_id)})")
                    plane_data[b] = ", ".join(row_data)  # Changed to 0-indexed rows
                level_data[a] = plane_data  # Changed to 0-indexed planes

        tree_levels.append({"level": level + 1, "size": size, "data": level_data})

    # Create the complete YAML structure
    split_data = {
        "title": f"Complete Tree Structure from {peano_tree._name}",
        "description": "Spatial representation of tree with (weight, subtree_id) tuples",
        "version": "2.0",
        "tree_info": {
            "name": peano_tree._name,
            "dimension": peano_tree._dimension,
            "max_level": peano_tree._max_level,
            "domain_offset": list(peano_tree._domain_offset),
            "domain_size": list(peano_tree._domain_size),
            "total_leaf_count": int(peano_tree._leaf_count),
            "subtree_count": peano_tree._subtree_count,
        },
        "split_summary": {
            "subtree_decomposition": [int(count) for count in peano_tree._split_pattern]
        },
        "tree_structure": tree_levels,
    }

    try:
        with open(output_yaml_file, "w") as file:
            yaml.dump(split_data, file, default_flow_style=False, sort_keys=False)
        print(f"Complete tree structure written to {output_yaml_file}")
    except IOError as e:
        print(f"Error writing to YAML file: {e}")


def reset_tree_to_single_subtree(peano_tree: Tree) -> Tree:
    """
    Reset all tree nodes to belong to subtree 0, effectively erasing all splitting.

    ## Use Cases

    - **Algorithm Testing**: Reset to known state between experiments
    - **Re-splitting**: Clear previous decomposition before applying new strategy
    - **Debugging**: Return to simple single-subtree configuration

    ## Implementation Details

    - Preserves all node weights (existence flags)
    - Only modifies subtree assignments (sets all to 0)
    - Updates tree metadata (subtree_count, split_pattern) consistently

    Args:
        peano_tree: Tree object to reset

    Returns:
        Modified Tree object with all nodes assigned to subtree 0

    Note:
        This operation is irreversible - previous subtree assignments are lost.
        Consider generating YAML backup before reset if preservation is needed.
    """
    print(f"Resetting tree '{peano_tree._name}' - moving all nodes to subtree 0")

    # Reset all nodes in all levels to subtree 0
    for level in range(peano_tree._max_level):
        size = 3 ** (level + 1)

        if peano_tree._dimension == 2:
            for a in range(size):
                for b in range(size):
                    current_node = peano_tree._tree_arrays[level][a][b]
                    if current_node[0] == 1:  # Node exists (weight = 1)
                        # Reset to subtree 0 while preserving weight
                        peano_tree._tree_arrays[level][a][b] = (1, 0)

        elif peano_tree._dimension == 3:
            for a in range(size):
                for b in range(size):
                    for c in range(size):
                        current_node = peano_tree._tree_arrays[level][a][b][c]
                        if current_node[0] == 1:  # Node exists (weight = 1)
                            # Reset to subtree 0 while preserving weight
                            peano_tree._tree_arrays[level][a][b][c] = (1, 0)

    # Update tree metadata after reset
    peano_tree._subtree_count = 1
    peano_tree.update_split_pattern()

    print(
        f"Reset completed. All {int(peano_tree._leaf_count)} nodes now belong to subtree 0"
    )
    print(f"New split pattern: {peano_tree._split_pattern}")

    return peano_tree


def extract_split_instructions(
    peano_tree: Tree,
) -> tuple[list[int], list[int], list[int], list[bool]]:
    """
    Stage IV of the staged load-balancing workflow.

    Derive the enumerated splits for Peano's hardcoded load balancer from a split tree.

    The function scans the tree arrays and reconstructs a sequence of splits
    which replays the observed decomposition with
    toolbox::loadbalancing::strategies::Hardcoded. Entry k of each returned
    list describes the kth split. The C++ strategy decides itself when to
    issue the kth split, i.e. there is no notion of mesh sweeps here.

    A split is emitted whenever, on some level, a cell with `subtree_id > 0` exists
    whose parent exists and has a different subtree id (i.e. the subtree gets introduced
    across a parent–child edge). Level 0 has no parent; any cells with `subtree_id > 0`
    on level 0 are treated as introduced from subtree 0.

    **BottomUp vs AggressiveTopDown extraction**

    The level at which a split is emitted depends on how many distinct introduction
    levels the subtree has:

    - *AggressiveTopDown* (single introduction level): a split is emitted at that one
      level.
    - *BottomUp* (multiple introduction levels): the subtree's forest of root cells does
      not all reside on the same level. In BottomUp mode, Peano propagates the split
      upward from the finest level automatically, so there must be no split instruction
      higher up the tree. A **single** split is therefore emitted at the **finest**
      introduction level (the deepest level at which any root cell of the subtree
      borders a parent of a different subtree). Coarser introduction levels are
      suppressed.

    The splits are ordered from coarse to fine emission level and, within a level,
    by subtree id.

    Mapping:
    - `splittingTrees` is the unique parent subtree id for all introduced cells on the
      emitted level, or 0 if ambiguous.
    - `numberOfCells` is the count of introduced cells on the emitted level.
    - `subTrees` are subtree ids (not MPI ranks); map them to destination ranks
      separately.
    - `bottomUpFlags` is a per-split boolean that is `True` when the corresponding
      subtree has multiple introduction levels (BottomUp) and `False` otherwise
      (AggressiveTopDown).

    Args:
        peano_tree: Input tree with subtree assignments.

    Returns:
        Tuple `(splittingTrees, numberOfCells, subTrees, bottomUpFlags)`
        suitable for building a `Hardcoded` configuration.

    Note:
        This helper is intended for *offline replay* of an already-computed split pattern.
        It does not modify the tree.
    """
    if peano_tree._subtree_count <= 1:
        print("No splits to extract - tree has only one subtree")
        return ([], [], [], [])

    dim = peano_tree._dimension
    max_level = peano_tree._max_level

    def count_cells_on_level(subtree_id: int, level: int) -> int:
        """Count existing cells (weight==1) on a given level that belong to subtree_id."""
        size = 3 ** (level + 1)
        count = 0
        if dim == 2:
            for a in range(size):
                for b in range(size):
                    w, s = peano_tree._tree_arrays[level][a][b]
                    if w == 1 and s == subtree_id:
                        count += 1
        else:
            for a in range(size):
                for b in range(size):
                    for c in range(size):
                        w, s = peano_tree._tree_arrays[level][a][b][c]
                        if w == 1 and s == subtree_id:
                            count += 1
        return count

    def parent_subtrees_for_introduced_cells(
        subtree_id: int, level: int
    ) -> tuple[int, set[int]]:
        """
        Return (count, parent_ids) for cells of subtree_id at given level that are
        'introduced' wrt their parent: parent exists and parent_subtree != subtree_id.
        """
        if level <= 0:
            return (0, set())

        size = 3 ** (level + 1)
        count = 0
        parent_ids: set[int] = set()

        if dim == 2:
            for a in range(size):
                for b in range(size):
                    w, s = peano_tree._tree_arrays[level][a][b]
                    if w != 1 or s != subtree_id:
                        continue
                    pa, pb = a // 3, b // 3
                    pw, ps = peano_tree._tree_arrays[level - 1][pa][pb]
                    if pw == 1 and ps != subtree_id:
                        count += 1
                        parent_ids.add(ps)
        else:
            for a in range(size):
                for b in range(size):
                    for c in range(size):
                        w, s = peano_tree._tree_arrays[level][a][b][c]
                        if w != 1 or s != subtree_id:
                            continue
                        pa, pb, pc = a // 3, b // 3, c // 3
                        pw, ps = peano_tree._tree_arrays[level - 1][pa][pb][pc]
                        if pw == 1 and ps != subtree_id:
                            count += 1
                            parent_ids.add(ps)

        return (count, parent_ids)

    split_operations = []

    for target_subtree in range(1, peano_tree._subtree_count):
        # ------------------------------------------------------------------
        # Collect *all* levels at which this subtree is "introduced", i.e.
        # levels where at least one cell of the subtree borders a parent cell
        # that belongs to a different subtree (or level 0, which has no parent).
        # ------------------------------------------------------------------
        introductions: dict[int, tuple[int, set[int]]] = {}

        # Level 0: no parent edge – any existing cells are introduced from subtree 0.
        moved_level0 = count_cells_on_level(target_subtree, level=0)
        if moved_level0 > 0:
            introductions[0] = (moved_level0, {0})

        # Levels >= 1: introduced across parent–child edges.
        for level in range(1, max_level):
            moved_cells, parent_ids = parent_subtrees_for_introduced_cells(
                target_subtree, level
            )
            if moved_cells > 0:
                introductions[level] = (moved_cells, parent_ids)

        if not introductions:
            continue

        # ------------------------------------------------------------------
        # Decide the emission level.
        #
        # AggressiveTopDown – subtree roots all live on one level: emit there.
        #
        # BottomUp – roots span multiple levels (bottom-up propagation left
        # some coarser cells partially assigned).  In BottomUp mode Peano
        # propagates the split upward by itself, so the forest of the new
        # subtree must appear only once – at the finest introduction level.
        # Coarser introduction levels are therefore suppressed.
        # ------------------------------------------------------------------
        is_bottom_up = len(introductions) > 1
        emit_level = (
            max(introductions.keys())
            if is_bottom_up
            else next(iter(introductions.keys()))
        )

        num_cells, parent_ids = introductions[emit_level]
        source_subtree = next(iter(parent_ids)) if len(parent_ids) == 1 else 0

        split_operations.append(
            {
                "source_subtree": source_subtree,
                "target_subtree": target_subtree,
                "num_cells": num_cells,
                "level": emit_level,
                "is_bottom_up": is_bottom_up,
            }
        )

    split_operations.sort(key=lambda op: (op["level"], op["target_subtree"]))

    splittingTrees = [op["source_subtree"] for op in split_operations]
    numberOfCells = [op["num_cells"] for op in split_operations]
    subTrees = [op["target_subtree"] for op in split_operations]
    bottomUpFlags = [op["is_bottom_up"] for op in split_operations]

    return (splittingTrees, numberOfCells, subTrees, bottomUpFlags)
