"""Loader for WorldPop gridded population/age-sex-structure rasters.

Downloads WorldPop rasters (https://www.worldpop.org/, REST API:
https://www.worldpop.org/sdi/introapi) for a given area of interest and
year. Unlike pyCensus' vector/tabular sources (e.g. :mod:`pycensus.usa.acs`),
WorldPop ships gridded raster data, so every ``download_*``/``fetch_*``
function here returns a filesystem path to a downloaded/derived GeoTIFF
rather than a GeoDataFrame -- callers that need a :class:`geopandas.GeoDataFrame`
(e.g. for :meth:`geohierarchy.GeoHierarchy.add_level`) are expected to
vectorize/sample the raster themselves and expose the result through the
``worldpop`` accessor registered in :mod:`pycensus.demography.population.worldwide.worldpop.schema`.

Technical aspects:
    WorldPop publishes population data across several REST-queryable
    dataset families (https://hub.worldpop.org/rest/data). Two are wired up
    here, both real:

    - ``pop`` (subset ``G2_CN_POP_R25A_{resolution}``): a single total-
      population GeoTIFF per country/year, covering 2015-2030. This is
      :func:`download_worldpop_population`'s default path.
    - ``age_structures`` (subset ``G2_CN_Age_R25A_{resolution}``): the full
      age-and-sex-disaggregated breakdown per country/year, also covering
      2015-2030 -- one GeoTIFF per (sex, 5-year age bin) plus two
      pre-aggregated total-by-sex files (``T_M``/``T_F``). Age bins are
      ``00`` (age 0), ``01`` (ages 1-4), then 5-year bins ``05``, ``10``,
      ``15``, ..., ``90`` (90+). :func:`download_worldpop_layer` builds
      :data:`GLOBAL_SCHEMA_FEATURES` from this family:

      - ``malePopulation``/``femalePopulation``: the ``T_M``/``T_F`` files
        directly -- no band math, exact (not an approximation).
      - ``over65Population``: sum of bins ``65``..``90`` -- exact, since
        WorldPop's bin boundaries happen to include 65.
      - ``under18Population``: sum of bins ``00``,``01``,``05``,``10``
        (ages 0-14) plus **0.6x** of bin ``15`` (ages 15-19), the linear-
        within-bin share that falls under 18 (ages 15-17 = 3 of the bin's
        5 years). WorldPop's per-year age-sex product has no dataset with
        an exact 18-year cutoff for years other than 2015. This is a documented linear-
        interpolation approximation, not an exact figure.
      - ``adultPopulation``: total population (sum of all ``t_XX`` bins)
        minus ``under18Population`` -- inherits the same bin-15
        approximation.

      Note ``population`` (from the ``pop`` family) and
      malePopulation+femalePopulation (from ``age_structures``) come from
      *different* WorldPop models and are not guaranteed to sum to
      identical totals -- both are real, independently verified WorldPop
      products, just not cross-consistent by construction.

    Three more REST families are used:

    - ``births`` (subset ``bic``) and ``pregnancies`` (subset
      ``individual_countries``): per-pixel estimates, one ``.7z`` GeoTIFF per
      country, 2015 only, and only for some countries (not e.g. Spain, the USA
      or Germany); an uncovered country raises ``ValueError``.
    - ``dug`` (subset ``dug_g2_v1``, Degree of Urbanisation 2015-2030): a class
      raster, not a count: 0 nodata/water, 1 rural, 2 urban cluster, 3 urban
      centre (https://ghsl.jrc.ec.europa.eu/degurbaDefinitions.php). The
      ``urbanPopulation`` feature resamples it (nearest, 1 km Mollweide
      ESRI:54009) onto the population raster and keeps the population of
      classes 2 and 3.

    Every downloaded/derived raster is cached on disk by
    (``iso3``, ``year``, ``resolution``, file/feature) -- re-running with
    the same arguments and ``overwrite=False`` reuses the cached file
    instead of re-downloading/re-deriving.
"""

from __future__ import annotations

import os
import threading
import warnings
import zipfile
from datetime import date, datetime
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import geopandas as gpd
import numpy as np
import py7zr
import rasterio
import rasterio.warp
import rasterio.windows
import requests
from tqdm import tqdm
from geohierarchy.geocoding import get_country_region  # noqa: F401  (one implementation, in geohierarchy)

# Age bin code -> (lower_bound_years, under18_weight). under18_weight is the
# fraction of that bin's population assumed to be under 18, using a linear-
# within-bin approximation (see module docstring). Bins above 15 have
# weight 0 (entirely 18+); bins below (00/01/05/10) have weight 1
# (entirely under 18).
_AGE_BIN_LOWER_BOUND: Dict[str, int] = {
    "00": 0, "01": 1, "05": 5, "10": 10, "15": 15, "20": 20, "25": 25,
    "30": 30, "35": 35, "40": 40, "45": 45, "50": 50, "55": 55, "60": 60,
    "65": 65, "70": 70, "75": 75, "80": 80, "85": 85, "90": 90,
}
_UNDER18_BIN_WEIGHT: Dict[str, float] = {
    "00": 1.0, "01": 1.0, "05": 1.0, "10": 1.0, "15": 0.6,
}
_OVER65_BINS: Tuple[str, ...] = ("65", "70", "75", "80", "85", "90")

GLOBAL_SCHEMA_FEATURES: Tuple[str, ...] = (
    "population",
    "malePopulation",
    "femalePopulation",
    "under18Population",
    "over65Population",
    "adultPopulation",
    "urbanPopulation",
)
"""Feature names (matching global_schema.json) that :func:`download_worldpop_layer` supports.

``births``/``pregnancies`` are left out although implemented: WorldPop only has
them for 2015. ``urbanPopulation`` has a raster for every year 2015-2030.
"""




def _resolve_iso3(aoi: gpd.GeoDataFrame) -> str:
    if aoi.crs is None:
        raise ValueError("AOI GeoDataFrame must have a CRS defined (e.g., EPSG:4326).")
    aoi = aoi.to_crs(epsg=4326)
    centroid = aoi.union_all().centroid
    lon, lat = centroid.x, centroid.y
    country_code = get_country_region(lat, lon, code_format="alpha_3", get_region=False)
    if not country_code:
        raise ValueError("Could not resolve country ISO3 code from AOI centroid.")
    return country_code.upper()


def _resolve_year(value: Union[date, datetime, int]) -> int:
    if isinstance(value, int):
        return value
    return value.year


def _requests_get(url: str, retries: int = 6, **kwargs):
    """`requests.get` with a timeout and retries on connection errors / 429 / 5xx (the WorldPop REST API is flaky)."""
    import time

    kwargs.setdefault("timeout", 60)
    last: Optional[Exception] = None
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(url, **kwargs)
            if r.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(min(10 * attempt, 60))
                continue
            return r
        except requests.RequestException as exc:
            last = exc
            if attempt == retries:
                raise
            time.sleep(min(10 * attempt, 60))
    raise last  # pragma: no cover


_PATH_LOCKS: dict = {}
_PATH_LOCKS_GUARD = threading.Lock()


def _path_lock(path: str) -> threading.Lock:
    """One lock per destination file. Layers that need the same raster run in threads; two of them writing its ``.part`` file at once
    corrupt it or fail at the final rename, so the second waits and then finds the finished file."""
    with _PATH_LOCKS_GUARD:
        return _PATH_LOCKS.setdefault(os.path.abspath(path), threading.Lock())


def _download_to(url: str, dest_path: str, overwrite: bool, chunk_size: int = 1048576, retries: int = 6) -> str:
    """Stream ``url`` to ``dest_path`` (see `_download_locked`), one thread at a time per file."""
    if os.path.isfile(dest_path) and not overwrite:
        return dest_path
    with _path_lock(dest_path):
        return _download_locked(url, dest_path, overwrite, chunk_size, retries)


def _download_locked(url: str, dest_path: str, overwrite: bool, chunk_size: int = 1048576, retries: int = 6) -> str:
    """Stream ``url`` to ``dest_path`` with a progress bar, reusing an existing file unless ``overwrite``.

    WorldPop's server drops connections and rate-limits (dozens of age/sex rasters are fetched per country), so the download has a
    timeout, resumes a partial ``.part`` file with an HTTP Range request and retries with backoff instead of failing the whole run.
    """
    import time

    if os.path.isfile(dest_path) and not overwrite:
        return dest_path

    os.makedirs(os.path.dirname(dest_path) or ".", exist_ok=True)
    tmp_path = dest_path + ".part"
    if overwrite and os.path.exists(tmp_path):
        os.remove(tmp_path)
    last_exc: Optional[Exception] = None
    for attempt in range(1, retries + 1):
        try:
            done = os.path.getsize(tmp_path) if os.path.exists(tmp_path) else 0
            headers = {"Range": f"bytes={done}-"} if done else {}
            with requests.get(url, stream=True, timeout=120, headers=headers) as r:
                if r.status_code == 416:  # the .part file already holds the whole file
                    break
                if r.status_code in (429, 500, 502, 503, 504):
                    raise requests.HTTPError(f"{r.status_code} from {url}")
                r.raise_for_status()
                resumed = bool(done) and r.status_code == 206
                total_size = int(r.headers.get("content-length", 0)) + (done if resumed else 0)
                with open(tmp_path, "ab" if resumed else "wb") as f, tqdm(
                    total=total_size, initial=done if resumed else 0, unit="B", unit_scale=True,
                    desc=os.path.basename(dest_path), ncols=100
                ) as pbar:
                    for chunk in r.iter_content(chunk_size=chunk_size):
                        if chunk:
                            f.write(chunk)
                            pbar.update(len(chunk))
            break
        except (requests.RequestException, OSError) as exc:
            last_exc = exc
            if attempt == retries:
                raise
            time.sleep(min(10 * attempt, 60))
    os.replace(tmp_path, dest_path)
    return dest_path

    os.makedirs(os.path.dirname(dest_path) or ".", exist_ok=True)
    with requests.get(url, stream=True) as r:
        r.raise_for_status()
        total_size = int(r.headers.get("content-length", 0))
        tmp_path = dest_path + ".part"
        with open(tmp_path, "wb") as f, tqdm(
            total=total_size, unit="B", unit_scale=True, desc=os.path.basename(dest_path), ncols=100
        ) as pbar:
            for chunk in r.iter_content(chunk_size=chunk_size):
                if chunk:
                    f.write(chunk)
                    pbar.update(len(chunk))
        os.replace(tmp_path, dest_path)
    return dest_path


def _clip_to_aoi(src_path: str, aoi: gpd.GeoDataFrame, dest_path: str, overwrite: bool, pad_deg: float = 0.05) -> str:
    """Clip a downloaded raster to the AOI (see `_clip_locked`), one thread at a time per output file."""
    if os.path.isfile(dest_path) and not overwrite:
        return dest_path
    with _path_lock(dest_path):
        return _clip_locked(src_path, aoi, dest_path, overwrite, pad_deg)


def _clip_locked(src_path: str, aoi: gpd.GeoDataFrame, dest_path: str, overwrite: bool, pad_deg: float = 0.05) -> str:
    """Clip an already-downloaded raster to the AOI's bounding box (plus a small pad).

    WorldPop's rasters are per-country (e.g. a ~63000x430000-pixel USA grid), and every
    downstream step here (:func:`_weighted_sum_rasters`, :func:`_derive_urban_population`)
    processes the full array -- for a small AOI like a single metro area inside a huge country,
    that's tens of billions of pixels of wasted per-band computation for a result that only ever
    needs a few hundred thousand. A *remote* windowed read (GDAL ``/vsicurl/``) was tried first
    but WorldPop's file server advertises ``Accept-Ranges: bytes`` without actually honoring
    Range requests -- so this clips locally, right after the (unavoidable) full download,
    before the file is handed to any per-pixel math. This is real, lossless clipping (an exact
    crop of real WorldPop pixels), not resampling or approximation.
    """
    if os.path.isfile(dest_path) and not overwrite:
        return dest_path
    os.makedirs(os.path.dirname(dest_path) or ".", exist_ok=True)
    # Pad in WGS84 degrees (a stable, intuitive unit for callers), then reproject into the
    # raster's own CRS -- most WorldPop rasters are WGS84, but DUG ships in Mollweide
    # (ESRI:54009), so padding/clipping must happen in whatever CRS `src` actually uses.
    aoi_wgs84 = aoi.to_crs("EPSG:4326") if aoi.crs is not None else aoi
    minx, miny, maxx, maxy = aoi_wgs84.total_bounds
    minx, miny, maxx, maxy = minx - pad_deg, miny - pad_deg, maxx + pad_deg, maxy + pad_deg
    with rasterio.open(src_path) as src:
        if src.crs is not None and str(src.crs) != "EPSG:4326":
            minx, miny, maxx, maxy = rasterio.warp.transform_bounds("EPSG:4326", src.crs, minx, miny, maxx, maxy)
        window = rasterio.windows.from_bounds(minx, miny, maxx, maxy, transform=src.transform)
        window = window.round_offsets().round_lengths()
        window = window.intersection(rasterio.windows.Window(0, 0, src.width, src.height))
        if window.width <= 0 or window.height <= 0:
            raise ValueError(f"AOI window does not intersect raster bounds for {src_path}")
        data = src.read(1, window=window)
        out_transform = rasterio.windows.transform(window, src.transform)
        profile = src.profile.copy()
        profile.update(height=window.height, width=window.width, transform=out_transform, tiled=False)
        profile.pop("blockxsize", None)
        profile.pop("blockysize", None)
    tmp_path = dest_path + ".part"
    with rasterio.open(tmp_path, "w", **profile) as dst:
        dst.write(data, 1)
    os.replace(tmp_path, dest_path)
    return dest_path


def _download_and_unzip(url: str, folder: str, overwrite: bool, prefer_substring: Optional[str] = None) -> str:
    """Download ``url``; if it's a ``.zip``, extract it and return the path to the raster inside.

    This is the "zip handling addressed properly directly in pycensus"
    entry point -- callers never need to check ``.endswith(".zip")`` or
    call :mod:`zipfile` themselves (see the module's git history / the
    notebook pattern this replaces).

    Args:
        url: File URL to download.
        folder: Destination directory.
        overwrite: If ``True``, re-download/re-extract even if a cached
            copy exists.
        prefer_substring: If the zip contains more than one ``.tif``, pick
            the one whose filename contains this substring (e.g. ``"_T_"``
            for a "total" band). If not given, or no filename matches, and
            there's more than one ``.tif``, raises ``ValueError`` rather
            than silently guessing.

    Returns:
        Path to a single GeoTIFF file (either the direct download, or the
        selected/only ``.tif`` extracted from a downloaded zip).
    """
    fname = os.path.basename(url)
    dest_path = os.path.join(folder, fname)
    _download_to(url, dest_path, overwrite)

    if not dest_path.lower().endswith(".zip"):
        return dest_path

    extract_dir = os.path.splitext(dest_path)[0]
    marker = os.path.join(extract_dir, ".extracted")
    if overwrite or not os.path.exists(marker):
        os.makedirs(extract_dir, exist_ok=True)
        with zipfile.ZipFile(dest_path, "r") as zf:
            zf.extractall(extract_dir)
        open(marker, "w").close()

    tifs = sorted(f for f in os.listdir(extract_dir) if f.lower().endswith(".tif"))
    if not tifs:
        raise FileNotFoundError(f"No .tif file found inside downloaded zip {dest_path}")
    if len(tifs) == 1:
        return os.path.join(extract_dir, tifs[0])
    if prefer_substring:
        matches = [t for t in tifs if prefer_substring in t]
        if len(matches) == 1:
            return os.path.join(extract_dir, matches[0])
    raise ValueError(
        f"Zip {dest_path} contains {len(tifs)} .tif files ({tifs}) and no unambiguous "
        f"'prefer_substring' match -- pass a more specific prefer_substring."
    )


DATA_HOST = "https://data.worldpop.org/"


def _row_files(row: Dict[str, Any]) -> List[str]:
    """Addresses of the files of a hub row: ``files``, else the path of ``data_file`` (the hub leaves ``files`` out at times)."""
    files = row.get("files") or ([DATA_HOST + row["data_file"].lstrip("/")] if row.get("data_file") else [])
    if not files:
        raise ValueError(f"the WorldPop hub lists no file for {row.get('title') or row.get('id')}")
    return list(files)


def _population_url(dataset: str, iso3: str, year: int, resolution: Optional[str], subset: Optional[str]) -> str:
    """Hub API URL of the dataset/subset that serves this year."""
    url = None
    if dataset == "pop":
        if year < 2015:
            if (resolution == "100m") and (subset is None):
                subset = "wpgpunadj"
            elif (resolution == "1km") and (subset is None):
                subset = "wpicuadj1km"

            url = f"https://hub.worldpop.org/rest/data/{dataset}/{subset}?iso3={iso3}"

        elif 2015 <= year <= 2030:
            if resolution is None:
                resolution = "100m"
            subset = f"G2_CN_POP_R25A_{resolution}"
            url = f"https://hub.worldpop.org/rest/data/pop/{subset}?iso3={iso3}"

        else:
            raise ValueError(f"No WorldPop dataset available for year {year}")

    elif dataset == "age_structures":
        if resolution is None:
            resolution = "100m"

        if subset is None:
            subset = f"G2_CN_Age_R25A_{resolution}"

        if subset in ("under_18", "U18"):
            subset = f"G2_Age_U18_R25A_{resolution}"

        url = f"https://hub.worldpop.org/rest/data/{dataset}/{subset}?iso3={iso3}"

    else:
        raise ValueError(f"Unknown WorldPop dataset family '{dataset}'")

    return url


def download_worldpop_population(
    aoi: gpd.GeoDataFrame,
    date: Union[date, datetime, int],
    folder: Optional[str] = None,
    overwrite: bool = False,
    resolution: str = "100m",
    dataset: str = "pop",
    subset: str = "wpgpunadj",
) -> str:
    """Download a WorldPop population (or age-structure) raster, clipped to the AOI.

    Args:
        aoi: Area with a CRS; its centroid gives the country.
        date: Date or year.
        folder: Output folder; default the shared ``worldpop`` cache, ``""`` the current one.
        overwrite: Download again.
        resolution: ``"100m"`` or ``"1km"``.
        dataset: ``"pop"`` or ``"age_structures"``.
        subset: Subset code, replaced where the year requires another; ``"under_18"``/``"U18"``
            for age structures under 18.

    Returns:
        Path of the GeoTIFF (extracted if the download is a zip).

    Raises:
        ValueError: No country, CRS or matching dataset.
        requests.HTTPError: A request failed.
    """
    if isinstance(date, int):
        date = datetime(year=date, month=1, day=1)

    if folder == "":
        folder = os.getcwd()
    elif folder is None:
        from pycensus.cache import get_worldpop_dir as _gcd

        folder = str(_gcd())

    iso3 = _resolve_iso3(aoi)
    year = _resolve_year(date)
    url = _population_url(dataset, iso3, year, resolution, subset)

    r = _requests_get(url)
    r.raise_for_status()
    data = r.json()["data"]

    # Find dataset for the requested year
    row = next((d for d in data if str(d.get("popyear")) == str(year)), None)
    if row is None:
        raise ValueError(f"No WorldPop population dataset available for {iso3} in {year}.")

    file_url = _row_files(row)[0]
    os.makedirs(folder, exist_ok=True)
    full_path = _download_and_unzip(file_url, folder, overwrite, prefer_substring="_T_")
    clipped_path = os.path.join(folder, "clipped_" + os.path.basename(full_path))
    return _clip_to_aoi(full_path, aoi, clipped_path, overwrite)


def _fetch_age_structure_listing(iso3: str, year: int, resolution: str) -> Dict[str, str]:
    """Return ``{filename: url}`` for every real ``age_structures`` file for ``iso3``/``year``."""
    subset = f"G2_CN_Age_R25A_{resolution}"
    url = f"https://hub.worldpop.org/rest/data/age_structures/{subset}?iso3={iso3}"
    r = _requests_get(url)
    r.raise_for_status()
    data = r.json()["data"]
    row = next((d for d in data if str(d.get("popyear")) == str(year)), None)
    if row is None:
        raise ValueError(
            f"No WorldPop age_structures dataset available for {iso3} in {year} "
            f"(resolution={resolution!r})."
        )
    return {os.path.basename(u): u for u in _row_files(row)}


def _weighted_sum_rasters(
    sources: List[Tuple[str, float]], out_path: str, overwrite: bool, block_size: int = 2048
) -> str:
    """Write ``out_path`` = elementwise weighted sum of the rasters in ``sources``.

    A pixel is nodata in the output only if it is nodata in *every* input
    (WorldPop's nodata marks unsettled land -- if any age/sex band has a
    real value there, treat the missing bands as 0 rather than propagating
    nodata, since "no under-18 residents counted" is a real, valid 0, not
    missing data).

    Reads and writes ``block_size`` square windows, bounding memory by
    ``O(block_size^2 * len(sources))``: national age rasters do not fit whole.
    """
    if os.path.isfile(out_path) and not overwrite:
        return out_path

    # All sources are expected to share the same grid (same country/year/
    # resolution age-structure files from WorldPop) -- open the first to
    # get the profile/shape and windowing plan.
    with rasterio.open(sources[0][0]) as first_src:
        profile = first_src.profile
        height, width = first_src.height, first_src.width

    nodata_value = profile.get("nodata")
    if nodata_value is None:
        nodata_value = -99999.0

    profile.update(dtype="float32", count=1, nodata=nodata_value)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    tmp_path = out_path + ".part"

    src_handles = [rasterio.open(path) for path, _ in sources]
    weights = [weight for _, weight in sources]
    try:
        with rasterio.open(tmp_path, "w", **profile) as dst:
            for row_off in range(0, height, block_size):
                win_height = min(block_size, height - row_off)
                for col_off in range(0, width, block_size):
                    win_width = min(block_size, width - col_off)
                    window = rasterio.windows.Window(col_off, row_off, win_width, win_height)

                    accum = np.zeros((win_height, win_width), dtype="float64")
                    all_nodata_mask = np.ones((win_height, win_width), dtype=bool)
                    for src, weight in zip(src_handles, weights):
                        arr = src.read(1, window=window, masked=True)
                        filled = np.ma.filled(arr, 0.0).astype("float64")
                        accum += filled * weight
                        all_nodata_mask &= np.ma.getmaskarray(arr)

                    result = np.where(all_nodata_mask, nodata_value, accum).astype("float32")
                    dst.write(result, 1, window=window)
    finally:
        for src in src_handles:
            src.close()

    os.replace(tmp_path, out_path)
    return out_path


def _download_and_extract_7z(url: str, folder: str, overwrite: bool, prefer_substring: str) -> str:
    """Download ``url`` (a ``.7z`` archive) and extract the ``.tif`` whose name contains ``prefer_substring``.

    Mirrors :func:`_download_and_unzip`'s "handle the archive format for the
    caller" contract, but for WorldPop's ``births``/``pregnancies`` products,
    which ship as ``.7z`` (not ``.zip``) archives
    (``Israel_1km_Births.7z`` contains ``ISR_births_pp_v1_2015.tif`` plus
    ``.tfw``/``.aux.xml``/``.ovr``/``.xml`` sidecars and a ``README.txt``, not
    just the ``.tif`` alone, so a substring match -- not "the only .tif" --
    is required same as the zip path's ``prefer_substring``).
    """
    fname = os.path.basename(url)
    dest_path = os.path.join(folder, fname)
    _download_to(url, dest_path, overwrite)

    extract_dir = os.path.splitext(dest_path)[0]
    marker = os.path.join(extract_dir, ".extracted")
    if overwrite or not os.path.exists(marker):
        os.makedirs(extract_dir, exist_ok=True)
        with py7zr.SevenZipFile(dest_path, mode="r") as archive:
            archive.extractall(extract_dir)
        open(marker, "w").close()

    tifs = [f for f in os.listdir(extract_dir) if f.lower().endswith(".tif") and prefer_substring in f]
    if len(tifs) != 1:
        all_tifs = [f for f in os.listdir(extract_dir) if f.lower().endswith(".tif")]
        raise ValueError(
            f"7z {dest_path} extracted to {all_tifs}, expected exactly one .tif containing "
            f"'{prefer_substring}', found {tifs}."
        )
    return os.path.join(extract_dir, tifs[0])


def _fetch_single_country_dataset_row(alias: str, subset: str, iso3: str, year: Optional[int] = None) -> Dict:
    """Return the (only, or year-matched) real WorldPop REST row for ``alias``/``subset``/``iso3``.

    Shared by the ``births``/``pregnancies`` (year-less, single row per
    country) and ``dug`` (real per-year rows, ``popyear`` populated) REST
    families -- both queried the same way as ``pop``/``age_structures``
, just with different row-selection rules.
    """
    url = f"https://hub.worldpop.org/rest/data/{alias}/{subset}?iso3={iso3}"
    r = _requests_get(url)
    r.raise_for_status()
    data = r.json()["data"]
    if not data:
        raise ValueError(
            f"WorldPop has no '{alias}/{subset}' dataset for country {iso3} -- this product does not "
            "cover every country (confirmed live: e.g. ESP/USA/DEU have none for 'births'/'pregnancies')."
        )
    if year is None:
        # `births`/`pregnancies` return >1 row for some countries -- e.g.
        # China (`CHN`) has both a 2014 "China 100m Births" row marked
        # `archive: "Y"` (superseded) and a 2018 "China 1km Births" row
        # marked `archive: "N"` (current)-25. Drop
        # archived rows before requiring a single unambiguous match.
        current = [d for d in data if d.get("archive") != "Y"] or data
        if len(current) != 1:
            raise ValueError(
                f"Expected exactly one current (non-archived) '{alias}/{subset}' row for {iso3}, "
                f"got {len(current)}."
            )
        return current[0]
    row = next((d for d in data if str(d.get("popyear")) == str(year)), None)
    if row is None:
        raise ValueError(f"No WorldPop '{alias}/{subset}' dataset available for {iso3} in {year}.")
    return row


def _derive_urban_population(
    pop_path: str, dug_l1_path: str, out_path: str, overwrite: bool, block_size: int = 2048
) -> str:
    """``out`` = ``pop_path``'s population, kept only where ``dug_l1_path`` classifies the pixel as urban.

    "Urban" means GHS-DUG Level-1 class 2 (urban cluster) or 3 (urban
    centre) -- see the module docstring's
    breakdown of Israel's real L1 grid. ``dug_l1_path`` ships at 1km
    resolution in ESRI:54009 (Mollweide); it is reprojected/resampled
    nearest-neighbour (a class code has no meaningful interpolation) onto
    ``pop_path``'s own grid on the fly via a ``WarpedVRT``, windowed the
    same way as :func:`_weighted_sum_rasters` so a whole-country pair
    (e.g. China, for Shanghai) never needs full arrays in memory at once.
    """
    if os.path.isfile(out_path) and not overwrite:
        return out_path

    with rasterio.open(pop_path) as pop_src:
        profile = pop_src.profile
        height, width = pop_src.height, pop_src.width
        pop_nodata = pop_src.nodata if pop_src.nodata is not None else -99999.0

        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        tmp_path = out_path + ".part"
        profile.update(dtype="float32", count=1, nodata=pop_nodata)

        with rasterio.open(dug_l1_path) as dug_src, rasterio.vrt.WarpedVRT(
            dug_src,
            crs=pop_src.crs,
            transform=pop_src.transform,
            width=width,
            height=height,
            resampling=rasterio.warp.Resampling.nearest,
        ) as dug_vrt, rasterio.open(tmp_path, "w", **profile) as dst:
            for row_off in range(0, height, block_size):
                win_height = min(block_size, height - row_off)
                for col_off in range(0, width, block_size):
                    win_width = min(block_size, width - col_off)
                    window = rasterio.windows.Window(col_off, row_off, win_width, win_height)

                    pop_arr = pop_src.read(1, window=window, masked=True)
                    pop_filled = np.ma.filled(pop_arr, 0.0).astype("float64")
                    dug_arr = dug_vrt.read(1, window=window)
                    is_urban = np.isin(dug_arr, (2, 3))

                    result = np.where(is_urban, pop_filled, 0.0).astype("float32")
                    result = np.where(np.ma.getmaskarray(pop_arr), pop_nodata, result)
                    dst.write(result, 1, window=window)

    os.replace(tmp_path, out_path)
    return out_path


class _AgeFiles:
    """The age-structure rasters of one country/year, listed on first use and clipped to the AOI."""

    def __init__(self, aoi: gpd.GeoDataFrame, iso3: str, year: int, resolution: str, folder: str, raw_folder: str, overwrite: bool) -> None:
        self.aoi, self.iso3, self.year, self.resolution = aoi, iso3, year, resolution
        self.folder, self.raw_folder, self.overwrite = folder, raw_folder, overwrite
        self.listing: Dict[str, str] = {}

    def _fill_listing(self) -> None:
        if self.listing:
            return
        iso3, year, resolution = self.iso3, self.year, self.resolution
        try:
            self.listing.update(_fetch_age_structure_listing(iso3, year, resolution))
        except requests.RequestException:
            # Hub unreachable (it resets connections now and then): use the files already downloaded.
            local_dir = os.path.join(self.raw_folder, "raw_age_structures", iso3, str(year), resolution)
            if not os.path.isdir(local_dir):
                raise
            self.listing.update({f: "" for f in os.listdir(local_dir) if f.endswith(".tif")})
            warnings.warn(f"WorldPop hub unreachable: using the {len(self.listing)} cached age-structure files in {local_dir}.", UserWarning)

    def local(self, fname: str) -> str:
        """Path of the clipped copy of a listed file, downloading it if needed."""
        self._fill_listing()
        parts = (self.iso3, str(self.year), self.resolution)
        raw_dir = os.path.join(self.raw_folder, "raw_age_structures", *parts)
        full_path = _download_to(self.listing[fname], os.path.join(raw_dir, fname), self.overwrite)
        clipped_dir = os.path.join(self.folder, "clipped_age_structures", *parts)
        return _clip_to_aoi(full_path, self.aoi, os.path.join(clipped_dir, fname), self.overwrite)

    def matching(self, predicate: Callable[[str], bool]) -> str:
        """First listed file name satisfying ``predicate``."""
        self._fill_listing()
        return next(f for f in self.listing if predicate(f))

    def age_bin(self, bin_: object) -> str:
        """Clipped raster of one age bin (both sexes)."""
        return self.local(self.matching(lambda f: f"_t_{bin_}_" in f))


def _out_path(ages: _AgeFiles, name: str) -> str:
    """Derived raster path ``<iso3>_<name>_<year>_<resolution>.tif``."""
    return os.path.join(ages.folder, f"{ages.iso3.lower()}_{name}_{ages.year}_{ages.resolution}.tif")


def _age_group_layer(ages: _AgeFiles, feature: str, date: Union[date, datetime, int]) -> str:
    """Male, female, over-65, under-18 or adult population raster."""
    overwrite = ages.overwrite
    if feature == "malePopulation":
        return ages.local(ages.matching(lambda f: "_T_M_" in f))
    if feature == "femalePopulation":
        return ages.local(ages.matching(lambda f: "_T_F_" in f))
    if feature == "over65Population":
        paths = [(ages.age_bin(bin_), 1.0) for bin_ in _OVER65_BINS]
        return _weighted_sum_rasters(paths, _out_path(ages, "over65"), overwrite)
    if feature == "under18Population":
        paths = [(ages.age_bin(bin_), weight) for bin_, weight in _UNDER18_BIN_WEIGHT.items()]
        return _weighted_sum_rasters(paths, _out_path(ages, "under18"), overwrite)

    under18_path = download_worldpop_layer(
        ages.aoi, date, "under18Population", folder=ages.folder, overwrite=overwrite, resolution=ages.resolution
    )
    total_paths = [(ages.age_bin(bin_), 1.0) for bin_ in _AGE_BIN_LOWER_BOUND]
    total_path = _out_path(ages, "total_from_age")
    _weighted_sum_rasters(total_paths, total_path, overwrite)
    return _weighted_sum_rasters([(total_path, 1.0), (under18_path, -1.0)], _out_path(ages, "adult"), overwrite)


def _births_or_pregnancies(feature: str, iso3: str, year: int, folder: str, raw_folder: str, overwrite: bool) -> str:
    """The 2015 births or pregnancies raster (the only year published), warning otherwise."""
    if year != 2015:
        warnings.warn(
            f"WorldPop '{feature}' is a 2015-only dataset -- returning the real 2015 raster even "
            f"though year={year} was requested (see download_worldpop_layer's docstring).",
            UserWarning,
            stacklevel=2,
        )
    if feature == "births":
        row = _fetch_single_country_dataset_row("births", "bic", iso3)
        births_dir = os.path.join(folder, "raw_births", iso3)
        return _download_and_extract_7z(_row_files(row)[0], births_dir, overwrite, prefer_substring="_births_")
    row = _fetch_single_country_dataset_row("pregnancies", "individual_countries", iso3)
    preg_dir = os.path.join(raw_folder, "raw_pregnancies", iso3)
    return _download_and_extract_7z(_row_files(row)[0], preg_dir, overwrite, prefer_substring="_pregs_")


def _urban_population(
    aoi: gpd.GeoDataFrame, date: Union[date, datetime, int], iso3: str, year: int, folder: str, raw_folder: str,
    resolution: str, overwrite: bool,
) -> str:
    """Population raster restricted to the DUG urban classes."""
    cached_out = os.path.join(folder, f"{iso3.lower()}_urban_population_{year}_{resolution}.tif")
    if os.path.exists(cached_out) and not overwrite:   # derived earlier: reuse (also when the WorldPop hub is unreachable)
        return cached_out
    dug_row = _fetch_single_country_dataset_row("dug", "dug_g2_v1", iso3, year=year)
    l1_url = next((f for f in _row_files(dug_row) if "_GRID_L1_" in f), None)
    if l1_url is None:
        raise ValueError(f"WorldPop 'dug' row for {iso3}/{year} has no '_GRID_L1_' file: {_row_files(dug_row)}")
    dug_dir = os.path.join(raw_folder, "raw_dug", iso3, str(year))
    dug_l1_full = _download_to(l1_url, os.path.join(dug_dir, os.path.basename(l1_url)), overwrite)
    dug_clipped_dir = os.path.join(folder, "clipped_dug", iso3, str(year))
    dug_l1_path = _clip_to_aoi(
        dug_l1_full, aoi, os.path.join(dug_clipped_dir, os.path.basename(l1_url)), overwrite
    )

    pop_path = download_worldpop_population(
        aoi, date, folder=folder, overwrite=overwrite, resolution=resolution, dataset="pop"
    )
    out_path = os.path.join(folder, f"{iso3.lower()}_urban_population_{year}_{resolution}.tif")
    return _derive_urban_population(pop_path, dug_l1_path, out_path, overwrite)


def download_worldpop_layer(
    aoi: gpd.GeoDataFrame,
    date: Union[date, datetime, int],
    feature: str,
    folder: Optional[str] = None,
    overwrite: bool = False,
    resolution: str = "100m",
    raw_folder: Optional[str] = None,
) -> str:
    """Download or derive one global-schema WorldPop raster for an AOI and year.

    Args:
        aoi: Area with a CRS; its centroid gives the country.
        date: Date or year (2015-2030).
        feature: One of :data:`GLOBAL_SCHEMA_FEATURES`; births and pregnancies exist only for
            2015 and some countries.
        folder: Output folder of clipped and derived rasters; default the shared ``worldpop`` cache.
        overwrite: Download and derive again.
        resolution: ``"100m"`` or ``"1km"``.
        raw_folder: Folder of the country-wide downloads; default ``folder``.

    Returns:
        Path of a single-band GeoTIFF.

    Raises:
        ValueError: Unknown feature, or no dataset for the country or year.
    """
    if feature not in GLOBAL_SCHEMA_FEATURES:
        raise ValueError(f"Unknown feature '{feature}' -- must be one of {GLOBAL_SCHEMA_FEATURES}")

    if folder is None:
        from pycensus.cache import get_worldpop_dir as _gcd

        folder = str(_gcd())
    elif folder == "":
        folder = os.getcwd()
    os.makedirs(folder, exist_ok=True)
    raw_folder = raw_folder or folder

    if feature == "population":
        return download_worldpop_population(
            aoi, date, folder=raw_folder, overwrite=overwrite, resolution=resolution, dataset="pop"
        )

    iso3 = _resolve_iso3(aoi)
    year = _resolve_year(date)

    if feature in ("births", "pregnancies"):
        return _births_or_pregnancies(feature, iso3, year, folder, raw_folder, overwrite)
    if feature == "urbanPopulation":
        return _urban_population(aoi, date, iso3, year, folder, raw_folder, resolution, overwrite)
    if feature in ("malePopulation", "femalePopulation", "over65Population", "under18Population", "adultPopulation"):
        ages = _AgeFiles(aoi, iso3, year, resolution, folder, raw_folder, overwrite)
        return _age_group_layer(ages, feature, date)

    raise AssertionError(f"unreachable: feature={feature!r}")


__all__ = [
    "GLOBAL_SCHEMA_FEATURES",
    "get_country_region",
    "download_worldpop_population",
    "download_worldpop_layer",
]
