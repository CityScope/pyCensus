"""Number of floors of a building from its height: the one rule of the package (cadaster and Global Building Atlas).

    floors_from_height(h)      # max(round(h / 3), 1): a building has at least one floor
    built_floor_area(footprint, floors=None, height=None)   # footprint x floors, the floors from the height when not given

Built floor area (footprint x floors) is the weight with which counts are moved to buildings and H3 cells (docs/COLUMN_NAMES.md, section 7).
"""
from __future__ import annotations

import numpy as np

FLOOR_HEIGHT_M = 3.0   # metres per floor


def floors_from_height(height) -> np.ndarray:
    """``max(round(height / 3), 1)`` floors for each height in metres (NaN stays NaN).

    Args:
        height: Height(s) in metres.
    """
    h = np.asarray(height, dtype=float)
    return np.where(np.isnan(h), np.nan, np.maximum(np.round(h / FLOOR_HEIGHT_M), 1.0))


def built_floor_area(footprint, floors=None, height=None) -> np.ndarray:
    """Built floor area in m2: the footprint times the number of floors (given, else from the height by ``floors_from_height``); NaN where neither is known.

    Args:
        footprint: Footprint area(s) in m2.
        floors: Number of floors, when the source gives it.
        height: Height in metres, used where ``floors`` is missing.
    """
    fp = np.asarray(footprint, dtype=float)
    fl = np.full(fp.shape, np.nan) if floors is None else np.asarray(floors, dtype=float).copy()
    if height is not None:
        fl = np.where(np.isnan(fl) | (fl <= 0), floors_from_height(height), fl)
    return fp * fl
