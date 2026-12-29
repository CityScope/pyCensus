# -*- coding: utf-8 -*-
"""Connecticut's two codings of the same tracts and block groups: the legacy counties (09001..09015, 2020 Census, election and block data) and the planning regions
(09110..09190) the Census API uses for the ACS since the 2022 vintage.

Census tracts and block groups were not redrawn, only renumbered, so the new units are matched to the legacy ones by geometry: each legacy unit takes the new unit that covers
most of it (a new unit that covers none of a legacy unit is not used). ``to_legacy`` renames new GEOIDs to legacy ones so ACS / CVAP tables can be joined to the rest of the
study; units without a legacy counterpart (a handful of water or split units) are dropped.

    from pycensus.geometry.census_units.regions.usa import ct_crosswalk
    ct_crosswalk.new_to_legacy("blockgroup")      # Series: new GEOID -> legacy GEOID
    ct_crosswalk.to_legacy(df, "GEOID", "tract")  # df with GEOID renamed (rows of CT only; other states untouched)
"""
from __future__ import annotations
from typing import Any

from pathlib import Path
from typing import Optional

import pandas as pd
from typing import TypeVar

Frame = TypeVar("Frame", bound=Any)  # pandas or polars frame, returned as given


NEW_YEAR = 2023     # TIGER vintage with the planning regions
OLD_YEAR = 2021     # last TIGER vintage with the legacy counties
_mem: dict = {}


def _cache_file(level: str, cache_dir: Optional[str]) -> Path:
    from pycensus.cache import default_cache_dir

    base = Path(cache_dir) if cache_dir else Path(default_cache_dir()).parent
    d = base / "usa" / "ct_crosswalk"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{level}_{OLD_YEAR}_{NEW_YEAR}.parquet"


def new_to_legacy(level: str = "blockgroup", cache_dir: Optional[str] = None) -> pd.Series:
    """Series new GEOID -> legacy GEOID for ``level`` (``"tract"`` or ``"blockgroup"``) of Connecticut, built once from the TIGER shapes of both vintages and cached.

    Args:
        level: ``"tract"`` or ``"blockgroup"``.
        cache_dir: Cache folder; ``None`` = the pycensus cache.
    """
    key = (level, cache_dir)
    if key in _mem:
        return _mem[key]
    path = _cache_file(level, cache_dir)
    if path.is_file():
        s = pd.read_parquet(path).set_index("new")["legacy"]
    else:
        import geopandas as gpd
        import pygris

        fn = pygris.block_groups if level == "blockgroup" else pygris.tracts
        new = fn(state="09", year=NEW_YEAR, cache=True).to_crs(5070)[["GEOID", "geometry"]]
        old = fn(state="09", year=OLD_YEAR, cache=True).to_crs(5070)[["GEOID", "geometry"]]
        inter = gpd.overlay(old.rename(columns={"GEOID": "legacy"}), new.rename(columns={"GEOID": "new"}), how="intersection", keep_geom_type=True)
        inter["area"] = inter.geometry.area
        oa = old.set_index("GEOID").geometry.area
        best = inter.sort_values("area", ascending=False).drop_duplicates("legacy")
        best = best[best["area"] >= 0.5 * best["legacy"].map(oa)]            # the new unit covers at least half of the legacy one
        best = best.sort_values("area", ascending=False).drop_duplicates("new")  # one legacy unit per new unit (the one it covers most)
        s = best.set_index("new")["legacy"]
        s.rename("legacy").reset_index().to_parquet(path)
    _mem[key] = s
    return s


def to_legacy(df: Frame, col: str = "GEOID", level: str = "blockgroup", cache_dir: Optional[str] = None) -> Frame:
    """Rename the Connecticut rows of ``df[col]`` from planning-region to legacy GEOIDs and drop the Connecticut rows without a legacy unit; other states are untouched.

    Works on pandas and polars frames.

    Args:
        df: Frame with a GEOID column.
        col: Name of the GEOID column.
        level: ``"tract"`` or ``"blockgroup"``.
        cache_dir: Cache folder.
    """
    m = new_to_legacy(level, cache_dir)
    if hasattr(df, "to_pandas") and not isinstance(df, pd.DataFrame):   # polars
        import polars as pl

        ct = pl.col(col).str.starts_with("09") & (pl.col(col).str.slice(2, 3) >= "110")   # planning-region codes only
        lut = pl.DataFrame({col: m.index.to_list(), "_legacy": m.to_list()})
        out = df.join(lut, on=col, how="left")
        out = out.filter(~ct | pl.col("_legacy").is_not_null())
        return out.with_columns(pl.when(ct).then(pl.col("_legacy")).otherwise(pl.col(col)).alias(col)).drop("_legacy")
    g = df[col].astype(str)
    is_ct = g.str.startswith("09") & (g.str.slice(2, 5) >= "110")   # planning-region codes only
    mapped = g.map(m)
    keep = ~is_ct | mapped.notna()
    out = df[keep].copy()
    out[col] = g[keep].where(~is_ct[keep], mapped[keep])
    return out
