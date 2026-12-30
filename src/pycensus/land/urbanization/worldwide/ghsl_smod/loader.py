"""GHSL settlement model (GHS-SMOD R2023A) at 1 km: the degree-of-urbanisation class of every cell of the world, in Mollweide (ESRI:54009).

The global grid for an epoch (1975-2030 every 5 years; default 2020) is one 30-40 MB zip downloaded once into the cache; the area of interest is then
read as a window of the raster, never the whole world. SMOD codes: 30 urban centre, 23 dense urban cluster, 22 semi-dense urban cluster, 21 suburban or
peri-urban, 13 rural cluster, 12 low density rural, 11 very low density rural, 10 water. ``cls`` merges them into the four classes of the
resolution rule: 1 rural, 2 suburban, 3 urban cluster, 4 urban centre.

Source: European Commission, Joint Research Centre (JRC), Global Human Settlement Layer GHS-SMOD R2023A, https://ghsl.jrc.ec.europa.eu (open data).
"""
from __future__ import annotations
from typing import TYPE_CHECKING
from typing import Any

import tempfile
import zipfile
from pathlib import Path
from typing import Optional

import numpy as np

from pycensus.cache import get_cache_dir

if TYPE_CHECKING:
    from geohierarchy.resolution import ResolutionRules

if TYPE_CHECKING:
    import geopandas as gpd

JRC = "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_SMOD_GLOBE_R2023A"
URL = JRC + "/GHS_SMOD_E{e}_GLOBE_R2023A_54009_1000/V2-0/GHS_SMOD_E{e}_GLOBE_R2023A_54009_1000_V2_0.zip"
EPOCHS = tuple(range(1975, 2031, 5))
MOLLWEIDE = "ESRI:54009"
ATTRIBUTION = "European Commission, Joint Research Centre (JRC), Global Human Settlement Layer, GHS-SMOD R2023A (degree of urbanisation)."
CLASS_NAMES = {0: "no data / water", 1: "rural", 2: "suburban", 3: "urban cluster", 4: "urban centre"}
SMOD_TO_CLASS = {11: 1, 12: 1, 13: 1, 21: 2, 22: 3, 23: 3, 30: 4}


def _root(cache_dir: Optional[str]) -> Path:
    d = Path(cache_dir or get_cache_dir(create=False)) / "land" / "ghsl_smod"
    d.mkdir(parents=True, exist_ok=True)
    return d


def download(cache_dir: Optional[str] = None, epoch: int = 2020) -> Path:
    """The global 1 km SMOD GeoTIFF of ``epoch`` (downloaded and unzipped once).

    Args:
        cache_dir: Cache folder; ``None`` = the cache of pycensus.
        epoch: Year of the grid (``EPOCHS``).

    Returns:
        Path of the GeoTIFF.
    """
    if epoch not in EPOCHS:
        raise ValueError(f"epoch must be one of {EPOCHS}")
    root = _root(cache_dir)
    found = sorted(root.glob(f"GHS_SMOD_E{epoch}_*.tif"))
    if found:
        return found[0]
    import requests

    with tempfile.TemporaryDirectory(dir=root) as tmp:   # own folder: several processes may download at once
        zf = Path(tmp) / "smod.zip"
        with requests.get(URL.format(e=epoch), stream=True, timeout=600) as r:
            r.raise_for_status()
            with open(zf, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        if not zipfile.is_zipfile(zf):   # the server answers with a web page when it is down
            raise RuntimeError(f"{r.url} is not a zip: the GHSL server is unavailable, try later")
        with zipfile.ZipFile(zf) as z:
            z.extractall(tmp)
        zf.unlink()
        for p in sorted(Path(tmp).iterdir(), key=lambda p: p.suffix == ".tif"):   # the grid last: its presence means complete
            p.replace(root / p.name)
    return sorted(root.glob(f"GHS_SMOD_E{epoch}_*.tif"))[0]


def simple_class(smod: np.ndarray) -> np.ndarray:
    """The four-class code (1 rural, 2 suburban, 3 urban cluster, 4 urban centre; 0 water / no data) of SMOD codes."""
    s = np.asarray(smod, np.int64)
    out = np.zeros(s.shape, np.int8)
    for k, v in SMOD_TO_CLASS.items():
        out[s == k] = v
    return out


def load(aoi: gpd.GeoDataFrame, cache_dir: Optional[str] = None, epoch: int = 2020) -> gpd.GeoDataFrame:
    """The 1 km cells of the area of interest as points (cell centres, WGS84) with their SMOD code and class.

    Args:
        aoi: A GeoDataFrame / GeoSeries / shapely geometry in WGS84, or a ``(west, south, east, north)`` box. Only the raster window of its bounds is read.
        cache_dir: Cache folder; ``None`` = the cache of pycensus.
        epoch: Year of the grid.

    Returns:
        GeoDataFrame with ``lon``, ``lat``, ``smod`` (GHSL code) and ``cls`` (1-4); water and no-data cells are left out.
    """
    import geopandas as gpd
    import rasterio
    from pyproj import Transformer
    from rasterio.windows import from_bounds

    if isinstance(aoi, (tuple, list, np.ndarray)) and len(aoi) == 4 and np.ndim(aoi) == 1:
        box = tuple(float(v) for v in aoi)
    else:
        box = tuple(gpd.GeoSeries(aoi if isinstance(aoi, (gpd.GeoSeries, gpd.GeoDataFrame)) else [aoi], crs="EPSG:4326").total_bounds)
    w, s, e, n = box
    fwd = Transformer.from_crs("EPSG:4326", MOLLWEIDE, always_xy=True)
    xs, ys = zip(*[fwd.transform(x, y) for x in np.linspace(w, e, 25) for y in np.linspace(s, n, 25)])
    with rasterio.open(download(cache_dir, epoch)) as src:
        win = from_bounds(min(xs), min(ys), max(xs), max(ys), src.transform).round_offsets().round_lengths()
        a = src.read(1, window=win, boundless=True, fill_value=0)
        tr = src.window_transform(win)
    rows, cols = np.nonzero(simple_class(a) > 0)
    x, y = tr * (cols + 0.5, rows + 0.5)
    lon, lat = Transformer.from_crs(MOLLWEIDE, "EPSG:4326", always_xy=True).transform(x, y)
    g = gpd.GeoDataFrame({"lon": lon, "lat": lat, "smod": a[rows, cols].astype(np.int16), "cls": simple_class(a[rows, cols])},
                         geometry=gpd.points_from_xy(lon, lat), crs="EPSG:4326")
    return g[(g.lon >= w) & (g.lon <= e) & (g.lat >= s) & (g.lat <= n)].reset_index(drop=True)


def sample_smod(lon: np.ndarray, lat: np.ndarray, cache_dir: Optional[str] = None, epoch: int = 2020) -> np.ndarray:
    """GHSL SMOD code of the 1 km cell under each point (WGS84): 30 urban centre, 23 dense urban cluster, 22 semi-dense urban cluster, 21 suburban or peri-urban, 13 rural cluster,
    12 low density rural, 11 very low density rural, 10 water (0 where the grid has no data)."""
    import rasterio
    from pyproj import Transformer

    x, y = Transformer.from_crs("EPSG:4326", MOLLWEIDE, always_xy=True).transform(np.asarray(lon, float), np.asarray(lat, float))
    with rasterio.open(download(cache_dir, epoch)) as src:
        vals = np.array([v[0] for v in src.sample(zip(x, y), indexes=1, masked=False)])
    return vals.astype(np.int16)


def sample(lon: np.ndarray, lat: np.ndarray, cache_dir: Optional[str] = None, epoch: int = 2020) -> np.ndarray:
    """Class (1-4) of the 1 km cell under each point (WGS84); 0 where the grid has water or no data."""
    return simple_class(sample_smod(lon, lat, cache_dir, epoch))


def polygon_resolution(polygons: gpd.GeoDataFrame, cache_dir: Optional[str] = None, epoch: int = 2020, rules: Optional[ResolutionRules] = None) -> np.ndarray:
    """High / medium / low / coarse label (``geohierarchy.resolution``) of every polygon, from the 1 km cells whose centre lies in it.
    Water and very low density rural cells count for nothing; low density rural counts 0.75, rural cluster 1, suburban 2, semi-dense urban cluster 2.5,
    dense urban cluster 3 and urban centre 4 rural-equivalent cells.

    Args:
        polygons: GeoDataFrame of the native polygons of a source (any CRS).
        cache_dir: Cache folder; ``None`` = the cache of pycensus.
        epoch: Year of the grid.
        rules: ``geohierarchy.resolution.ResolutionRules`` (cell weights and class limits); ``None`` = the defaults.

    Returns:
        ``int8`` array in the order of ``polygons``.
    """
    import geopandas as gpd
    from geohierarchy import resolution as rs

    p = polygons.to_crs("EPSG:4326").reset_index(drop=True)
    pts = load(p.total_bounds, cache_dir, epoch)
    j = gpd.sjoin(pts[["smod", "geometry"]], p[["geometry"]], how="inner", predicate="within")
    poly_of_cell = j["index_right"].to_numpy()
    rules = rules or rs.DEFAULT_RULES
    E, n = rs.equivalent_cells(poly_of_cell, j["smod"].to_numpy(), len(p), rules)
    area = p.to_crs(6933).geometry.area.to_numpy() / 1e6
    return rs.polygon_resolution(E, n, area, rules)
