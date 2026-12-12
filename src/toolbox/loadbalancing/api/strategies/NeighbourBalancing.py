# This file is part of the Peano project. For conditions of distribution and
# use, please see the copyright notice at www.peano-framework.org
"""!

Post-smoothing of a decomposition along the space-filling curve

All offline decompositions cut the (unrolled) space-filling curve into one chunk per tree.
The routines here move the cuts between neighbouring chunks after the fact. They neither
know the decomposition which has set the cuts nor the mesh, i.e. they work for all of
them. LeavesAlongSFC.distribute_leaves_along_sfc() calls them. See the ADR
toolbox/loadbalancing/adrs/0006.

In the first two passes, cuts which the caller fixes, such as cuts on a resolution
transition, never move. The third pass has no fixed cuts.

There are three passes. balance_neighbouring_chunks() balances the sizes.
align_with_coarse_cells() follows with the multiscale tree topology only: It moves cuts
to the edges of coarse cells without making the largest or smallest chunk worse.
balance_extreme_chunks_with_relatives() is an optional last step of the multiscale tree
topology: It only serves the largest and smallest chunks.

"""

import bisect


def _chunk_sizes(cuts, cells_of_last_chunk_elsewhere):
    """!
    Sizes of the chunks

    @param cuts: [int]
      Start of the first chunk, the cuts, and the end of the last chunk.

    @param cells_of_last_chunk_elsewhere: int
      Cells of the last chunk which are not part of the curve.
    """
    sizes = [right - left for left, right in zip(cuts[:-1], cuts[1:])]
    sizes[-1] += cells_of_last_chunk_elsewhere
    return sizes


def _shift_chain(cuts, donor, receiver, amount, boundaries, barriers):
    """!
    Move all cuts between donor and receiver by about amount cells towards the donor

    Each cut goes to the boundary which is closest to this target, but at least to the
    next boundary on the donor side.

    ## Arguments:

    @param cuts: [int]
      Start of the first chunk, the cuts, and the end of the last chunk.

    @param donor: int
      Number of the chunk which shrinks.

    @param receiver: int
      Number of the chunk which grows.

    @param amount: int
      Number of cells by which each cut shall move.

    @param boundaries: [int]
      Sorted positions to which a cut may move.

    @param barriers: set
      Positions which no cut jumps over.

    ## Returns:

    The new cuts, or None if one of the cuts cannot move.
    """
    result = list(cuts)
    for i in range(min(donor, receiver) + 1, max(donor, receiver) + 1):
        old = cuts[i]
        if donor < receiver:
            target = old - amount
            last = bisect.bisect_left(boundaries, old) - 1
            first = 0
        else:
            target = old + amount
            first = bisect.bisect_right(boundaries, old)
            last = len(boundaries) - 1
        if old in barriers or first > last:
            return None
        above = min(max(bisect.bisect_left(boundaries, target), first), last)
        below = max(above - 1, first)
        new = min(
            (boundaries[below], boundaries[above]),
            key=lambda position: abs(position - target),
        )
        # A cut may end up on a barrier but it must not jump over one
        if any(min(old, new) < barrier < max(old, new) for barrier in barriers):
            return None
        result[i] = new
    return result


def _is_improvement(old_sizes, new_sizes):
    """!
    The sizes, sorted from the largest to the smallest one, become lexicographically
    smaller, the smallest size does not shrink, and no tree becomes empty

    @param old_sizes: [int]
      Sizes before the move.

    @param new_sizes: [int]
      Sizes after the move.
    """
    return (
        min(new_sizes) >= min(old_sizes)
        and new_sizes.count(0) <= old_sizes.count(0)
        and sorted(new_sizes, reverse=True) < sorted(old_sizes, reverse=True)
    )


def _find_move(
    cuts,
    sizes,
    boundaries,
    barriers,
    cells_of_last_chunk_elsewhere,
    pair_is_eligible=lambda donor, receiver: True,
    accept=lambda ends: True,
):
    """!
    First accepted move, trying the pairs with the largest difference first

    @param cuts: [int]
      Start of the first chunk, the cuts, and the end of the last chunk.

    @param sizes: [int]
      Chunk sizes which belong to the cuts.

    @param boundaries: [int]
      Sorted positions to which a cut may move.

    @param barriers: set
      Positions which no cut jumps over.

    @param cells_of_last_chunk_elsewhere: int
      Cells of the last chunk which are not part of the curve.

    @param pair_is_eligible: callable
      Whether cells may move from the donor to the receiver.

    @param accept: callable
      Final veto on the new ends of a move which improves the sizes.

    ## Returns:

    (donor, receiver, new cuts) or None.
    """
    chunks = range(len(sizes))
    pairs = sorted(
        (
            (donor, receiver)
            for donor in chunks
            for receiver in chunks
            if sizes[donor] > sizes[receiver] and pair_is_eligible(donor, receiver)
        ),
        key=lambda pair: (
            sizes[pair[1]] - sizes[pair[0]],
            abs(pair[0] - pair[1]),
            pair,
        ),
    )
    for donor, receiver in pairs:
        # Start with half of the difference
        amount = max((sizes[donor] - sizes[receiver]) // 2, 1)
        while amount > 0:
            new_cuts = _shift_chain(cuts, donor, receiver, amount, boundaries, barriers)
            if (
                new_cuts is not None
                and _is_improvement(
                    sizes, _chunk_sizes(new_cuts, cells_of_last_chunk_elsewhere)
                )
                and accept(new_cuts[1:-1])
            ):
                return donor, receiver, new_cuts
            amount //= 2
    return None


def _balance_chain(
    cuts,
    first: int,
    last: int,
    boundaries,
    barriers,
    cells_of_last_chunk_elsewhere: int,
    history: list | None,
) -> bool:
    """!
    Move cells between the chunks first to last-1 until no move helps anymore

    The cuts first and last delimit the chain and do not move.

    ## Arguments:

    @param cuts: [int]
      Start of the first chunk, the cuts, and the end of the last chunk. We update the
      cuts of the chain.

    @param first: int
      Number of the first chunk of the chain.

    @param last: int
      Number of the chunk behind the chain.

    @param boundaries: [int]
      Sorted positions to which a cut may move.

    @param barriers: set
      Positions which no cut jumps over.

    @param cells_of_last_chunk_elsewhere: int
      Cells of the last chunk of the curve which are not part of the curve.

    @param history: list or None
      See balance_neighbouring_chunks().

    ## Returns:

    Whether a cut has moved.
    """
    chain = cuts[first : last + 1]
    within = boundaries[
        bisect.bisect_left(boundaries, chain[0]) : bisect.bisect_right(
            boundaries, chain[-1]
        )
    ]
    elsewhere = cells_of_last_chunk_elsewhere if last == len(cuts) - 1 else 0
    changed = False
    for _ in range(len(within) * (len(chain) - 1)):
        sizes = _chunk_sizes(chain, elsewhere)
        move = _find_move(chain, sizes, within, barriers, elsewhere)
        if move is None:
            break
        donor, receiver, chain = move
        cuts[first : last + 1] = chain
        changed = True
        if history is not None:
            history.append((first + donor, first + receiver, cuts[1:-1]))
    return changed


def balance_neighbouring_chunks(
    ends,
    boundaries,
    number_of_cells: int,
    barriers=(),
    cells_of_last_chunk_elsewhere: int = 0,
    history: list | None = None,
):
    """!

    Move cells between the chunks of a space-filling curve until no move helps anymore

    ## Chains

    A cut which sits on a barrier never moves. These cuts split the sequence of chunks into
    chains, and cells only move within a chain. We balance the chains which host a largest or
    a smallest chunk. This can turn another chunk into the largest or smallest one, so we
    repeat until no cut moves anymore. The other chains stay as they are. Without a cut on a
    barrier, all chunks form one chain.

    ## What a move does

    A move picks a donor and a receiver chunk and shifts all cuts between them towards
    the donor by about the same number of cells, each to a boundary between two cells. The donor
    shrinks, the receiver grows, and the chunks in between pass cells through, i.e. keep
    (about) their size. Neighbouring chunks are the shortest case.

    @image html offline-lb-neighbour-balancing-move.png

    ## When a move is accepted

    The chunk sizes, sorted from the largest to the smallest one, have to become
    lexicographically smaller. The smallest chunk must not shrink. With several chunks of
    maximum size, a move hence counts if it reduces one of them, and the maximum itself
    drops once the last of them has been reduced.

    @image html offline-lb-neighbour-balancing-history.png

    The effect on the multiscale quantised decomposition for the single black hole with one level of
    adaptive refinement and eight trees (no decomposition asks for this pass on its own,
    see the ADR toolbox/loadbalancing/adrs/0006):

    @image html offline-lb-neighbour-balancing-effect.png

    ## Termination

    Each accepted move makes the sorted sequence of chunk sizes strictly smaller. There
    are only finitely many ways to place the cuts. So no placement is visited twice, and
    the loop terminates. On top of this argument, the number of moves per chain and round is
    bounded by the number of boundaries times the number of chunks.

    ## Arguments:

    @param ends: [int]
      End of each chunk but the last one, as positions along the curve. The first chunk
      starts at position 0, the last one ends at number_of_cells.

    @param boundaries: [int]
      Sorted positions to which a cut may move, i.e. the boundaries between the cells.
      The initial cuts do not have to be among them.

    @param number_of_cells: int
      Number of cells along the curve.

    @param barriers: [int]
      Positions which no cut jumps over. A cut sitting on a barrier does not move.

    @param cells_of_last_chunk_elsewhere: int
      Cells of the last chunk which are not part of the curve, such as the cells along
      periodic boundaries.

    @param history: list or None
      If not None, we append one tuple (donor, receiver, ends) per accepted move.

    ## Returns:

    The new ends.

    """
    cuts = [0] + list(ends) + [number_of_cells]
    barriers = set(barriers)
    fixed = [i for i in range(1, len(cuts) - 1) if cuts[i] in barriers]
    separators = [0] + fixed + [len(cuts) - 1]
    changed = True
    while changed:
        changed = False
        sizes = _chunk_sizes(cuts, cells_of_last_chunk_elsewhere)
        extremes = (min(sizes), max(sizes))
        for first, last in zip(separators[:-1], separators[1:]):
            if any(size in extremes for size in sizes[first:last]):
                changed |= _balance_chain(
                    cuts,
                    first,
                    last,
                    boundaries,
                    barriers,
                    cells_of_last_chunk_elsewhere,
                    history,
                )
    return cuts[1:-1]


def balance_extreme_chunks_with_relatives(
    ends,
    boundaries,
    number_of_cells: int,
    parent,
    accept,
    cells_of_last_chunk_elsewhere: int = 0,
):
    """!

    Let the largest and smallest chunks exchange cells with their relatives

    Unlike balance_neighbouring_chunks(), a move has to start at a chunk of maximum size
    or end at a chunk of minimum size, and donor and receiver have to be relatives in the
    tree topology, i.e. siblings or parent and child. They do not have to be neighbours
    along the curve: The chunks in between then pass cells through (see _shift_chain()).
    Maximum and minimum refer to all chunks, i.e. if an extreme chunk has no relative
    which can help, the routine leaves it as it is.

    There are no fixed cuts: Cuts which earlier passes must not move, such as cuts on the
    edge of a coarse cell or on a resolution transition, move here, too. accept() is
    the only constraint apart from the sizes.

    A move is accepted under the conditions of balance_neighbouring_chunks() if accept()
    agrees, too. Each accepted move makes the sorted sequence of sizes strictly smaller,
    so the routine terminates.

    ## Arguments:

    @param ends: [int]
      End of each chunk but the last one, as positions along the curve.

    @param boundaries: [int]
      Sorted positions to which a cut may move.

    @param number_of_cells: int
      Number of cells along the curve.

    @param parent: [int or None]
      Per chunk, the number of the chunk of its parent. None for the root and for chunks
      without a parent.

    @param accept: callable
      Takes the new ends and returns whether they are admissible.

    @param cells_of_last_chunk_elsewhere: int
      Cells of the last chunk which are not part of the curve.

    ## Returns:

    The new ends.

    """
    cuts = [0] + list(ends) + [number_of_cells]
    while True:
        sizes = _chunk_sizes(cuts, cells_of_last_chunk_elsewhere)
        largest, smallest = max(sizes), min(sizes)

        def pair_is_eligible(donor, receiver):
            related = (
                parent[donor] == receiver
                or parent[receiver] == donor
                or (parent[donor] is not None and parent[donor] == parent[receiver])
            )
            return related and (sizes[donor] == largest or sizes[receiver] == smallest)

        move = _find_move(
            cuts,
            sizes,
            boundaries,
            set(),
            cells_of_last_chunk_elsewhere,
            pair_is_eligible,
            accept,
        )
        if move is None:
            return cuts[1:-1]
        cuts = move[2]


def _cell_of(cell, level: int):
    """!
    Cell of the given level which holds a cell, or None if the cell is not finer than it

    @param cell: (int, tuple)
      Level and index of the cell.

    @param level: int
      Level of the ancestor.
    """
    cell_level, index = cell
    if cell_level <= level:
        return None
    return tuple(i // 3 ** (cell_level - level) for i in index)


def align_with_coarse_cells(
    ends,
    cells,
    cells_of_last_chunk_elsewhere: int = 0,
    fixed_ends=(),
):
    """!

    Move cuts to the edges of coarse cells without harming the balance

    A cut within a coarse cell means that two trees hold leaves of this cell. No tree then
    owns it, i.e. it stays on tree 0. If one of the two trees has only a few leaves in the
    cell, we can often hand them to the other one. The size balancing never does this, as
    it does not make the sizes of the two trees more equal.

    The routine runs from the coarsest to the finest level. A cut within a cell of this
    level moves to the closer edge of the cell for which no chunk becomes bigger than the
    biggest one or smaller than the smallest one of the input, and no tree becomes empty.
    We repeat this on one level until no cut moves anymore, as one move can enable another
    one. A cut which has been moved to an edge of a coarse cell is also on the edge of
    all finer cells, i.e. it does not move again, so the loop terminates.

    ## Arguments:

    @param ends: [int]
      End of each chunk but the last one, as positions along the curve.

    @param cells: [(int, tuple)]
      Per leaf along the curve, level and index of the cell between which the
      decomposition cuts, i.e. the atom or the leaf itself. All leaves of a coarse cell
      are consecutive.

    @param cells_of_last_chunk_elsewhere: int
      Cells of the last chunk which are not part of the curve.

    @param fixed_ends: [int]
      Ends which must not move.

    ## Returns:

    The new ends.

    """
    number_of_cells = len(cells)
    if not ends or not cells:
        return list(ends)

    def sizes(cuts):
        return _chunk_sizes(
            [0] + cuts + [number_of_cells], cells_of_last_chunk_elsewhere
        )

    ends = list(ends)
    initial = sizes(ends)

    def admissible(new_ends):
        new = sizes(new_ends)
        return (
            new_ends == sorted(new_ends)
            and min(new) >= min(initial)
            and max(new) <= max(initial)
            and new.count(0) <= initial.count(0)
        )

    for level in range(max(cell_level for cell_level, _ in cells)):
        keys = [_cell_of(cell, level) for cell in cells]
        edges = (
            [0]
            + [i for i in range(1, number_of_cells) if keys[i] != keys[i - 1]]
            + [number_of_cells]
        )
        moved = True
        while moved:
            moved = False
            for i, cut in enumerate(ends):
                above = bisect.bisect_left(edges, cut)
                if cut in fixed_ends or edges[above] == cut or keys[cut] is None:
                    continue
                for target in sorted(
                    (edges[above - 1], edges[above]), key=lambda edge: abs(edge - cut)
                ):
                    new_ends = ends[:i] + [target] + ends[i + 1 :]
                    if admissible(new_ends):
                        ends = new_ends
                        moved = True
                        break
    return ends
