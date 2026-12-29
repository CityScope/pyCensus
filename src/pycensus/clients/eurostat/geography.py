"""LAU municipalities of Eurostat GISCO (NUTS regions: :mod:`pygeofeatures.clients.gisco`).

One GeoPackage per vintage (64-78 MB) holds every country, kept in ``<data_dir>/raw/gisco_lau``. Output: EPSG:4326 with ``GEOID``, the GISCO id (``ES_28079``).
"""

from __future__ import annotations
from typing import List

from pathlib import Path
from typing import Iterable, Optional, Union

import geopandas as gpd

from pycensus.cache import get_data_dir

from pygeofeatures.clients.gisco import countries_filter
from pycensus.clients.eurostat import constants
from pygeofeatures.clients.resumable import download


def _raw(sub: str, data_dir: Optional[str]) -> Path:
    p = get_data_dir("eu", data_dir) / "raw" / sub
    p.mkdir(parents=True, exist_ok=True)
    return p


def lau_file(year: int, data_dir: Optional[str] = None) -> Path:
    """Path of the cached GISCO LAU GeoPackage of ``year`` (downloaded on first use).

    Args:
        year: LAU vintage.
        data_dir: Folder of the raw downloads; ``None`` = the pycensus cache.

    Returns:
        The GeoPackage path.

    Raises:
        ValueError: For a year not wired.
    """
    if year not in constants.LAU_YEARS:
        raise ValueError(f"LAU year {year} not wired; use one of {constants.LAU_YEARS}")
    return download(constants.LAU_GPKG_URL.format(year=year), _raw("gisco_lau", data_dir))


def lau(countries: Optional[Union[str, Iterable[str]]] = None, year: int = 2023, data_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """LAU municipalities with their GISCO attributes.

    Args:
        countries: Eurostat or ISO2 country code(s); ``None`` for all.
        year: LAU vintage.
        data_dir: Root of the raw cache.

    Returns:
        GeoDataFrame with ``GEOID`` (GISCO id, e.g. ``ES_28079``), ``country``, ``lau_id``, ``name``, the vintage's
        ``POP_<year>`` / ``POP_DENS_<year>`` / ``AREA_KM2`` columns and ``geometry`` (EPSG:4326).
    """
    g = gpd.read_file(lau_file(year, data_dir), where=countries_filter(countries))
    g = g.rename(columns={"GISCO_ID": "GEOID", "CNTR_CODE": "country", "LAU_ID": "lau_id", "LAU_NAME": "name"})
    if "lau_id" not in g:   # LAU 2024 has no LAU_ID column: the national code is GISCO_ID after "<CC>_"
        g["lau_id"] = g["GEOID"].str.split("_", n=1).str[1]
    return g.to_crs(4326).reset_index(drop=True)


__all__ = ["lau_file", "lau"]
