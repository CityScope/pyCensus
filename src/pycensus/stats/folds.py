"""Spatial blocks for held-out fits on H3 cells."""
from __future__ import annotations

from typing import Optional, Sequence

import numpy as np

#: fewest blocks, and blocks wanted
MIN_GROUPS = 8
GOOD_GROUPS = 120


def h3_parents(cells: np.ndarray, res: int) -> np.ndarray:
    """Parents of H3 cells given as uint64.

    Args:
        cells: Cell ids.
        res: Parent resolution.

    Returns:
        Parent ids.
    """
    mask = np.uint64((1 << ((15 - res) * 3)) - 1)
    return (cells & ~np.uint64(0xF << 52)) | np.uint64(res << 52) | mask


def spatial_groups(h3_cells: Sequence[str], min_groups: int = MIN_GROUPS, max_share: float = 0.3,
                   valid: Optional[np.ndarray] = None, good_groups: int = GOOD_GROUPS) -> Optional[np.ndarray]:
    """Block of each cell: its parent at the coarsest resolution (4 up) with enough blocks.

    Args:
        h3_cells: Hex ids.
        min_groups: Fewest blocks.
        max_share: Largest share of cells in a block.
        valid: Cells used; the others get ``""``.
        good_groups: Blocks wanted.

    Returns:
        Block labels, or None when no resolution gives ``min_groups``.
    """
    ids = np.array([int(str(c), 16) for c in h3_cells], np.uint64)
    use = np.ones(len(ids), bool) if valid is None else np.asarray(valid, bool)
    if not use.any():
        return None
    base = int((int(ids[use][0]) >> 52) & 15)
    best = None
    for res in range(min(4, base), base):
        parents = np.full(len(ids), "", object)
        parents[use] = [format(int(p), "x") for p in h3_parents(ids[use], res)]
        _, counts = np.unique(parents[use].astype(str), return_counts=True)
        if len(counts) < min_groups:
            continue
        best = parents
        if len(counts) >= good_groups and counts.max() / counts.sum() <= max_share:
            break
    return best
