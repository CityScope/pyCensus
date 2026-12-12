"""Global names of columns, from the schemas (``census/global_schema.json`` is the top mapping schema: ``docs/COLUMN_NAMES.md`` section 1).

Every global feature lists in ``children`` the topic (``"economy/poverty"``) and the common name it has there; the topic schemas map the common name down through the
regions and the countries to the columns of the sources, so the global name of a source column is found by walking that chain. A global feature can also carry
``latest_patterns`` (regexes of the period-carrying columns whose latest period is the global column, ``elec_national_left_share``) and ``originals`` (a source prefix
and the twin column that keeps the original meaning of a column the global name stands for).

`add_global_names(df)` adds, for every source column present that maps to a global name, the global-named column (the value repeated) unless it already exists. A column
whose name already equals the global name is NOT handled here (the pipelines rename it to the bare global name, so there is only one column).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict

_ROOT = Path(__file__).resolve().parent
_GLOBAL = _ROOT / "census" / "global_schema.json"


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _walk(folder: Path, name: str, out: Dict[str, str], glob: str) -> None:
    """Follow the common ``name`` of the mapping schema in ``folder`` down to the source columns; add ``{source}_{column}: glob`` for each."""
    f = folder / "schema.json"
    if not f.is_file():
        return
    entry = (_read(f).get("columns") or {}).get(name)
    for key, child in ((entry or {}).get("children") or {}).items():
        nxt = folder / key
        nf = nxt / "schema.json"
        if not nf.is_file():
            continue
        j = _read(nf)
        if isinstance(j, dict) and "source" in j:
            if "{" not in child:
                out.setdefault(f"{j['source']}_{child}", glob)
        else:
            _walk(nxt, child, out, glob)


@lru_cache(maxsize=1)
def equivalents() -> Dict[str, str]:
    """`{source column (prefixed): global feature name}` for every column the schemas map to a global name."""
    out: Dict[str, str] = {}
    for feat in _read(_GLOBAL):
        for topic, common in (feat.get("children") or {}).items():
            _walk(_ROOT / topic, common, out, feat["feature_name"])
    return out


@lru_cache(maxsize=1)
def originals() -> Dict[str, str]:
    """`{global-named column: twin that keeps the source column's original meaning}`, e.g. ``moi_ethnoculturalMinority`` -> ``moi_indigenousPopulation``."""
    out: Dict[str, str] = {}
    for feat in _read(_GLOBAL):
        for source, twin in (feat.get("originals") or {}).items():
            out[f"{source}_{feat['feature_name']}"] = f"{source}_{twin}"
    return out


@lru_cache(maxsize=1)
def _latest_patterns() -> Dict[str, list]:
    return {f["feature_name"]: f["latest_patterns"] for f in _read(_GLOBAL) if f.get("latest_patterns")}


def latest_equivalents(columns) -> Dict[str, str]:
    """`{global feature: local column}` for the period-carrying columns (latest election per scope, latest-period housing columns).

    Patterns come from the ``latest_patterns`` of the global schema: ordered regexes per global name; the first regex with matches wins and the
    latest period among its matches is chosen (an un-suffixed column = current period).

    Args:
        columns: Column names.
    """
    from pycensus.latest_columns import parse_period

    pats = _latest_patterns()
    cols = [c for c in columns if isinstance(c, str)]
    out: Dict[str, str] = {}
    for glob, regexes in pats.items():
        for rx in regexes:
            cre = re.compile(r"(?:[A-Za-z0-9]+_)?(?:%s)" % rx)
            hits = [c for c in cols if cre.fullmatch(c)]
            if hits:
                def period(c):
                    per = parse_period(c)[1]
                    return ((10 ** 6,) if per is None else per, c)
                out[glob] = max(hits, key=period)
                break
    return out


def add_global_names(df):
    """`df` (pandas / geopandas) with the global-named twin of every equivalent local column present (values copied), plus the
    period-free global names (`elec_national_left_share`, `rent_per_m2_mean`, ...) of the LATEST period of each local family.

    Args:
        df: Table.

    Returns:
        The same table.
    """
    for local, glob in equivalents().items():
        if local in df.columns and glob not in df.columns:
            df[glob] = df[local]
    for col, twin in originals().items():
        if col in df.columns and twin not in df.columns:
            df[twin] = df[col]
    for glob, local in latest_equivalents(df.columns).items():
        if glob not in df.columns:
            df[glob] = df[local]
    from pycensus.derived_columns import add_derived_columns
    from pycensus.year_built import add_year_built_shares

    add_derived_columns(df)   # under18/over65/university/basic-education/foreign-born shares, density, jobs, mobility
    return add_year_built_shares(df)   # dwellings_built_before_1945_share ... from the source's own construction-period bands
