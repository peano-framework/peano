"""
Reusable tree builder functions for integration tests.

Each function constructs and returns a fresh :class:`Tree` instance with all
cells initially assigned to subtree 0.  The trees are intentionally kept small
and correspond to the reference diagrams under
``documentation/toolbox/loadbalancing/``.
"""

import numpy as np

from toolbox.loadbalancing.api.Tree import Tree
from toolbox.loadbalancing.api.input.RegularGridGenerator import RegularGridGenerator


def build_stage3_mixed_parent_case_2d() -> tuple[Tree, tuple[int, int]]:
    """
    Build a 2D tree where Stage III can promote a mixed parent.

    The returned parent coordinates identify the level-0 parent whose children
    are configured with a dominant subtree assignment.
    """
    tree = RegularGridGenerator(name="pytest-stage3-integration-2d", max_level=2, dimensions=2, domain_offset=[0.0, 0.0], domain_size=[1.0, 1.0])

    parent_level = 0
    child_level = 1
    parent_coords = (0, 0)

    # Parent starts in subtree 0.
    tree._tree_arrays[parent_level][parent_coords] = (1, 0)

    children = [
        (a, b)
        for a in range(3 * parent_coords[0], 3 * parent_coords[0] + 3)
        for b in range(3 * parent_coords[1], 3 * parent_coords[1] + 3)
    ]

    # Mixed children with subtree 2 dominant.
    for coords in children[:5]:
        tree._tree_arrays[child_level][coords] = (1, 2)
    for coords in children[5:8]:
        tree._tree_arrays[child_level][coords] = (1, 0)
    tree._tree_arrays[child_level][children[8]] = (1, 1)

    return tree, parent_coords
