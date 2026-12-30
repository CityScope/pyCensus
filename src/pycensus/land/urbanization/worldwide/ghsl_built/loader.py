"""Tiles of GHS-BUILT-S and their clip."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, List, Optional, Sequence, Tuple, Union

from pygeofeatures.clients.raster import area_key, bounds_of, clip, zipped_tile

from pycensus.cache import get_cache_dir

_JRC = "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_BUILT_S_GLOBE_R2023A"
EPOCHS = tuple(range(1975, 2031, 5))
# Tile grid (west and north edge of tile R1_C1, tile size). The box is widened by the margin before the tiles
# are chosen, so that a small shift of the published edges does not lose a tile; extra tiles add no pixels.
_GRID = (-18_041_000.0, 9_000_000.0, 1_000_000.0, 25_000.0)


def _tiles(box: Sequence[float]) -> List[Tuple[int, int]]:
    """``(row, column)`` of the tiles that may cover a box."""
    from pyproj import Transformer

    west, north, size, margin = _GRID
    w, s, e, n = Transformer.from_crs("EPSG:4326", "ESRI:54009", always_xy=True).transform_bounds(*box, densify_pts=41)
    rows = range(math.floor((north - n - margin) / size) + 1, math.floor((north - s + margin) / size) + 2)
    cols = range(math.floor((w - margin - west) / size) + 1, math.floor((e + margin - west) / size) + 2)
    return [(r, c) for r in rows for c in cols if r >= 1 and c >= 1]


def download(aoi: Any, cache_dir: Optional[Union[str, Path]] = None, epoch: int = 2020, refresh: bool = False) -> Path:
    """Built surface of the area, in m2 per 100 m cell.

    Args:
        aoi: Area of interest; the pixels that touch its box are kept.
        cache_dir: Cache folder; ``None`` = the cache of pycensus.
        epoch: One of :data:`EPOCHS` (2025 and 2030 are projections).
        refresh: Clip again even when cached.

    Returns:
        GeoTIFF in the grid of the product, with the nodata value of the published tiles.

    Raises:
        ValueError: Unknown epoch, or no tile is published for the area.
    """
    if epoch not in EPOCHS:
        raise ValueError(f"epoch must be one of {EPOCHS}, got {epoch}")
    box = bounds_of(aoi)
    root = Path(cache_dir or get_cache_dir(create=False)) / "urbanization" / "ghsl_built"
    out = root / f"ghsl_built_surface_{epoch}_{area_key(box)}.tif"
    if out.exists() and not refresh:
        return out
    stem = f"GHS_BUILT_S_E{epoch}_GLOBE_R2023A_54009_100"
    tiles = []
    for row, col in _tiles(box):
        name = f"{stem}_V1_0_R{row}_C{col}"
        if (tile := zipped_tile(f"{_JRC}/{stem}/V1-0/tiles/{name}.zip", f"{name}.tif", root / "tiles")) is not None:
            tiles.append(tile)
    return clip(tiles, box, out)
