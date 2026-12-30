"""GADM 4.1 administrative areas of any country (``https://gadm.org``; free for non-commercial use)."""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Optional

import geopandas as gpd
from pygeofeatures.clients.resumable import download
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from pycensus.cache import default_cache_dir

URL = "https://geodata.ucdavis.edu/gadm/gadm4.1/json/"


def norm(s: object) -> str:
    """Name without accents, case and punctuation."""
    return re.sub(r"[^a-z0-9]", "", str(s).lower().replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u").replace("ñ", "n").replace("ü", "u"))


def load(code: str, cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """Areas of one level, downloaded once.

    Args:
        code: Country and level, e.g. ``ESP_4``.
        cache_dir: Cache folder (files in ``<cache_dir>/gadm``); None = the pycensus cache.

    Returns:
        The areas in EPSG:4326.
    """
    folder = Path(cache_dir or default_cache_dir()) / "gadm"
    f = folder / f"gadm41_{code}.json"
    if not f.is_file():
        z = download(URL + f"{f.name}.zip", folder)
        with zipfile.ZipFile(z) as archive:
            archive.extract(f.name, folder)
        z.unlink()
    return gpd.read_file(f).to_crs(4326)


def union(code: str, col: str, names: list[str], cache_dir: Optional[str] = None, **filters: str) -> BaseGeometry:
    """Union of named areas; names are compared without accents, case and punctuation.

    Args:
        code: Country and level, e.g. ``ESP_4``.
        col: Name column.
        names: Areas to select.
        cache_dir: Cache folder.
        **filters: Column = value filters.

    Returns:
        Geometry in WGS84.

    Raises:
        AssertionError: A name is not found.
    """
    g = load(code, cache_dir)
    for k, v in filters.items():
        g = g[g[k].map(norm) == norm(v)]
    want = {norm(n) for n in names}
    sel = g[g[col].map(norm).isin(want)]
    missing = want - set(sel[col].map(norm))
    assert not missing, f"{code}: not found {missing}"
    return unary_union(sel.geometry.values)
