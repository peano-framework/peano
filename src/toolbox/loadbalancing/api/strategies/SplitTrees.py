# This file is part of the ExaHyPE2 project. For conditions of decomposition and
# use, please see the copyright notice at www.peano-framework.org

import yaml
from ..Tree import Tree
from .Utils import no_split_result

from . import NeighbourBalancing
from .LeavesAlongSFC import distribute_leaves_along_sfc
from .BottomUpPropagation import bottom_up_propagation as _bottom_up_propagation
from .MultiscaleTreeTopology import Mode as MultiscaleTreeTopologyMode
from .MultiscaleTreeTopology import (
    multiscale_tree_topology as _multiscale_tree_topology,
)
from .SplitPlan import (
    curve_order_violations,
    extract_split_plan,
    renumber_in_issue_order,
)


def split_tree(
    peano_tree: Tree,
    decomposition,
    enable_optimize_hierarchy: bool = False,
    require_all_children_for_hierarchy_optimization: bool = True,
    periodic_BC: list[bool] | None = None,
    multiscale_tree_topology: MultiscaleTreeTopologyMode = MultiscaleTreeTopologyMode.Off,
    verbose: bool = False,
) -> tuple[str, str]:
    """!
    Split a tree using a staged load-balancing workflow.

    ## Stages:

    1. distribute_leaves_along_sfc(): Hand the leaves out to the subtrees depth-first
       along the Peano space-filling curve. This is the only traversal order.
    2. _optimize_hierarchy() (optional): Further reduce split complexity by
       promoting complete child sets up the hierarchy.
    3. bottom_up_propagation(): Hand the ancestors of the leaves to the tree of their
       descendants if all of them agree. Without it, the plan could not obey the rule of
       ADR 0005.
    4. multiscale_tree_topology() (optional). With post-smoothing, the largest and
       smallest trees then exchange leaves with their siblings, parent or children, and
       the stages 2 to 4 run again.
    5. renumber_in_issue_order(): Number the trees in the order of their splits.

    ## Arguments:

    @param peano_tree: Tree
        Tree to split (modified in place).

    @param decomposition: list[int]
        Number of leaves per subtree.

    @param enable_optimize_hierarchy: bool
        If True, enable hierarchical optimisation to minimise split
        operations through hierarchy lifting.

    @param require_all_children_for_hierarchy_optimization: bool
        Stage III guard for parent promotion. If True (default), a parent is
        only considered if all 3^d children exist. If False, Stage III may
        also promote mixed parents with partial child sets.

    @param periodic_BC: list[bool] | None
        One flag per axis. Peano never hands over cells along a periodic
        boundary, so these cells stay on tree 0. If you pass the periodic
        boundary conditions of your experiment, Stage 1 keeps the leaves
        along periodic boundaries on tree 0, too, and counts them towards
        tree 0's share. None means no periodic boundaries.

    @param multiscale_tree_topology: MultiscaleTreeTopology.Mode
        Unless Off, fuse the partitions into a multiscale tree
        topology of trees which fork one coarse cell and split again
        (MultiscaleTreeTopology.multiscale_tree_topology()). Stage 1 then also moves
        cuts to the edges of coarse cells where this does not harm the balance
        (NeighbourBalancing.align_with_coarse_cells()), so fewer coarse cells are
        shared between trees and remain on tree 0.
        OnWithPostSmoothing adds
        NeighbourBalancing.balance_extreme_chunks_with_relatives(): The largest and
        smallest trees exchange leaves with their siblings, parent or children, as long
        as the tree topology does not change. The fixed cuts of the decomposition do not
        apply.

    @param verbose: bool
        If True, print the decomposition.

    ## Notes:

        - The tree is modified in place.
        - If number_of_subtrees <= 1, no transformation stage runs.


    @todo Dmitry We have to update the docu once we have converged the codes.
                 So this can wait, but it remains a todo. Also, there has to
                 be a different way to split up the leaves:

    @todo Dmitry At the moment, I do not see how you determine how many cells
                 you assign to each tree? I assume there's a helper somewhere.
                 I'm not sure if we also want to have splittings, where we can
                 configure the min number of cells per tree. Not sure how to
                 best inject that, i.e. will need your advise.


    """
    if not isinstance(multiscale_tree_topology, MultiscaleTreeTopologyMode):
        raise TypeError(
            "multiscale_tree_topology has to be a MultiscaleTreeTopology.Mode, "
            f"not {multiscale_tree_topology!r}"
        )
    topology_is_on = multiscale_tree_topology != MultiscaleTreeTopologyMode.Off

    def colour_inner_cells():
        """! Stages 2 to 4, i.e. everything which follows the colouring of the leaves"""
        if enable_optimize_hierarchy:
            _optimize_hierarchy(
                peano_tree,
                require_all_children=require_all_children_for_hierarchy_optimization,
            )

        # Update tree metadata after all stages
        peano_tree._subtree_count = len(decomposition)
        peano_tree.update_split_pattern()
        _bottom_up_propagation(peano_tree)
        if topology_is_on:
            _multiscale_tree_topology(peano_tree)

    has_leaves_to_split, moved_nodes = distribute_leaves_along_sfc(
        peano_tree,
        decomposition=decomposition,
        periodic_BC=periodic_BC,
        align_with_coarse_cells=topology_is_on,
        post_smoothing=(
            (
                lambda **curve: _balance_with_relatives(
                    peano_tree, colour_inner_cells, **curve
                )
            )
            if multiscale_tree_topology
            == MultiscaleTreeTopologyMode.OnWithPostSmoothing
            else None
        ),
    )

    if not has_leaves_to_split:
        return no_split_result("No leaf nodes found in subtree 0 to split.")

    colour_inner_cells()
    renumber_in_issue_order(peano_tree)

    if verbose:
        print(f"Splitting complete. Subtree count: {peano_tree._subtree_count}")
        print(f"Leaf decomposition: {moved_nodes}")
        print(f"Split pattern: {peano_tree._split_pattern}")


def _balance_with_relatives(
    peano_tree: Tree, colour_inner_cells, ends, colour_chunks, **curve
) -> list[int]:
    """!
    Post-smoothing of the multiscale tree topology

    The relatives of a tree are its siblings, its parent and its children in the split
    plan of the given ends. A move
    of leaves is only accepted if all trees keep their parents and if the plan does not
    get more SplitPlan.curve_order_violations(), which we find out by colouring the tree
    with the new ends.

    ## Arguments:

    @param peano_tree: toolbox.loadbalancing.api.Tree.Tree
      Tree (its colouring is overwritten).

    @param colour_inner_cells: callable
      Colours the inner cells once the leaves have their trees.

    @param ends: [int]
      End of each chunk of the trees 1, 2, ...

    @param colour_chunks: callable
      Colours the leaves according to ends.

    @param curve: dict
      Further arguments of NeighbourBalancing.balance_extreme_chunks_with_relatives().

    ## Returns:

    The new ends.
    """

    def topology(candidate):
        colour_chunks(candidate)
        colour_inner_cells()
        parents = {
            split.target: split.parents for split in extract_split_plan(peano_tree)
        }
        return parents, len(curve_order_violations(peano_tree))

    initial, initial_violations = topology(ends)

    verdicts = {}

    def accept(candidate):
        # Each check colours the whole tree, and the search proposes the same ends
        # again after each move.
        if tuple(candidate) not in verdicts:
            parents, violations = topology(candidate)
            verdicts[tuple(candidate)] = (
                parents == initial and violations <= initial_violations
            )
        return verdicts[tuple(candidate)]

    # Chunk i belongs to tree i+1. The last chunk is tree 0.
    number_of_chunks = len(ends) + 1
    parent = [None] * number_of_chunks
    for tree, parents in initial.items():
        if len(parents) == 1:
            parent[tree - 1] = (parents[0] - 1) % number_of_chunks
    return NeighbourBalancing.balance_extreme_chunks_with_relatives(
        ends,
        parent=parent,
        accept=accept,
        **curve,
    )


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
