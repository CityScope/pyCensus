"""Boundary fetching shared by every Canada census source.

Technical aspects:
    2021 cartographic boundary shapefiles (EPSG:3347): province
    (``lpr_000b21a_e.zip``), census subdivision (``lcsd000b21a_e.zip``),
    dissemination area (``lda_000b21a_e.zip``) and block
    (``ldb_000b21a_e.zip``). The DA and DB files answer GET only (HEAD is 404).
    Block counts come from the Geographic Attribute File, not a table cube.
    ``nation`` is not wired up.

    Each file is national, so it is downloaded once (cached under
    ``<data_dir>/raw/statcan_boundaries/``) and filtered per province, and
    :func:`provinces_in_aoi` intersects the real province polygons.

Source:
    https://www12.statcan.gc.ca/census-recensement/2021/geo/sip-pis/boundary-limites/index2021-eng.cfm
"""

from __future__ import annotations
from pycensus.cache import get_data_dir

import zipfile
from pathlib import Path
from typing import List, Optional, Union

import geopandas as gpd
import pandas as pd
import requests

from pycensus.levels import resolve as _resolve_level
from pycensus.clients.statcan import constants

# Levels with a real, verified boundary source wired up (see module docstring).
IMPLEMENTED_LEVELS = ("province", "census_division", "municipality", "census_tract", "dissemination-area", "dissemination-block")

# StatCan shapefile column holding each level's id, mapped to the common "GEOID".
_ID_COLUMN = {
    "province": "PRUID",
    "census_division": "CDUID",
    "municipality": "CSDUID",
    "census_tract": "CTUID",
    "dissemination-area": "DAUID",
    "dissemination-block": "DBUID",
}

# Basename (inside the zip) of the shapefile for each level.
_SHP_BASENAME = {
    "province": "lpr_000b21a_e",
    "census_division": "lcd_000b21a_e",
    "municipality": "lcsd000b21a_e",
    "census_tract": "lct_000b21a_e",
    "dissemination-area": "lda_000b21a_e",
    "dissemination-block": "ldb_000b21a_e",
}

# Levels whose national shapefile carries a PRUID column, needed to filter
# to one province (province rows are already PRUID-keyed; municipality,
# dissemination-area, and dissemination-block rows carry PRUID as an extra
# column for dissemination-block: ldb_000b21a_e.shp
# columns are DBUID/DGUID/DBRPLAMX/DBRPLAMY/LANDAREA/PRUID).
_HAS_PRUID_COLUMN = ("census_division", "municipality", "census_tract", "dissemination-area", "dissemination-block")


def _raw_dir(data_dir: Optional[str] = None) -> Path:
    base = get_data_dir("canada", data_dir)
    raw_dir = base / "raw" / "statcan_boundaries"
    raw_dir.mkdir(parents=True, exist_ok=True)
    return raw_dir


def _download_boundary_zip(level: str, data_dir: Optional[str] = None) -> Path:
    """Download (once, cached on disk) the national StatCan boundary zip for one level."""
    url = constants.BOUNDARY_URLS.get(level)
    if url is None:
        raise ValueError(f"No StatCan boundary URL known for level '{level}'")

    raw_dir = _raw_dir(data_dir)
    zip_path = raw_dir / f"{level}.zip"
    if zip_path.exists() and zip_path.stat().st_size > 0:
        return zip_path

    response = requests.get(url, stream=True, timeout=300)
    response.raise_for_status()
    tmp_path = zip_path.with_suffix(".zip.part")
    with open(tmp_path, "wb") as f:
        for chunk in response.iter_content(chunk_size=1 << 20):
            if chunk:
                f.write(chunk)
    tmp_path.rename(zip_path)
    return zip_path


def _extract_shapefile(level: str, data_dir: Optional[str] = None) -> Path:
    """Extract (once, cached on disk) the shapefile sibling files for one level."""
    basename = _SHP_BASENAME[level]
    extract_dir = _raw_dir(data_dir) / level
    shp_path = extract_dir / f"{basename}.shp"
    if shp_path.exists():
        return shp_path

    zip_path = _download_boundary_zip(level, data_dir)
    extract_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        members = [m for m in zf.namelist() if Path(m).name.lower().startswith(basename.lower() + ".")]
        if not any(m.lower().endswith(".shp") for m in members):
            raise FileNotFoundError(
                f"No '{basename}.shp' found inside {zip_path} for level '{level}' -- "
                f"StatCan may have changed the boundary file layout"
            )
        for member in members:
            target = extract_dir / Path(member).name
            with zf.open(member) as src, open(target, "wb") as dst:
                dst.write(src.read())
    return shp_path


# StatCan's boundary-file site (www12.statcan.gc.ca) answers 403 to some networks; the same 2021 cartographic boundary files are
# served by StatCan's ArcGIS REST service, which is the fallback.
_ARCGIS_BASE = "https://geo.statcan.gc.ca/geo_wa/rest/services/2021/Cartographic_boundary_files/MapServer"
_ARCGIS_LAYER = {"province": 0, "census_division": 4, "municipality": 9, "census_tract": 11, "dissemination-area": 12, "dissemination-block": 13}


#: (west, south, east, north) of the AOI being loaded; the ArcGIS fallback only queries this envelope (province-wide queries are refused).
_AOI_BBOX: Optional[tuple] = None


def boundary_zip_available(level: str, data_dir: Optional[str] = None) -> bool:
    """True when the national boundary zip of ``level`` is cached on disk or the file site answers (it 403s some networks).

    Args:
        level: Boundary level.
        data_dir: Folder of the raw downloads; ``None`` = the pycensus cache.

    Returns:
        True if usable.
    """
    zip_path = _raw_dir(data_dir) / f"{level}.zip"
    if zip_path.exists() and zip_path.stat().st_size > 0:
        return True
    try:
        return requests.get(constants.BOUNDARY_URLS[level], stream=True, timeout=30).status_code == 200
    except requests.RequestException:
        return False


def _arcgis_envelope(url: str, fields: str, where: str, bbox: tuple, level: str, depth: int = 0) -> list:
    """Features intersecting ``bbox``; splits the envelope in four while the service answers too much / errors."""
    params = {"where": where, "outFields": fields, "outSR": 4326, "f": "geojson", "returnGeometry": "true",
              }
    if bbox is not None:
        params.update({"geometry": ",".join(f"{v:.6f}" for v in bbox), "geometryType": "esriGeometryEnvelope", "inSR": 4326,
                       "spatialRel": "esriSpatialRelIntersects"})
    if level == "province":
        params["maxAllowableOffset"] = 0.005
    ok, feats, more = False, [], False
    try:
        r = requests.get(url, params=params, timeout=300)
        if r.status_code == 200:
            j = r.json()
            ok, feats, more = "features" in j, j.get("features", []), bool(j.get("exceededTransferLimit"))
    except (requests.RequestException, ValueError):
        pass
    if ok and not more:
        return feats
    if bbox is None:
        raise RuntimeError(f"StatCan ArcGIS refused the {level} query")
    if depth >= 6:
        if ok:
            return feats
        raise RuntimeError(f"StatCan ArcGIS refused the {level} query for {bbox}")
    w, s_, e, n = bbox
    mx, my = (w + e) / 2, (s_ + n) / 2
    out = []
    for q in ((w, s_, mx, my), (mx, s_, e, my), (w, my, mx, n), (mx, my, e, n)):
        out += _arcgis_envelope(url, fields, where, q, level, depth + 1)
    return out


def _load_arcgis(level: str, pruid: Optional[str], data_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """Boundaries of one level inside the AOI envelope from StatCan's ArcGIS service (cached as parquet per envelope)."""
    import hashlib

    bbox = None if level == "province" else _AOI_BBOX
    key = hashlib.md5(f"{level}{pruid}{bbox}".encode()).hexdigest()[:10]
    cache = _raw_dir(data_dir) / f"arcgis_{level}_{key}.parquet"
    if cache.exists():
        cached = gpd.read_parquet(cache)
        cached["geometry"] = cached.geometry.buffer(0)
        return cached
    url = f"{_ARCGIS_BASE}/{_ARCGIS_LAYER[level]}/query"
    id_col = _ID_COLUMN[level]
    fields = ",".join([id_col] + (["PRUID"] if level in _HAS_PRUID_COLUMN else []))
    where = f"PRUID='{pruid}'" if pruid and level != "province" else "1=1"
    feats = _arcgis_envelope(url, fields, where, bbox, level)
    if not feats:
        raise RuntimeError(f"StatCan ArcGIS returned no {level} boundaries for {where} in {bbox}")
    gdf = gpd.GeoDataFrame.from_features(feats, crs=4326).drop_duplicates(subset=[id_col]).reset_index(drop=True)
    gdf["geometry"] = gdf.geometry.buffer(0)   # the service's polygons can self-touch; overlays on them raise TopologyException
    gdf.to_parquet(cache)
    return gdf


def _load_national(level: str, data_dir: Optional[str] = None, pruid: Optional[str] = None) -> gpd.GeoDataFrame:
    """Load the full national boundary shapefile for one level, in EPSG:4326 (ArcGIS fallback when the file site refuses)."""
    try:
        shp_path = _extract_shapefile(level, data_dir)
        gdf = gpd.read_file(shp_path)
    except requests.RequestException:
        gdf = _load_arcgis(level, pruid, data_dir)
    id_col = _ID_COLUMN[level]
    gdf = gdf.rename(columns={id_col: "GEOID"})
    gdf["GEOID"] = gdf["GEOID"].astype(str)
    gdf = gdf.to_crs(4326)
    keep = ["GEOID", "geometry"] + (["PRUID"] if level in _HAS_PRUID_COLUMN else [])
    return gdf[keep]


def provinces_in_aoi(aoi: gpd.GeoDataFrame, year: int = 2021, data_dir: Optional[str] = None) -> List[str]:
    """Return the PRUIDs of every province/territory that actually intersects ``aoi``.

    Unlike ``mexico.geography.states_in_aoi``'s bounding-box heuristic,
    this tests against the real national province boundary file (already
    a single, already-cached national download -- see module docstring),
    so the result is exact rather than approximate.

    Args:
        aoi: Area of interest (GeoDataFrame).
        year: Boundary year.
        data_dir: Folder of the raw downloads; ``None`` = the pycensus cache.

    Returns:
        PRUIDs.
    """
    provinces = _load_national("province", data_dir)
    aoi_union = aoi.to_crs(4326).union_all()
    matches = provinces[provinces.intersects(aoi_union)]
    return matches["GEOID"].tolist()


def load_boundaries(
    level: str,
    province: Optional[str] = None,
    year: int = 2021,
    erase_water: Optional[bool] = None,
    data_dir: Optional[str] = None,
) -> gpd.GeoDataFrame:
    """Fetch real StatCan 2021 boundaries for one Canada geography level.

    Args:
        level: Standard geometry level name, resolved through :func:`pycensus.levels.resolve`.
            :data:`IMPLEMENTED_LEVELS` and the module docstring for exactly
            which levels have a real, verified boundary source.
        province: Province code (PRUID), name, or postal abbreviation.
            Required -- narrows the national shapefile to one province's
            rows (a single row for ``level="province"``, every census
            subdivision in that province for ``level="municipality"``).
        year: Vintage year. Only 2021 is wired up.
        erase_water: Accepted for interface parity with ``usa.geography``
            but not implemented (StatCan's cartographic boundary files are
            already land-only polygons).
        data_dir: Base directory for the raw StatCan boundary zip cache.
            Defaults to :data:`pycensus.canada.constants.DEFAULT_DATA_DIR`.

    Returns:
        GeoDataFrame with a ``GEOID`` column (StatCan's ``PRUID`` or
        ``CSDUID``) and geometry, reprojected to EPSG:4326.

    Raises:
        ValueError: If ``province`` is not given, or ``level`` has no
            implemented boundary source yet.
    """
    level = _resolve_level(level, "canada")

    if level not in IMPLEMENTED_LEVELS:
        raise ValueError(
            f"Canada boundaries for level '{level}' are not implemented yet -- only "
            f"{IMPLEMENTED_LEVELS} are wired to a real StatCan source. See "
            f"pycensus.canada.geography module docstring."
        )

    if not province:
        raise ValueError("'province' is required: StatCan boundaries are filtered per province")

    pruid = constants.province_code(province)
    national = _load_national(level, data_dir, pruid)

    if level == "province":
        gdf = national[national["GEOID"] == pruid]
    else:
        gdf = national[national["PRUID"].astype(str) == pruid].drop(columns=["PRUID"])

    return gdf.reset_index(drop=True)


def load_boundaries_multi(
    level: str,
    provinces: Optional[Union[str, List[str]]] = None,
    year: int = 2021,
    erase_water: Optional[bool] = None,
    aoi: Optional[gpd.GeoDataFrame] = None,
    data_dir: Optional[str] = None,
) -> gpd.GeoDataFrame:
    """Fetch and concatenate boundaries across one or more provinces, optionally clipped to an AOI.

    Args:
        level: Standard geometry level name.
        provinces: Province code(s)/name(s)/abbreviation(s). If ``None``,
            uses every province/territory (13 -- cheap here since the
            underlying shapefile is a single national download already).
        year: Vintage year (see :func:`load_boundaries`).
        erase_water: Accepted for interface parity, not implemented.
        aoi: If given, the result is filtered to geometries intersecting it.
        data_dir: Base directory for the raw StatCan boundary zip cache.

    Returns:
        GeoDataFrame with a ``GEOID`` column, geometry, in EPSG:4326.
    """
    if provinces is None:
        provinces = list(constants.PROVINCE_CODES.keys())
    elif isinstance(provinces, str):
        provinces = [provinces]

    pruids = [constants.province_code(p) for p in provinces]

    parts = [load_boundaries(level, p, year, erase_water, data_dir) for p in pruids]
    result = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), geometry="geometry", crs=4326)

    if aoi is not None:
        result = result[result.intersects(aoi.to_crs(4326).union_all())].reset_index(drop=True)

    return result


__all__ = [
    "IMPLEMENTED_LEVELS",
    "provinces_in_aoi",
    "load_boundaries",
    "load_boundaries_multi",
]
