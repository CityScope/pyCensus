"""Loader for CBS Census 2022 locality-level data, returning a common-schema GeoDataFrame.

Technical aspects:
    Mirrors :mod:`pycensus.mexico.inegi.loader`'s shape: reads as much as
    possible from pyCensus' parquet cache (:mod:`pycensus.cache`), fetching
    only the logical columns actually missing, per region (here: per CBS
    locality). Attribute data comes from a real, live, unauthenticated
    ArcGIS FeatureServer query, boundary data from
    :func:`pycensus.israel.geography.load_boundaries`.

    Both ``locality`` and ``statistical_area`` have a real, verified
    attribute source wired up (see :mod:`pycensus.israel.cbs.schema`'s
    field list -- all fields verified against a live query, e.g.
    SETL_CODE=9000 (Be'er Sheva) -> pop_approx=217580.0 at locality level;
    summing ``pop_approx`` over the 83 statistical areas with
    SEMEL_YISHUV=9000 gives 217,600, matching to rounding). See
    :data:`pycensus.israel.constants.CENSUS_STAT_2022_URL`'s docstring for
    how the statistical-area source was found and verified.
    ``district``/``nation`` requests raise (no CBS attribute table at that
    native granularity is wired up here; aggregate up from ``locality``/
    ``statistical_area`` via :mod:`geohierarchy` instead, which is how
    every other pyCensus source handles resampling across levels).

 and confirmed **not** to exist: any real,
    live-queryable geography finer than ``statistical_area`` with actual
    population/demographic data. Both CBS's own ArcGIS org
    (JcXY3lLZni6BK4El) and the general municipal-GIS org
    (b6zSqPB0TQc3mBgU) that hosts the ``מפקד_2022``/socioeconomic-index
    layers were enumerated (``FeatureServer`` service lists at each org's
    REST root); the only finer-than-statistical_area polygon layer found
    (``שכונות`` / neighborhoods, on b6zSqPB0TQc3mBgU) carries only
    ``shchuna``/``yishuv``/``nyb_name`` codes and names -- no population,
    household, or demographic attribute of any kind. ``statistical_area``
    is therefore this module's real ceiling for finer-than-locality
    geography with actual census data, not an arbitrary stopping point.
    (A ``מדד_חברתי_כלכלי_2021`` -- socioeconomic index -- layer does exist on
    b6zSqPB0TQc3mBgU, but is keyed to 2011-vintage statistical-area codes
    (``STAT11``/``YISHUV_STAT11``), not the 2022 vintage used everywhere
    else in this module, and no verified crosswalk between the two
    vintages was found, so it isn't wired in.)

Source:
    CBS Census 2022 (via CBS's own hosted ArcGIS layers):
    https://services8.arcgis.com/JcXY3lLZni6BK4El/arcgis/rest/services/
    https://services.arcgis.com/b6zSqPB0TQc3mBgU/arcgis/rest/services/
"""

from __future__ import annotations

from typing import List, Optional, Union

import geopandas as gpd
import numpy as np
import pandas as pd

from pycensus import cache as cache_store
from pycensus.levels import resolve as _resolve_level
from pycensus.clients.cbs import arcgis, constants, geography, utils
from pycensus.clients.cbs.cbs.schema import SCHEMA
from pycensus.canonical import apply_canonical_names

IMPLEMENTED_LEVELS = ("locality", "statistical_area")

# Per-level attribute source: the ArcGIS layer URL, the field used to
# select region(s) from it (``where_field``), and the field holding this
# level's GEOID (``id_field``). For ``locality``, ``region`` (a SETL_CODE)
# selects exactly one feature. For ``statistical_area``, ``region`` is
# still a *locality* code (matching geography.load_boundaries's own
# ``statistical_area`` region semantics -- it filters by SEMEL_YISHUV, the
# locality code, and returns every statistical area within it), so one
# query can return many features, one per YISHUV_STAT_2022 within that
# locality.
_ATTRIBUTE_SOURCE = {
    "locality": (constants.CENSUS_SETL_2022_URL, "SETL_CODE", "SETL_CODE"),
    "statistical_area": (constants.CENSUS_STAT_2022_URL, "SEMEL_YISHUV", "YISHUV_STAT_2022"),
}


def _fetch_missing(
    missing_prefixed: List[str],
    region: str,
    level: str = "locality",
) -> pd.DataFrame:
    """Fetch and select just the logical columns in ``missing_prefixed`` for one region.

    Returns one row per feature matched -- exactly one for ``locality``,
    possibly several (one per statistical area) for ``statistical_area``.
    """
    missing_defs = [SCHEMA.columns[SCHEMA.strip_prefix(c)] for c in missing_prefixed]

    url, where_field, id_field = _ATTRIBUTE_SOURCE[level]
    # `out_fields="*"` rather than an explicit field list: some logical
    # columns (e.g. "religionCode") list multiple candidate raw field names
    # because the locality layer and statistical-area layer use different
    # real names for the same concept (`Religion_Code` vs
    # `Religion_Stat_Code`) -- requesting a candidate that doesn't exist on
    # the *other* layer makes ArcGIS reject the whole query with "outFields
    # parameter is invalid" rather than just omitting it. `*` sidesteps that
    # per-layer field-name mismatch entirely; `_fetch_missing` already only
    # reads whichever candidate is actually present in `attrs` below.
    features = arcgis.query_features(
        url,
        where=f"{where_field} = {int(region)}",
        out_fields="*",
        return_geometry=False,
    )

    if not features:
        return pd.DataFrame({"GEOID": [], **{c: [] for c in missing_prefixed}})

    rows = []
    for feature in features:
        attrs = feature["attributes"]
        row = {"GEOID": str(attrs[id_field])}
        for col in missing_defs:
            prefixed = SCHEMA.column_label(col.name)
            raw_col = next((c for c in col.codes if c in attrs), None)
            row[prefixed] = attrs.get(raw_col) if raw_col is not None else None
        rows.append(row)

    return pd.DataFrame(rows)


def _localities_for(aoi: Optional[gpd.GeoDataFrame], localities: Optional[Union[str, List[str]]]) -> List[str]:
    if localities is not None:
        if isinstance(localities, str):
            localities = [localities]
        return [utils.locality_code(loc) for loc in localities]

    if aoi is None:
        raise ValueError("Either 'localities' or 'aoi' is required")

    return geography.localities_in_aoi(aoi)


#: CBS ``hh_MidatDatiyut``: a Hebrew label in the locality layer, a number code in others
RELIGIOSITY = {"1": "Secular", "2": "Traditional", "3": "Religious or very religious", "4": "Haredi", "6": "Other",
               "חילוני": "Secular", "מסורתי": "Traditional", "דתי/דתימאוד": "Religious or very religious", "חרדי": "Haredi", "אחר": "Other"}


def _religiosity(value: object) -> Optional[str]:
    """Category of a religiosity code or label (spaces ignored); None when unknown."""
    if pd.isna(value):
        return None
    if isinstance(value, float):
        value = int(value)
    return RELIGIOSITY.get("".join(str(value).split()))


def _derive_counts(result: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Turn CBS rates, sex ratio and class codes into population counts (the religion code is dropped, religiosity kept as text)."""
    # CBS has no foreign-born count: derived as Foreign_pcnt of the "population" field.
    if "cbs_foreignBornPopulation" in result.columns:
        rate = pd.to_numeric(result.get("cbs_foreignResidentRate"), errors="coerce")
        pop = pd.to_numeric(result.get("cbs_population"), errors="coerce")
        result["cbs_foreignBornPopulation"] = (rate / 100.0 * pop).round()
    # 65+ and male / female residents from the same population (age65_pcnt; sexRatio = males per 100 females) -- exact reconstructions.
    _pop = pd.to_numeric(result.get("cbs_population"), errors="coerce")
    if "cbs_over65Population" in result.columns:
        result["cbs_over65Population"] = (pd.to_numeric(result.get("cbs_populationShare65plus"), errors="coerce") / 100.0 * _pop).round()
    if "cbs_malePopulation" in result.columns or "cbs_femalePopulation" in result.columns:
        _r = pd.to_numeric(result.get("cbs_sexRatio"), errors="coerce")
        result["cbs_malePopulation"] = (_pop * _r / (100.0 + _r)).round()
        result["cbs_femalePopulation"] = (_pop * 100.0 / (100.0 + _r)).round()

    # Religion population columns -- CBS reports religion as a single
    # per-area dominant-religion classification code (1=Jewish, 2=Muslim,
    # 3=Christian, 5=Druze, 6=Other, see
    # "religionCode"'s definition in cbs_schema.json), not a population
    # breakdown. Reconstruct real per-religion population counts the same
    # way foreignBornPopulation is derived above, then drop the raw code
    # column -- a bare 1-6 category is meaningless once resampled/summed,
    # unlike these derived counts.
    if "cbs_religionCode" in result.columns:
        code = pd.to_numeric(result["cbs_religionCode"], errors="coerce")
        pop = pd.to_numeric(result.get("cbs_population"), errors="coerce")
        for col, religion_code in (
            ("cbs_jewishPopulation", 1),
            ("cbs_muslimPopulation", 2),
            ("cbs_christianPopulation", 3),
            ("cbs_druzePopulation", 5),
            ("cbs_otherReligionPopulation", 6),
        ):
            if col in result.columns:
                # 0 where the area's classification is known and different;
                # NaN (not 0) where the classification itself is missing --
                # an unclassified area's religion breakdown is unknown, not
                # zero, so it must not silently zero out downstream sums.
                result[col] = pop.where(code == religion_code, 0.0).where(code.notna(), np.nan)
        result = result.drop(columns=["cbs_religionCode"])

    # Religious-observance population columns, same shape as the religion ones above. The class itself is kept as text.
    if "cbs_religiosityCode" in result.columns:
        kind = result["cbs_religiosityCode"].map(_religiosity)
        result["cbs_religiosityCode"] = kind
        pop = pd.to_numeric(result.get("cbs_population"), errors="coerce")
        for col, label in (
            ("cbs_secularPopulation", "Secular"),
            ("cbs_traditionalReligiosityPopulation", "Traditional"),
            ("cbs_religiousObservantPopulation", "Religious or very religious"),
            ("cbs_haredimPopulation", "Haredi"),
            ("cbs_otherReligiosityPopulation", "Other"),
        ):
            if col in result.columns:
                result[col] = pop.where(kind == label, 0.0).where(kind.notna(), np.nan)
    return result


def load(
    aoi: Optional[gpd.GeoDataFrame] = None,
    localities: Optional[Union[str, List[str]]] = None,
    regions: Optional[Union[str, List[str]]] = None,
    level: str = "locality",
    year: Union[int, str] = "latest",
    api_key: Optional[str] = None,
    cache_dir: Optional[str] = None,
    cache: bool = True,
    data_dir: Optional[str] = None,
) -> gpd.GeoDataFrame:
    """Load CBS 2022 locality or statistical-area data.

    Args:
        aoi: Area of interest; finds the localities and filters the result.
        localities: Locality names or CBS codes.
        regions: Alias of ``localities``.
        level: ``"locality"`` or ``"statistical_area"``.
        year: ``"latest"`` (2022).
        api_key: Unused.
        cache_dir: pyCensus cache root.
        cache: False bypasses the cache.
        data_dir: Unused.

    Returns:
        GeoDataFrame with ``GEOID``, geometry and the data columns under canonical names.

    Raises:
        ValueError: No area given, or an unimplemented level.
    """
    level = _resolve_level(level, "israel")
    if level not in IMPLEMENTED_LEVELS:
        raise ValueError(
            f"CBS attribute data for level '{level}' is not implemented -- only "
            f"{IMPLEMENTED_LEVELS} are wired to a real, verified source. Aggregate up from "
            f"'locality'/'statistical_area' via geohierarchy for district/nation totals. See "
            f"pycensus.israel.cbs.loader module docstring."
        )
    year = constants.LATEST_YEAR.get("census", 2022) if year == "latest" else int(year)

    # Both locality and statistical_area attribute fetches are keyed by
    # *locality* code (see _ATTRIBUTE_SOURCE) -- geography.load_boundaries
    # itself keys a "statistical_area" region by its containing locality's
    # SEMEL_YISHUV, returning every statistical area within it in one call.
    locality_codes = _localities_for(aoi, localities if localities is not None else regions)
    columns = [SCHEMA.column_label(name) for name in SCHEMA.columns]

    region_frames = []
    for region_code in locality_codes:
        path = cache_store.region_path(cache_dir, "israel", level, region_code)

        gdf = cache_store.load_region(
            path,
            id_col="GEOID",
            columns=columns,
            fetch_boundary=lambda region=region_code: geography.load_boundaries(level, region, year),
            fetch_columns=lambda missing, region=region_code: _fetch_missing(missing, region, level),
            use_cache=cache,
        )
        region_frames.append(gdf)

    if not region_frames:
        return apply_canonical_names(
            gpd.GeoDataFrame(
                pd.DataFrame({"GEOID": [], **{c: [] for c in columns}}),
                geometry=gpd.GeoSeries([], crs=4326),
                crs=4326,
            ),
            SCHEMA,
        )

    result = gpd.GeoDataFrame(pd.concat(region_frames, ignore_index=True), geometry="geometry", crs=4326)

    result = _derive_counts(result)

    if aoi is not None:
        result = result[result.intersects(aoi.to_crs(4326).union_all())].reset_index(drop=True)

    return apply_canonical_names(result, SCHEMA)


__all__ = ["load"]
