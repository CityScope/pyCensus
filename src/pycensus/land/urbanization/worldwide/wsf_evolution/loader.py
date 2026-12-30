"""Windows of the 2x2 degree tiles that cover an area."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, List, Optional, Sequence, Union

from pygeofeatures.clients.raster import area_key, bounds_of, clip, exists

from pycensus.cache import get_cache_dir

URL = "https://download.geoservice.dlr.de/WSF_EVO/files/WSFevolution_v1_{lon}_{lat}/WSFevolution_v1_{lon}_{lat}.tif"
YEARS = (1985, 2015)
#: not settlement by 2015, or no data
NODATA = 0


def _tiles(box: Sequence[float]) -> List[str]:
    """Addresses of the tiles of a box, named by their south-west corner."""
    lons, lats = (range(2 * math.floor(a / 2), 2 * math.floor(b / 2) + 2, 2) for a, b in ((box[0], box[2]), (box[1], box[3])))
    return [URL.format(lon=lon, lat=lat) for lon in lons for lat in lats]


def download(aoi: Any, cache_dir: Optional[Union[str, Path]] = None, refresh: bool = False) -> Path:
    """Year of first settlement of the area.

    Args:
        aoi: Area of interest; the pixels that touch its box are kept.
        cache_dir: Cache folder; ``None`` = the cache of pycensus.
        refresh: Read again even when cached.

    Returns:
        GeoTIFF in EPSG:4326 with a year from 1985 to 2015, 0 for none.

    Raises:
        ValueError: No tile is published for the area.
    """
    box = bounds_of(aoi)
    out = Path(cache_dir or get_cache_dir(create=False)) / "urbanization" / "wsf_evolution" / f"wsf_evolution_{area_key(box)}.tif"
    if out.exists() and not refresh:
        return out
    return clip([url for url in _tiles(box) if exists(url)], box, out, NODATA)
