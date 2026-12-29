"""Boundary fetching shared by every Chile census source.

Technical aspects:
    Boundaries (and, in the same response, real Census 2017 attribute
    columns) come from the verified ArcGIS FeatureServer described in
    :mod:`pycensus.chile.api`'s module docstring. Real boundaries are
    implemented for all four of that service's layers: ``region``,
    ``provincia``, ``comuna``, ``distrito`` -- every one of them was
    fetched live, inspected, and cross-checked (see api.py docstring for
    the real population totals confirmed).

    ``nation`` and ``block`` are not implemented: no single verified
    national-outline feature/endpoint was found on this service (each
    query is scoped to one level's polygons, not a national union), and
    Chile's DPA service has no unit finer than distrito censal (no manzana
    /block layer). Requesting either raises ``NotImplementedError`` here.

    Manzana (block) sources from two publishers of INE Census 2017 microdata
    were checked and rejected: comuna totals summed from them miss by up to
    14 % in Gran Concepcion (more in rural comunas), and the OCUC layer also
    repeats ``MANZENT_I``. Do not wire one in without checking totals again.

Source:
    https://services.arcgis.com/r7t1P5pnkoOLRdhr/arcgis/rest/services/
    Divisi%C3%B3n_Pol%C3%ADtico_Administrativa_y_Censal/FeatureServer
"""

from __future__ import annotations

from typing import List, Optional

import geopandas as gpd
import pandas as pd
from shapely.geometry import shape

from pycensus.levels import resolve as _resolve_level
from pycensus.clients.ine_chile import api, constants, utils

# Levels with a real, verified boundary source wired up (see module docstring).
IMPLEMENTED_LEVELS = ("region", "provincia", "comuna", "distrito")


def regions_in_aoi(aoi: gpd.GeoDataFrame) -> List[str]:
    """Return the canonical 2-digit region codes that plausibly intersect ``aoi``.

    Note:
        No cheap national region-index endpoint was found to test against
        precisely (only the per-level ArcGIS queries in
        :mod:`pycensus.chile.api`), so -- same pattern as
        ``mexico.geography.states_in_aoi`` -- this does a bounding-box test
        against :data:`pycensus.chile.constants.REGION_BBOX`, padded by
        :data:`pycensus.chile.constants.REGION_BBOX_PADDING_DEG` to stay
        safely over-inclusive.

    Args:
        aoi: Area of interest (GeoDataFrame).

    Returns:
        Region codes.
    """
    aoi_union = aoi.to_crs(4326).union_all()
    minx, miny, maxx, maxy = aoi_union.bounds
    pad = constants.REGION_BBOX_PADDING_DEG

    matches = []
    for code, (bx0, by0, bx1, by1) in constants.REGION_BBOX.items():
        if minx <= bx1 + pad and maxx >= bx0 - pad and miny <= by1 + pad and maxy >= by0 - pad:
            matches.append(code)
    return matches


def load_boundaries(
    level: str,
    region: Optional[str] = None,
    year: int = 2017,
    data_dir: Optional[str] = None,
) -> gpd.GeoDataFrame:
    """Fetch real DPA boundaries for one Chile geography level, scoped to one region.

    Args:
        level: Standard geometry level name, resolved through :func:`pycensus.levels.resolve`.
            ``"region"``, ``"provincia"``, ``"comuna"``, ``"distrito"`` are
            implemented (see :data:`IMPLEMENTED_LEVELS`).
        region: Region name or code. Required -- the ArcGIS service is
            queried per-region to keep each request small (see
            :mod:`pycensus.chile.api` module docstring).
        year: Vintage year. Only 2017 (the Census 2017 DPA vintage this
            service publishes) is wired up; other values are accepted but
            ignored.
        data_dir: Base directory for the raw GeoJSON cache. Defaults to
            :data:`pycensus.chile.constants.DEFAULT_DATA_DIR`.

    Returns:
        GeoDataFrame with a ``GEOID`` column and geometry, reprojected to
        EPSG:4326.

    Raises:
        ValueError: If ``region`` is not given, or ``level`` resolves to a
            level with no implemented boundary source.
    """
    level = _resolve_level(level, "chile")

    if level not in IMPLEMENTED_LEVELS:
        raise NotImplementedError(
            f"Chile boundaries for level '{level}' are not implemented yet -- only "
            f"{IMPLEMENTED_LEVELS} are wired to the verified INE/Esri Chile DPA service. "
            f"See pycensus.chile.geography module docstring for why 'nation'/'block' "
            f"are excluded."
        )

    if not region:
        raise ValueError("'region' is required: the DPA service is queried per region")

    raw = api.fetch_features(level, region, data_dir)
    code_field = api.CODE_FIELDS[level]

    geoids = []
    geoms = []
    for feature in raw["features"]:
        props = feature["properties"]
        geoids.append(api.build_geoid(level, props[code_field]))
        geoms.append(shape(feature["geometry"]))

    gdf = gpd.GeoDataFrame({"GEOID": geoids}, geometry=geoms, crs=4326)
    return gdf


def load_boundaries_multi(
    level: str,
    regions: Optional[List[str]] = None,
    year: int = 2017,
    aoi: Optional[gpd.GeoDataFrame] = None,
    data_dir: Optional[str] = None,
) -> gpd.GeoDataFrame:
    """Fetch and concatenate boundaries across one or more regions, optionally clipped to an AOI.

    Args:
        level: Standard geometry level name.
        regions: Region name(s)/code(s). If ``None``, uses every region (16
            downloads).
        year: Vintage year (see :func:`load_boundaries`).
        aoi: If given, the result is filtered to geometries intersecting it.
        data_dir: Base directory for the raw GeoJSON cache.

    Returns:
        GeoDataFrame with a ``GEOID`` column, geometry, in EPSG:4326.
    """
    if regions is None:
        regions = list(constants.REGION_NAMES.keys())
    elif isinstance(regions, str):
        regions = [regions]

    region_codes = [utils.region_code(r) for r in regions]
    parts = [load_boundaries(level, rc, year, data_dir) for rc in region_codes]

    result = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), geometry="geometry", crs=4326)

    if aoi is not None:
        result = result[result.intersects(aoi.to_crs(4326).union_all())].reset_index(drop=True)

    return result


__all__ = [
    "IMPLEMENTED_LEVELS",
    "regions_in_aoi",
    "load_boundaries",
    "load_boundaries_multi",
]
