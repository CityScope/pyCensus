"""The resampling procedure of docs/COLUMN_NAMES.md section 7, read from the schemas.

    from pycensus import resample
    resample.is_count("acs5_population")            # True: a count of things that add up -> split over cells by a weight
    resample.weight_of("acs5_population")           # "built_area" | "area" | a column name
    resample.is_derived("transit_share")            # True: recomputed from the resampled counts, never resampled itself
    df = resample.recompute_derived(df)             # numerator / universe of every derived column whose parts are present

Every column of every schema says whether it is a count (``count``), which weight splits it (``resampling_weight``: ``built_area`` or ``area``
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

PKG = Path(__file__).resolve().parent


def _features(j) -> list:
    if isinstance(j, dict) and isinstance(j.get("features"), list):
        return j["features"]
    if isinstance(j, dict) and isinstance(j.get("columns"), dict) and j.get("level") != "group":
        return [c for c in j["columns"].values() if isinstance(c, dict)]
    return [c for c in j if isinstance(c, dict)] if isinstance(j, list) else []


@lru_cache(maxsize=1)
def index() -> dict:
    """``{column name: {"count", "weight", "relative_to", "derived_from"}}`` for the prefixed and the bare name of every schema column (a conflict keeps the first)."""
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
            rec = {"count": c.get("count"), "weight": c.get("resampling_weight"), "relative_to": c.get("relative_to"), "derived_from": c.get("derived_from")}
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
    return default if r is None or r["count"] is None else bool(r["count"])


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
