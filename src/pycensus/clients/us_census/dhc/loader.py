"""Loader for the 2020 Decennial Census DHC, returning a common-schema GeoDataFrame.

Technical aspects:
    Mirrors :mod:`pycensus.usa.acs.loader`: reads as much as possible from
    pyCensus' parquet cache (:mod:`pycensus.cache`), fetching only the
    logical columns actually missing via
    :func:`pycensus.usa.api.fetch_variables`, and merges the result back
    into the shared per-level/region cache file. Output columns are
    prefixed ``dhc_``.
"""

from __future__ import annotations

from typing import List, Optional, Union

import geopandas as gpd
import pandas as pd
import polars as pl

from pycensus import cache as cache_store
from pycensus import geometry_levels
from pycensus.api_keys import resolve_api_key
from pycensus.clients.us_census import api, constants, geography, utils
from pycensus.clients.us_census.dhc.schema import NATIVE_LEVELS, SCHEMA
from pycensus.canonical import apply_canonical_names
from pycensus.clients.us_census.regions import only_county, region_units, state_boundaries


def _fetch_missing(
    missing_prefixed: List[str], level: str, state: str, year: int, api_key: Optional[str], county: Optional[str] = None
) -> pd.DataFrame:
    """Fetch and compute just the logical columns in ``missing_prefixed`` (for one county when `county` is given).

    Most columns are a straight sum of one or more raw DHC codes. A few
    (e.g. ``nonwhitePopulation``) have no codes of their own and are
    instead derived as ``computed_from[0] - computed_from[1]`` from two
    other logical columns (:attr:`pycensus.schema.ColumnDef.computed_from`)
    -- those base columns are fetched too even if not directly requested.
    """
    missing_defs = [SCHEMA.columns[SCHEMA.strip_prefix(c)] for c in missing_prefixed]

    direct_defs = [col for col in missing_defs if not col.computed_from]
    computed_defs = [col for col in missing_defs if col.computed_from]

    # Computed columns need their base columns' raw codes too.
    base_names = {name for col in computed_defs for name in col.computed_from}
    base_defs = [SCHEMA.columns[name] for name in base_names]
    all_direct_defs = list({col.name: col for col in [*direct_defs, *base_defs]}.values())

    codes = sorted({c for col in all_direct_defs for c in col.codes})

    raw = api.fetch_variables("dec/dhc", year, level, state, codes, api_key, counties=[county] if county else None)
    exprs = [
        # 2026-11-15: all codes null (a table not published at this level) -> null, not the 0 that sum_horizontal(ignore_nulls=True) gives
        pl.when(pl.all_horizontal([pl.col(c).cast(pl.Float64, strict=False).is_null() for c in col.codes]))
        .then(None)
        .otherwise(
            pl.sum_horizontal(
                [pl.col(c).cast(pl.Float64, strict=False) for c in col.codes],
                ignore_nulls=col.agg != "mean",
            )
        ).alias(SCHEMA.column_label(col.name))
        for col in all_direct_defs
    ]
    logical = raw.with_columns(exprs)

    computed_exprs = [
        (pl.col(SCHEMA.column_label(col.computed_from[0])) - pl.col(SCHEMA.column_label(col.computed_from[1])))
        .alias(SCHEMA.column_label(col.name))
        for col in computed_defs
    ]
    if computed_exprs:
        logical = logical.with_columns(computed_exprs)

    keep = ["GEOID", *[SCHEMA.column_label(c.name) for c in direct_defs], *[SCHEMA.column_label(c.name) for c in computed_defs]]
    return logical.select(keep).to_pandas()


def load(
    aoi: Optional[gpd.GeoDataFrame] = None,
    states: Optional[Union[str, List[str]]] = None,
    level: str = "block",
    year: Union[int, str] = "latest",
    api_key: Optional[str] = None,
    cache_dir: Optional[str] = None,
    cache: bool = True,
    features: Optional[List[str]] = None,
) -> gpd.GeoDataFrame:
    """Load Decennial Census DHC data as a common-schema GeoDataFrame.

    Args:
        aoi: Area of interest. Used to auto-detect ``states`` if not given,
            and to clip the final result.
        states: State name(s)/abbreviation(s)/FIPS code(s) to load. Derived
            from ``aoi`` if omitted (``aoi`` is then required).
        level: Standard geometry level
            (:data:`pycensus.geometry_levels.STANDARD_LEVELS`); ``"dec/dhc"``
            is available down to ``"block"``.
        year: Vintage year, or ``"latest"``.
        api_key: Census API key. Resolved via
            :func:`pycensus.api_keys.resolve_api_key` if not given.
        cache_dir: Root of pyCensus' parquet cache. Defaults to
            :func:`pycensus.cache.default_cache_dir`.
        features: Logical column names to fetch (default: every column of the schema). A subset fetches only those columns' codes, and the region
            cache stores them next to the columns of other requests, so asking for two topics never downloads a column twice.
        cache: If ``False``, bypass the cache entirely -- always fetch
            fresh and don't persist the result.

    Returns:
        GeoDataFrame with ``GEOID``, geometry, and one ``dhc_``-prefixed
        column per logical column in :data:`pycensus.usa.dhc.schema.SCHEMA`.

    Raises:
        ValueError: If neither ``states`` nor ``aoi`` is given.
    """
    level = geometry_levels.resolve_level(level, constants.LEVEL_FALLBACK, country="usa")
    year = constants.LATEST_YEAR["dhc"] if year == "latest" else int(year)
    api_key = resolve_api_key("us_census", "US_CENSUS_API_KEY", api_key)
    geo_year = constants.LATEST_YEAR["geography"]

    if states is None:
        if aoi is None:
            raise ValueError("Either 'states' or 'aoi' is required")
        states = geography.states_in_aoi(aoi, geo_year)
    elif isinstance(states, str):
        states = [states]

    columns = [SCHEMA.column_label(name) for name in SCHEMA.columns if features is None or name in features]

    state_frames = []
    for state in states:
        for code, county in region_units(aoi, state, level, geo_year, cache_dir):   # the counties touching the AOI (a state's own cache file if one exists)
            path = cache_store.region_path(cache_dir, "usa", level, code)
            gdf = cache_store.load_region(
                path,
                id_col="GEOID",
                columns=columns,
                fetch_boundary=lambda state=state, county=county: only_county(state_boundaries(level, state, geo_year), county, state),
                fetch_columns=lambda missing, state=state, county=county: _fetch_missing(missing, level, state, year, api_key, county),
                use_cache=cache,
            )
            state_frames.append(gdf)

    result = gpd.GeoDataFrame(pd.concat(state_frames, ignore_index=True), geometry="geometry", crs=4326)

    if aoi is not None:
        result = result[result.intersects(aoi.to_crs(4326).union_all())].reset_index(drop=True)

    final = apply_canonical_names(result, SCHEMA)
    # Metadata only (per geometry_levels.is_native_level) -- never a
    # column, so it can't be silently overwritten/resampled downstream
    # like a real data column could.
    final.attrs["native_level"] = level in NATIVE_LEVELS
    return final
