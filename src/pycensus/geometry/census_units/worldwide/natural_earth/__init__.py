"""Natural Earth country outlines at 1:10 million (``https://www.naturalearthdata.com``; public domain)."""
from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Optional

import geopandas as gpd
from pygeofeatures.clients.resumable import download

from pycensus.cache import default_cache_dir

URL = "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_countries.zip"


def load_countries(cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """Countries and territories (``ADM0_A3`` code), downloaded once.

    Args:
        cache_dir: Cache folder (files in ``<cache_dir>/natural_earth``); None = the pycensus cache.

    Returns:
        The outlines.
    """
    folder = Path(cache_dir or default_cache_dir()) / "natural_earth"
    shp = folder / "ne_10m_admin_0_countries.shp"
    if not shp.is_file():
        z = download(URL, folder)
        with zipfile.ZipFile(z) as archive:
            archive.extractall(folder)
    return gpd.read_file(shp)
