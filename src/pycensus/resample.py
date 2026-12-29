"""The resampling procedure of docs/COLUMN_NAMES.md section 7, read from the schemas.

    from pycensus import resample
    resample.is_count("acs5_population")            # True: a count of things that add up -> split over cells by a weight
    resample.weight_of("acs5_population")           # "built_area" | "area" | a column name
    resample.is_derived("transit_share")            # True: recomputed from the resampled counts, never resampled itself
    df = resample.recompute_derived(df)             # numerator / universe of every derived column whose parts are present
    out = resample.aggregate(table, by="district")  # one row per group, each column by its kind

Every column of every schema says what it is (``kind``), which weight splits it (``resampling_weight``: ``built_area`` or ``area``
by topic) and, when it is derived by the package, the columns it comes from (``derived_from``, ``relative_to``). Names are found with or without
the source prefix. A column no schema knows returns ``None`` and the caller falls back to its own rule.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import polars as pl

from pycensus.schema_types import CATEGORIES as CENSUS_CATEGORIES
from pygeofeatures import buildings

PKG = Path(__file__).resolve().parent
#: categorical columns without a census schema entry, and those of buildings
CATEGORIES = {**CENSUS_CATEGORIES, **{f["name"]: f["categories"] for f in buildings.GLOBAL_SCHEMA["fields"] if f.get("categories")}}


def _features(j) -> list:
    if isinstance(j, dict) and isinstance(j.get("features"), list):
        return j["features"]
    if isinstance(j, dict) and isinstance(j.get("columns"), dict) and j.get("level") != "group":
        return [c for c in j["columns"].values() if isinstance(c, dict)]
    return [c for c in j if isinstance(c, dict)] if isinstance(j, list) else []


@lru_cache(maxsize=1)
def index() -> dict:
    """``{column name: {"kind", "weight", "relative_to", "derived_from", "categories"}}`` for the prefixed and the bare name of every schema column (a conflict keeps the first)."""
    out: dict = {}
    for f in sorted(PKG.rglob("schema.json")):
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        src = j.get("source") if isinstance(j, dict) else None
        for c in _features(j):
            name = c.get("feature_name") or c.get("name")
            if not name or "count" not in c and "resampling_weight" not in c:
                continue
            if "kind" not in c:
                continue
            # a schema without ``count`` says nothing about additivity: the caller keeps its own rule
            rec = {"kind": c["kind"], "count_known": "count" in c, "weight": c.get("resampling_weight"), "relative_to": c.get("relative_to"),
                   "derived_from": c.get("derived_from"), "categories": c.get("categories")}
            for key in ((f"{src}_{name}",) if src else ()) + (name,):
                out.setdefault(key, rec)
    return out


def _find(col: str) -> Optional[dict]:
    ix = index()
    if col in ix:
        return ix[col]
    parts = col.split("_", 1)
    return ix.get(parts[1]) if len(parts) == 2 and parts[1] in ix else None


def is_count(col: str, default: Optional[bool] = None) -> Optional[bool]:
    """Whether the schema calls ``col`` a count; ``default`` when no schema knows it."""
    r = _find(col)
    return default if r is None or not r["count_known"] else r["kind"] == "count"


def kind_of(col: str, default: Optional[str] = None) -> Optional[str]:
    """``count``, ``numeric``, ``share``, ``ratio``, ``categorical`` or ``text``; ``default`` when no schema knows ``col``."""
    r = _find(col)
    return default if r is None else r["kind"]


def weight_of(col: str, default: str = "built_area") -> str:
    """Weight that splits ``col`` over finer units: ``built_area``, ``area`` or the name of a weight column."""
    r = _find(col)
    return (r["weight"] if r and r["weight"] else default)


def is_derived(col: str) -> bool:
    """Whether the package computes ``col`` from other columns (it is recomputed after resampling)."""
    r = _find(col)
    return bool(r and r["derived_from"])


def recompute_derived(df: pd.DataFrame, columns: Optional[list] = None) -> pd.DataFrame:
    """Recompute every derived column whose ``derived_from[0]`` (numerator) and ``relative_to`` (universe) are in ``df``: numerator / universe.

    Args:
        df: Table of resampled columns (counts first).
        columns: Only these derived columns (default: every column of ``df`` the schemas call derived).
    """
    out = df.copy()
    for col in columns or [c for c in out.columns if is_derived(c)]:
        r = _find(col)
        if not r or not r["derived_from"] or not r["relative_to"]:
            continue
        pref = col[: len(col) - len(col.split("_", 1)[-1])] if col not in index() and "_" in col else ""
        num, den = pref + r["derived_from"][0], pref + r["relative_to"]
        if num in out.columns and den in out.columns:
            d = pd.to_numeric(out[den], errors="coerce").to_numpy(float)
            out[col] = np.where(d > 0, pd.to_numeric(out[num], errors="coerce").to_numpy(float) / np.where(d > 0, d, 1.0), np.nan)
    return out


def _prefixed(col: str, other: str, columns: list) -> Optional[str]:
    """``other`` as named in the table: with the source prefix of ``col``, else bare."""
    prefix = col.split("_", 1)[0] + "_" if col not in index() and "_" in col else ""
    return next((c for c in (prefix + other, other) if c in columns), None)


def _mean(col: str, weight: Optional[str]) -> pl.Expr:
    """Mean of ``col``, weighted by ``weight`` when given; null without values."""
    value = pl.col(col).cast(pl.Float64).fill_nan(None)
    if weight is None:
        return value.mean()
    w = pl.when(value.is_not_null()).then(pl.col(weight).cast(pl.Float64).fill_nan(None))
    return pl.when(w.sum() > 0).then((value * w).sum() / w.sum())


def _total(col: str) -> pl.Expr:
    """Sum of ``col``; null without values, never 0 for them."""
    value = pl.col(col).cast(pl.Float64).fill_nan(None)
    return pl.when(value.count() > 0).then(value.sum())


def _column_exprs(col: str, table: pl.DataFrame) -> list[pl.Expr]:
    """Aggregations of one column by its kind."""
    r = _find(col) or ({"kind": "categorical", "categories": CATEGORIES[col]} if col in CATEGORIES else {})
    kind = r.get("kind") or ("numeric" if table[col].dtype.is_numeric() else "text")
    universe = _prefixed(col, r["relative_to"], table.columns) if r.get("relative_to") else None
    weight = r.get("weight") if r.get("weight") in table.columns else None
    if kind == "count":
        return [_total(col).alias(col)]
    if kind == "share":
        parts = r.get("derived_from")
        num = _prefixed(col, parts[0], table.columns) if parts else None
        if num and universe:
            return [pl.when(_total(universe) > 0).then(_total(num) / _total(universe)).alias(col)]
        return [_mean(col, universe or weight).alias(col)]
    if kind in ("numeric", "ratio"):
        return [_mean(col, weight).alias(col)]
    if kind == "categorical":
        value = pl.col(col).cast(pl.String)
        classes = list(r.get("categories") or table[col].cast(pl.String).drop_nulls().unique().sort())
        w = pl.col(weight).cast(pl.Float64) if weight else pl.lit(1.0)
        known = w.filter(value.is_not_null()).sum()
        shares = [pl.when(known > 0).then(w.filter(value == k).sum() / known).alias(f"{col}_{k}_share") for k in classes]
        # the class with the largest weight; ties go to the first class listed
        best = pl.concat_list([w.filter(value == k).sum() for k in classes]).list.arg_max()
        major = pl.when(known > 0).then(best.replace_strict(list(range(len(classes))), classes, default=None, return_dtype=pl.String))
        return [major.alias(col), *shares]
    return []


def aggregate(table: pl.DataFrame, by: str, columns: Optional[list] = None) -> pl.DataFrame:
    """One row per group of units, each column combined by its ``kind``.

    Args:
        table: Units with the group column ``by``; weight and universe columns are used when present.
        by: Column naming the group.
        columns: Columns to combine (default: all but ``by``; text columns are dropped).

    Returns:
        Counts summed; shares recomputed from count and universe, else mean weighted by the universe or the weight column;
        numeric and ratio columns averaged with the weight column (unweighted without it); categorical columns give the
        majority class and ``<column>_<class>_share``.
    """
    exprs = [e for c in columns or [c for c in table.columns if c != by] for e in _column_exprs(c, table)]
    return table.group_by(by, maintain_order=True).agg(exprs)
