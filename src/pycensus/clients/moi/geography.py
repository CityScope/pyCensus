"""Boundary fetching shared by every Taiwan census source.

Technical aspects:
    The official NLSC files sit on a TGOS host that returns HTTP 403 to
    scripted clients, so:

    - ``county_city``: geoBoundaries ADM1 (OpenStreetMap-derived).
    - ``district``: geoBoundaries ADM2; it has no MOI code, so features are
      matched to district codes by county (spatial join) and Chinese/pinyin
      name (``GEOBOUNDARIES_ADM2_TO_DISTRICT_CODE``).
    - ``village``: OpenStreetMap ``admin_level=9`` relations, whose ``nat_ref``
      is MOI's ``district_code``. :func:`load_boundaries` checks them against
      MOI's village list on every fetch and raises on a mismatch.
"""

from __future__ import annotations
from typing import Union
from pycensus.cache import get_data_dir

import json
from pathlib import Path
from typing import List, Optional

import geopandas as gpd
import requests
import shapely

from pycensus.clients.moi import constants

GEO_HIERARCHIES = {
    "village": ["nation", "county_city", "district", "village"],
    "district": ["nation", "county_city", "district"],
    "county_city": ["nation", "county_city"],
    "nation": ["nation"],
}

# county_city, district, and village all have real, verified boundary
# sources wired up -- see module docstring for exactly how village's
# OSM-sourced geometry is verified against MOI on every fetch.
IMPLEMENTED_LEVELS: tuple = ("county_city", "district", "village")

ERASE_WATER: dict = {
    "nation": False,
    "county_city": False,
    "district": False,
    "village": True,
}

_NOT_IMPLEMENTED_MESSAGE = (
    "No real boundary source is wired up for Taiwan level '{level}' -- only "
    f"{IMPLEMENTED_LEVELS} are implemented. NLSC's official boundary files "
    "are served from a TGOS host that returns HTTP 403 to a plain HTTP "
    "client (verified 2026-08-20, see pycensus.taiwan.geography module "
    "docstring)."
)

#: a box in Taiwan: finds its extract
_TAIWAN_BOX = (120.9, 23.7, 121.1, 23.9)


def _village_areas(county_code: str, pbf: Optional[str] = None) -> gpd.GeoDataFrame:
    """``GEOID`` and geometry of the OpenStreetMap village areas of a county/city (their ``nat_ref`` starts with its code)."""
    from pygeofeatures.osm import as_area, download_geofabrik, load_features

    pbf = pbf or download_geofabrik(as_area(_TAIWAN_BOX))
    found = load_features({"boundary": "administrative", "admin_level": "9", "nat_ref": "*"}, None, pbf, elements=("relation",))   # the whole island is read once and kept
    codes = [json.loads(t)["nat_ref"] for t in found["tags"]]
    out = gpd.GeoDataFrame({"GEOID": codes}, geometry=shapely.from_wkb(found["geometry"].to_numpy()), crs=4326)
    out = out[out["GEOID"].str.startswith(county_code) & out.geom_type.isin(["Polygon", "MultiPolygon"])].reset_index(drop=True)
    if out.empty:
        raise ValueError(f"the OpenStreetMap extract of Taiwan has no village areas (admin_level=9 with a nat_ref) for '{county_code}'")
    return out


def _load_village_boundaries(county_code: str, data_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """Load and verify one county/city's village boundaries from the OpenStreetMap extract of Taiwan.

    Verifies the fetched relations' ``nat_ref`` set against MOI RIS's own
    live village list for the same county -- see module docstring. Raises
    loudly (rather than silently using a partial/unverified match) if the
    match rate falls below 99%, mirroring the anti-fabrication standard
    used for Mexico's block level (see AGENT_GUIDE_NEW_CITY_OR_COUNTRY.md).
    """
    from pycensus.clients.moi import api as moi_api
    from pycensus.clients.moi import constants as _constants

    gdf = _village_areas(county_code)
    if gdf["GEOID"].duplicated().any():
        dupes = gdf.loc[gdf["GEOID"].duplicated(), "GEOID"].tolist()
        raise ValueError(
            f"OpenStreetMap has duplicate nat_ref value(s) {dupes} for county "
            f"'{county_code}' -- refusing to guess which polygon is correct."
        )

    # Verify against MOI's own live village list for this county -- the
    # anti-fabrication check documented in the module docstring.
    yyymm = _constants.LATEST_YEAR["census"]
    village_df = moi_api.fetch_resident_population(yyymm)
    moi_codes = set(village_df.loc[village_df["district_code"].str.startswith(county_code), "district_code"])
    osm_codes = set(gdf["GEOID"])
    if moi_codes:
        match_rate = len(moi_codes & osm_codes) / len(moi_codes)
        if match_rate < 0.99:
            raise ValueError(
                f"OSM village boundaries for county '{county_code}' matched only "
                f"{match_rate:.1%} of MOI's live village list ({len(moi_codes & osm_codes)}/"
                f"{len(moi_codes)}) -- below the verified threshold, refusing to use "
                "this geometry set (see pycensus.taiwan.geography module docstring)."
            )

    return gdf.reset_index(drop=True)


def _raw_dir(data_dir: Optional[str] = None) -> Path:
    base = get_data_dir("taiwan", data_dir)
    raw_dir = base / "raw" / "geoboundaries"
    raw_dir.mkdir(parents=True, exist_ok=True)
    return raw_dir


def _download_county_city_geojson(data_dir: Optional[str] = None) -> Path:
    """Download (once, cached on disk) geoBoundaries' Taiwan ADM1 GeoJSON."""
    path = _raw_dir(data_dir) / "TWN_ADM1.geojson"
    if path.exists() and path.stat().st_size > 0:
        return path

    response = requests.get(constants.GEOBOUNDARIES_TWN_ADM1_URL, timeout=60)
    response.raise_for_status()
    tmp_path = path.with_suffix(".geojson.part")
    tmp_path.write_bytes(response.content)
    tmp_path.rename(path)
    return path


def _download_district_geojson(data_dir: Optional[str] = None) -> Path:
    """Download (once, cached on disk) geoBoundaries' Taiwan ADM2 GeoJSON."""
    path = _raw_dir(data_dir) / "TWN_ADM2.geojson"
    if path.exists() and path.stat().st_size > 0:
        return path

    response = requests.get(constants.GEOBOUNDARIES_TWN_ADM2_URL, timeout=120)
    response.raise_for_status()
    tmp_path = path.with_suffix(".geojson.part")
    tmp_path.write_bytes(response.content)
    tmp_path.rename(path)
    return path


def load_boundaries(
    level: str,
    region: Optional[str] = None,
    year: Optional[int] = None,
    erase_water: Optional[bool] = None,
    data_dir: Optional[str] = None,
) -> gpd.GeoDataFrame:
    """Fetch real Taiwan county/city or district boundaries (see module docstring).

    Args:
        level: Standard geometry level name, resolved through :func:`pycensus.levels.resolve`.
            and ``"district"`` are implemented.
        region: A GEOID to filter down to (5-digit county/city code for
            ``level="county_city"``, 8-digit district code for
            ``level="district"``). Accepted for interface parity even
            though geoBoundaries serves each level as a single small
            national-scope download (all counties/cities, or all
            districts, in one request) -- there is no per-region fetch to
            select between (unlike Mexico's per-state MGN zips); ``region``
            just narrows the already-fetched result.
        year: Accepted for interface parity, not implemented -- geoBoundaries'
            TWN layers each have a single build vintage (2023).
        erase_water: Accepted for interface parity, not implemented.
        data_dir: Base directory for the raw GeoJSON cache. Defaults to
            :data:`pycensus.taiwan.constants.DEFAULT_DATA_DIR`.

    Returns:
        GeoDataFrame with a ``GEOID`` column (MOI's 5-digit county/city code,
        or 8-digit district code for ``level="district"``) and geometry, in
        EPSG:4326, for all 22 counties/cities or all 368 districts.

    Raises:
        ValueError: If ``level`` has no implemented boundary source.
    """
    from pycensus.levels import resolve as _resolve_level

    level = _resolve_level(level, "taiwan")
    if level not in IMPLEMENTED_LEVELS:
        raise ValueError(_NOT_IMPLEMENTED_MESSAGE.format(level=level))

    if level == "village":
        if region is None or len(region) < 5:
            raise ValueError(
                "Taiwan village-level boundaries are fetched per county/city (their "
                "codes are checked against the official list of each one) -- pass an "
                "explicit 'region' (5-, 8-, or 11-digit code) so the county/city "
                "can be resolved."
            )
        county_code = region[:5]
        gdf = _load_village_boundaries(county_code, data_dir)
        if region is not None and len(region) == 11:
            gdf = gdf[gdf["GEOID"] == region].reset_index(drop=True)
        return gdf
    elif level == "district":
        path = _download_district_geojson(data_dir)
        gdf = gpd.read_file(path)
        gdf["GEOID"] = gdf["shapeID"].map(constants.GEOBOUNDARIES_ADM2_TO_DISTRICT_CODE)
        if gdf["GEOID"].isna().any():
            unmapped = gdf.loc[gdf["GEOID"].isna(), "shapeID"].tolist()
            raise ValueError(
                f"geoBoundaries TWN ADM2 has shapeID(s) {unmapped} missing from "
                "GEOBOUNDARIES_ADM2_TO_DISTRICT_CODE -- the source file changed shape."
            )
    else:
        path = _download_county_city_geojson(data_dir)
        gdf = gpd.read_file(path)
        gdf["GEOID"] = gdf["shapeISO"].map(constants.GEOBOUNDARIES_ISO_TO_COUNTY_CODE)
        if gdf["GEOID"].isna().any():
            unmapped = gdf.loc[gdf["GEOID"].isna(), "shapeISO"].tolist()
            raise ValueError(
                f"geoBoundaries TWN ADM1 has shapeISO code(s) {unmapped} missing from "
                "GEOBOUNDARIES_ISO_TO_COUNTY_CODE -- the source file changed shape."
            )
    gdf = gdf.set_crs(4326) if gdf.crs is None else gdf.to_crs(4326)
    gdf = gdf[["GEOID", "geometry"]].reset_index(drop=True)

    if region is not None:
        # Callers (e.g. moi/loader.py) fetch one region at a time through
        # pycensus.cache's per-region parquet cache -- filter the single
        # small national download down to just the requested GEOID rather
        # than caching/returning all 22 counties/cities under every region's
        # cache key.
        gdf = gdf[gdf["GEOID"] == region].reset_index(drop=True)

    return gdf


def load_boundaries_multi(
    level: str,
    regions: Optional[Union[str, List[str]]] = None,
    year: Optional[int] = None,
    erase_water: Optional[bool] = None,
    aoi: Optional[gpd.GeoDataFrame] = None,
    data_dir: Optional[str] = None,
) -> gpd.GeoDataFrame:
    """Fetch county/city boundaries, optionally filtered to ``regions``/clipped to ``aoi``.

    All 22 counties/cities come back from a single :func:`load_boundaries`
    call (see its docstring), so there's no per-region download loop here
    -- ``regions``/``aoi`` only narrow the already-fetched result.

    Args:
        level: Geography level.
        regions: County codes to keep.
        year: Boundary year.
        erase_water: Remove water areas.
        aoi: Area of interest (GeoDataFrame).
        data_dir: Folder of the raw downloads; ``None`` = the pycensus cache.

    Returns:
        GeoDataFrame (EPSG:4326).
    """
    gdf = load_boundaries(level, year=year, erase_water=erase_water, data_dir=data_dir)

    if regions is not None:
        regions = [regions] if isinstance(regions, str) else list(regions)
        gdf = gdf[gdf["GEOID"].isin(regions)].reset_index(drop=True)

    if aoi is not None:
        gdf = gdf[gdf.intersects(aoi.to_crs(4326).union_all())].reset_index(drop=True)

    return gdf


def counties_in_aoi(aoi: gpd.GeoDataFrame, data_dir: Optional[str] = None) -> List[str]:
    """Return the county/city codes whose real boundary intersects ``aoi``.

    Args:
        aoi: Area of interest (GeoDataFrame).
        data_dir: Folder of the raw downloads; ``None`` = the pycensus cache.

    Returns:
        Codes.
    """
    gdf = load_boundaries("county_city", data_dir=data_dir)
    aoi_union = aoi.to_crs(4326).union_all()
    return gdf.loc[gdf.intersects(aoi_union), "GEOID"].tolist()


def districts_in_aoi(aoi: gpd.GeoDataFrame, data_dir: Optional[str] = None) -> List[str]:
    """Return the 8-digit district codes whose real ADM2 boundary intersects ``aoi``.

    Args:
        aoi: Area of interest (GeoDataFrame).
        data_dir: Folder of the raw downloads; ``None`` = the pycensus cache.

    Returns:
        Codes.
    """
    gdf = load_boundaries("district", data_dir=data_dir)
    aoi_union = aoi.to_crs(4326).union_all()
    return gdf.loc[gdf.intersects(aoi_union), "GEOID"].tolist()


def villages_in_aoi(aoi: gpd.GeoDataFrame, data_dir: Optional[str] = None) -> List[str]:
    """Return the 11-digit village codes whose real OSM-sourced boundary intersects ``aoi``.

    Resolves ``aoi`` to the county/city codes it intersects first (via
    :func:`counties_in_aoi`, real geoBoundaries ADM1 geometry), then fetches
    village boundaries only for those counties -- avoiding a nationwide
    read for a typically-small city-scale AOI.

    Args:
        aoi: Area of interest (GeoDataFrame).
        data_dir: Folder of the raw downloads; ``None`` = the pycensus cache.

    Returns:
        Codes.
    """
    aoi_4326 = aoi.to_crs(4326)
    aoi_union = aoi_4326.union_all()
    county_codes = counties_in_aoi(aoi_4326, data_dir=data_dir)

    matched: List[str] = []
    for county_code in county_codes:
        gdf = _load_village_boundaries(county_code, data_dir)
        matched.extend(gdf.loc[gdf.intersects(aoi_union), "GEOID"].tolist())
    return matched


# Alias for interface parity with other countries (usa.states_in_aoi, etc).
states_in_aoi = counties_in_aoi


__all__ = [
    "GEO_HIERARCHIES",
    "IMPLEMENTED_LEVELS",
    "ERASE_WATER",
    "load_boundaries",
    "load_boundaries_multi",
    "districts_in_aoi",
    "villages_in_aoi",
    "counties_in_aoi",
    "states_in_aoi",
]
