# This file is part of the Peano load balancing toolbox. For conditions of
# distribution and use, please see the copyright notice at www.peano-framework.org
import os

import numpy as np

"""!
Visualisation of the outcome of an offline decomposition

The offline load balancing assigns each leaf cell of a toolbox.loadbalancing.api.Tree.Tree
to a tree (subdomain). plot_decomposition() draws this assignment:

- For 3d meshes, three slices through the centre of the domain (xy, xz and yz). Each leaf
  cell which the slice cuts is drawn as a square in the colour of its tree. The slices
  show the adaptive mesh (the cells are outlined) and the shape of the subdomains.
- For 2d meshes, the mesh itself.
- A bar chart with the number of leaf cells per tree, i.e. the load balance, together
  with the optimal share. Its legend states the partition quality, i.e. the size of the
  smallest tree over the size of the biggest one (1 is perfect, 0 means an empty tree).
- The tree topology, i.e. which tree forks which.
- The spacetree of the mesh with each cell in the colour of the tree it is assigned to. Spacetrees with more than
  MAXIMUM_NUMBER_OF_FULLY_DRAWN_LEVELS levels (the root counts as a level) are compacted: of a
  subtree which belongs to one tree entirely, only the top cell is drawn, with "..." below it.

The routine is tied to the Peano logging: Hardcoded.create_constructor_initialisation_string()
calls it if peano4.api.Logger().is_visualisation.
"""

_COLOUR_MAP = "tab20"

MAXIMUM_NUMBER_OF_FULLY_DRAWN_LEVELS = 5


def _leaf_masks_and_owners(tree):
    """!
    Per level of the tree, a boolean array flagging the leaves and an int array with their owner

    @param tree: toolbox.loadbalancing.api.Tree.Tree
      Tree after the split (or any tree: then everything belongs to tree 0).
    """
    result = []
    for level, level_array in enumerate(tree._tree_arrays):
        data = np.array(level_array.tolist())
        exists = data[..., 0] == 1
        owner = data[..., 1].astype(int)
        if level == tree._max_level - 1:
            has_children = np.zeros_like(exists)
        else:
            has_children = np.array(tree._tree_arrays[level + 1].tolist())[..., 0] == 1
            has_children = has_children[(slice(None, None, 3),) * tree._dimension]
        result.append((exists & ~has_children, owner))
    return result


def _slice_polygons(leaves, tree, axis):
    """!
    Squares and owners of all leaves which the plane through the domain centre cuts

    The cell with index n//2 of a level with n=3^k cells per axis holds the centre of the
    domain. @return (polygons, owners) where each polygon is a 4x2 array in the two
    coordinates of the plane (the axes other than axis, in increasing order).
    """
    axes = [a for a in range(3) if a != axis]
    polygons = []
    owners = []
    for level, (mask, owner) in enumerate(leaves):
        n = mask.shape[0]
        index = [slice(None)] * 3
        index[axis] = n // 2
        mask_slice = mask[tuple(index)]
        owner_slice = owner[tuple(index)]
        h = [tree._domain_size[a] / n for a in axes]
        o = [tree._domain_offset[a] for a in axes]
        for i, j in zip(*np.nonzero(mask_slice)):
            x0 = o[0] + i * h[0]
            y0 = o[1] + j * h[1]
            polygons.append(
                [(x0, y0), (x0 + h[0], y0), (x0 + h[0], y0 + h[1]), (x0, y0 + h[1])]
            )
            owners.append(owner_slice[i, j])
    return polygons, owners


def _2d_polygons(leaves, tree):
    polygons = []
    owners = []
    for level, (mask, owner) in enumerate(leaves):
        n = mask.shape[0]
        h = [tree._domain_size[a] / n for a in range(2)]
        o = tree._domain_offset
        for i, j in zip(*np.nonzero(mask)):
            x0 = o[0] + i * h[0]
            y0 = o[1] + j * h[1]
            polygons.append(
                [(x0, y0), (x0 + h[0], y0), (x0 + h[0], y0 + h[1]), (x0, y0 + h[1])]
            )
            owners.append(owner[i, j])
    return polygons, owners


def plot_decomposition(
    tree,
    file_name,
    title=None,
    show=False,
    maximum_number_of_fully_drawn_levels=MAXIMUM_NUMBER_OF_FULLY_DRAWN_LEVELS,
):
    """!
    Write a picture of the decomposition of a tree

    @param tree: toolbox.loadbalancing.api.Tree.Tree
      Tree after SplitTrees.split_tree(), i.e. each leaf knows its owner.

    @param file_name: str
      Name of the image file (e.g. a .png).

    @param title: str or None
      Headline of the figure.

    @param show: bool
      Open the figure in a window without blocking the script (the window stays
      until the user closes it or the script terminates; a headless matplotlib
      backend silently ignores this).

    @param maximum_number_of_fully_drawn_levels: int
      Spacetrees with more levels (root included) are compacted.

    @return str
      The name of the image file written. A PDF of the same figure is written
      next to it (same name, extension .pdf).
    """
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    from matplotlib.colors import ListedColormap, BoundaryNorm

    number_of_trees = max(int(tree.number_of_subtrees), 1)
    colours = plt.get_cmap(_COLOUR_MAP).colors
    colour_map = ListedColormap(
        [colours[i % len(colours)] for i in range(number_of_trees)]
    )
    norm = BoundaryNorm(np.arange(-0.5, number_of_trees + 0.5), number_of_trees)

    leaves = _leaf_masks_and_owners(tree)

    if tree._dimension == 3:
        panels = [
            (2, "slice z = centre", ("x", "y")),
            (1, "slice y = centre", ("x", "z")),
            (0, "slice x = centre", ("y", "z")),
        ]
        figure = plt.figure(figsize=(20, 15))
        grid = figure.add_gridspec(
            3, 4, width_ratios=[1, 1, 1, 1.3], height_ratios=[1, 0.9, 0.9]
        )
        axes = [figure.add_subplot(grid[0, i]) for i in range(4)]
        topology_axes = figure.add_subplot(grid[1, :])
        for axis_id, (axis, name, labels) in enumerate(panels):
            polygons, owners = _slice_polygons(leaves, tree, axis)
            _draw(
                axes[axis_id],
                polygons,
                owners,
                colour_map,
                norm,
                tree,
                [a for a in range(3) if a != axis],
                labels,
                name,
            )
        bar_axes = axes[3]
    else:
        figure = plt.figure(figsize=(11, 15))
        grid = figure.add_gridspec(3, 2, height_ratios=[1, 0.9, 0.9])
        axes = [figure.add_subplot(grid[0, i]) for i in range(2)]
        topology_axes = figure.add_subplot(grid[1, :])
        polygons, owners = _2d_polygons(leaves, tree)
        _draw(
            axes[0],
            polygons,
            owners,
            colour_map,
            norm,
            tree,
            [0, 1],
            ("x", "y"),
            "mesh",
        )
        bar_axes = axes[1]

    counts = np.asarray(tree._split_pattern, dtype=float)
    if counts.size == 0:
        counts = np.zeros(1)
    bar_axes.bar(
        range(len(counts)),
        counts,
        color=[colour_map(i) for i in range(len(counts))],
        edgecolor="black",
        linewidth=0.4,
    )
    optimum = counts.sum() / len(counts)
    bar_axes.axhline(
        optimum,
        color="black",
        linestyle="--",
        linewidth=1,
        label=f"optimum {optimum:.0f}",
    )
    # An entry without a line, i.e. the legend shows the text only
    quality = counts.min() / counts.max() if counts.max() > 0 else 0.0
    bar_axes.plot([], [], " ", label=f"partition quality (min/max) = {quality:.3f}")
    # Headroom, such that the legend does not cover the bars
    bar_axes.set_ylim(0, 1.2 * max(counts.max(), 1.0))
    bar_axes.set_xlabel("tree")
    bar_axes.set_ylabel("leaf cells")
    bar_axes.set_title(
        f"load: max/optimum = {counts.max() / optimum:.3f}" if optimum > 0 else "load"
    )
    bar_axes.legend(loc="upper right", fontsize=8)
    if len(counts) <= 40:
        bar_axes.set_xticks(range(len(counts)))

    _draw_topology(topology_axes, tree, colour_map)
    spacetree_axes = figure.add_subplot(grid[2, :])
    _draw_spacetree(
        spacetree_axes, tree, colour_map, maximum_number_of_fully_drawn_levels
    )

    figure.suptitle(
        (title + "\n" if title else "")
        + f"{int(tree.number_of_leaves)} leaf cells, {number_of_trees} trees",
        fontsize=11,
    )
    figure.tight_layout()
    figure.savefig(file_name, dpi=130)
    figure.savefig(os.path.splitext(file_name)[0] + ".pdf")
    if show:
        plt.show(block=False)
        plt.pause(0.001)
    else:
        plt.close(figure)
    return file_name


def _draw(ax, polygons, owners, colour_map, norm, tree, axes, labels, name):
    from matplotlib.collections import PolyCollection

    collection = PolyCollection(
        polygons,
        array=np.asarray(owners),
        cmap=colour_map,
        norm=norm,
        edgecolors="black",
        linewidths=0.15,
    )
    ax.add_collection(collection)
    lo = [tree._domain_offset[a] for a in axes]
    hi = [tree._domain_offset[a] + tree._domain_size[a] for a in axes]
    ax.set_xlim(lo[0], hi[0])
    ax.set_ylim(lo[1], hi[1])
    ax.set_aspect("equal")
    ax.set_xlabel(labels[0])
    ax.set_ylabel(labels[1])
    ax.set_title(name, fontsize=10)


def _draw_topology(ax, tree, colour_map):
    """!
    Draw the tree of trees as a graph

    Each node is a tree (subdomain), coloured as in the slices and labelled with its
    number and its number of leaf cells. An edge from p to c means that tree p splits
    off tree c, and its label gives the number of cells that p hands over in this
    split. The depth of a node is the number of splits between the tree and tree 0.

    @param ax: matplotlib.axes.Axes
      Axes to draw into.

    @param tree: toolbox.loadbalancing.api.Tree.Tree
      Tree after the split.

    @param colour_map: matplotlib.colors.Colormap
      One colour per tree.
    """
    from toolbox.loadbalancing.api.strategies.SplitPlan import extract_split_plan

    plan = extract_split_plan(tree)
    parents = [split.parent for split in plan]
    sizes = [split.number_of_cells for split in plan]
    subtrees = [split.target for split in plan]
    number_of_trees = max(int(tree.number_of_subtrees), 1)
    counts = np.asarray(tree._split_pattern, dtype=int)

    parent_of = {}
    handed_over = {}
    for parent, size, subtree in zip(parents, sizes, subtrees):
        parent_of[subtree] = parent
        handed_over[subtree] = size
    children = {t: [] for t in range(number_of_trees)}
    for subtree, parent in parent_of.items():
        children.setdefault(parent, []).append(subtree)

    depth = {0: 0}
    position = {}
    next_slot = [0]

    def place(node, level):
        depth[node] = level
        kids = sorted(children.get(node, []))
        if not kids:
            position[node] = float(next_slot[0])
            next_slot[0] += 1
        else:
            for kid in kids:
                place(kid, level + 1)
            position[node] = 0.5 * (position[kids[0]] + position[kids[-1]])

    place(0, 0)

    for subtree, parent in parent_of.items():
        x0, y0 = position[parent], -depth[parent]
        x1, y1 = position[subtree], -depth[subtree]
        ax.annotate(
            "",
            xy=(x1, y1),
            xytext=(x0, y0),
            arrowprops=dict(arrowstyle="-|>", color="grey", shrinkA=14, shrinkB=14),
        )
        ax.text(
            0.5 * (x0 + x1),
            0.5 * (y0 + y1),
            str(handed_over[subtree]),
            fontsize=7,
            ha="center",
            va="center",
            color="dimgrey",
            bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.85),
        )
    for node, x in position.items():
        ax.scatter(
            [x],
            [-depth[node]],
            s=900,
            color=colour_map(node),
            edgecolors="black",
            zorder=3,
        )
        ax.text(
            x,
            -depth[node],
            f"{node}\n{counts[node] if node < len(counts) else 0}",
            ha="center",
            va="center",
            fontsize=8,
            zorder=4,
        )
    ax.set_title(
        "tree topology: tree (top) and its leaf cells (bottom); edge label = cells handed over by the split",
        fontsize=10,
    )
    ax.set_xlim(-0.7, max(next_slot[0] - 0.3, 0.7))
    ax.set_ylim(-max(depth.values()) - 0.7, 0.7)
    ax.axis("off")


def _spacetree_colours(tree):
    """!
    Which cells exist and which tree each of them is assigned to, level by level

    @return (exists, colours): one array per level of the tree arrays. The colour of a cell is
    the number of the tree which the tree arrays assign it to, whatever the trees of its
    descendants are.
    """
    exists = []
    colours = []
    for level_array in tree._tree_arrays:
        data = np.array(level_array.tolist())
        exists.append(data[..., 0] == 1)
        colours.append(data[..., 1].astype(int))
    return exists, colours


def _uniform_subtrees(exists, colours, dimension):
    """!
    Per level, flag the cells whose descendants all belong to the same tree as the cell itself

    @param exists: [numpy.ndarray]
      As returned by _spacetree_colours().

    @param colours: [numpy.ndarray]
      As returned by _spacetree_colours().

    @param dimension: int
      2 or 3.
    """
    uniform = [None] * len(exists)
    uniform[-1] = np.ones_like(exists[-1])
    for level in range(len(exists) - 2, -1, -1):
        n = exists[level].shape[0]
        # Bring the 3^d children of each cell into the trailing axes
        blocks = (n, 3) * dimension
        order = tuple(range(0, 2 * dimension, 2)) + tuple(range(1, 2 * dimension, 2))
        shape = (n,) * dimension + (3**dimension,)

        def children(array):
            return array.reshape(blocks).transpose(order).reshape(shape)

        child_matches = (
            children(colours[level + 1]) == colours[level][..., np.newaxis]
        ) & children(uniform[level + 1])
        uniform[level] = (child_matches | ~children(exists[level + 1])).all(axis=-1)
    return uniform


def _draw_spacetree(ax, tree, colour_map, maximum_number_of_fully_drawn_levels):
    """!
    Draw the spacetree of the mesh with the colours of the trees

    The root is at the top, and the children of a cell follow the Peano curve from left to
    right. Each cell, and the edge to its parent, has the colour of the tree the cell is
    assigned to. The root is not part of the tree arrays; it belongs to tree 0. If the
    spacetree has more levels than maximum_number_of_fully_drawn_levels, a subtree whose
    cells all belong to one tree is represented by its top cell with "..." below.

    @param ax: matplotlib.axes.Axes
      Axes to draw into.

    @param tree: toolbox.loadbalancing.api.Tree.Tree
      Tree after the split.

    @param colour_map: matplotlib.colors.Colormap
      One colour per tree.

    @param maximum_number_of_fully_drawn_levels: int
      Threshold for the compaction, root included.
    """
    from matplotlib.collections import LineCollection

    from toolbox.loadbalancing.api.strategies.SFC import (
        Cartesian_to_Peano_2d,
        Cartesian_to_Peano_3d,
    )

    dimension = tree._dimension
    curve_index = Cartesian_to_Peano_3d if dimension == 3 else Cartesian_to_Peano_2d
    exists, colours = _spacetree_colours(tree)
    uniform = _uniform_subtrees(exists, colours, dimension)
    number_of_levels = len(exists) + 1
    compact = number_of_levels > maximum_number_of_fully_drawn_levels

    nodes = []  # (x, level, colour, number of slots below)
    edges = []
    edge_colours = []
    ellipses = []  # (x, level, colour)
    next_slot = [0]

    def place(level, coordinates, colour, is_uniform):
        """! Place the subtree of a cell (level 0 is the root), return its x position"""
        children = []
        if level < len(exists):
            size = 3 ** (level + 1)
            for offset in np.ndindex(*(3,) * dimension):
                child = tuple(3 * c + o for c, o in zip(coordinates, offset))
                if exists[level][child]:
                    children.append((curve_index(child, size), child))
        collapsed = compact and is_uniform and len(children) > 0
        first_slot = next_slot[0]
        if children and not collapsed:
            positions = []
            for _, child in sorted(children):
                child_colour = int(colours[level][child])
                position = place(level + 1, child, child_colour, uniform[level][child])
                positions.append((position, child_colour))
            x = 0.5 * (positions[0][0] + positions[-1][0])
            for p, child_colour in positions:
                edges.append([(x, -level), (p, -level - 1)])
                edge_colours.append(colour_map(child_colour))
        else:
            x = float(next_slot[0])
            next_slot[0] += 1
            if collapsed:
                ellipses.append((x, level, colour))
        nodes.append((x, level, colour, next_slot[0] - first_slot))
        return x

    root_is_uniform = bool(((colours[0] == 0) & uniform[0] | ~exists[0]).all())
    place(0, (0,) * dimension, 0, root_is_uniform)

    # Marker area in points^2: as wide as the slots below the node, within limits
    width = ax.get_position().width * ax.figure.get_figwidth() * 72
    slot = width / max(next_slot[0], 1)
    sizes = [float(np.clip((slot * below) ** 2, 1.0, 60.0)) for _, _, _, below in nodes]

    ax.add_collection(
        LineCollection(edges, colors=edge_colours, linewidths=0.4, zorder=1)
    )
    ax.scatter(
        [x for x, _, _, _ in nodes],
        [-level for _, level, _, _ in nodes],
        s=sizes,
        c=[colour_map(c) for _, _, c, _ in nodes],
        edgecolors=["black" if size >= 20.0 else "none" for size in sizes],
        linewidths=0.3,
        zorder=2,
    )
    for x, level, colour in ellipses:
        ax.text(
            x,
            -level - 0.1,
            "...",
            rotation=90,
            ha="center",
            va="top",
            fontsize=11,
            fontweight="bold",
            color=colour_map(colour),
        )

    depth = max(level for _, level, _, _ in nodes)
    for level in range(depth + 1):
        ax.text(
            -0.005,
            -level,
            f"level {level}",
            transform=ax.get_yaxis_transform(),
            ha="right",
            va="center",
            fontsize=8,
        )
    ax.set_xlim(-1, max(next_slot[0], 1))
    ax.set_ylim(-depth - 1.4, 0.5)

    # Arrow below the finest level: the horizontal axis follows the curve
    arrow_height = -depth - 0.75
    ax.annotate(
        "",
        xy=(0.98, arrow_height),
        xytext=(0.02, arrow_height),
        xycoords=ax.get_yaxis_transform(),
        arrowprops=dict(arrowstyle="-|>", color="black"),
    )
    ax.text(
        0.5,
        arrow_height - 0.15,
        "SFC ordering",
        transform=ax.get_yaxis_transform(),
        ha="center",
        va="top",
        fontsize=10,
    )
    ax.set_title(
        "spacetree: colour = tree of the cell, children along the Peano curve"
        + ('; "..." = subtree of the same tree, not drawn' if compact else ""),
        fontsize=10,
    )
    ax.axis("off")
