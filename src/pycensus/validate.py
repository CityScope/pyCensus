"""Check a table against the typed fields of its schema (``dtype``, ``kind``, ``range``, ``categories``).

    from pycensus import validate
    validate.check(table, "schema.json")    # one row per problem; empty when the table is fine
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, Optional, Union

import polars as pl

COLUMNS = {"column": pl.String, "rule": pl.String, "rows": pl.Int64, "example": pl.String}


def _entries(schema: Union[str, Path, dict, list]) -> list:
    """Column entries, each with ``feature_name``, of a schema in any of its forms."""
    if isinstance(schema, (str, Path)):
        schema = json.loads(Path(schema).read_text(encoding="utf-8"))
    if isinstance(schema, dict) and isinstance(schema.get("columns"), dict):
        return [{"feature_name": k, **v} for k, v in schema["columns"].items() if isinstance(v, dict)]
    if isinstance(schema, dict):
        schema = schema.get("features") or schema.get("fields") or []
    return [f for f in schema if isinstance(f, dict)]


def _table_column(entry: dict, names: Iterable[str], source: Optional[str]) -> Optional[str]:
    """The table column of a schema entry: its name, with or without the source prefix."""
    name = entry.get("feature_name") or entry.get("name")
    for key in (name, f"{source}_{name}" if source else None):
        if key in names:
            return key
    return None


def _violations(values: pl.Series, entry: dict, whole: bool) -> list[tuple[str, pl.Series]]:
    """``(rule, offending values)`` of one column, nulls and NaN already removed."""
    kind, dtype = entry.get("kind"), entry.get("dtype")
    if kind == "categorical" and entry.get("categories"):
        text = values.cast(pl.Int64, strict=False) if values.dtype.is_float() else values
        return [("category", values.filter(~text.cast(pl.String).is_in(list(entry["categories"]))))]
    if dtype in ("str", "bool"):
        good = pl.String if dtype == "str" else pl.Boolean
        return [] if values.dtype in (good, pl.Categorical) else [("dtype", values)]
    if not values.dtype.is_numeric():
        return [("dtype", values)]
    numbers = values.cast(pl.Float64)
    out = []
    if kind == "count":
        out.append(("negative count", values.filter(numbers < 0)))
        if dtype == "int" and whole:
            out.append(("non-integer count", values.filter((numbers - numbers.round()).abs() > 1e-6)))
    elif dtype == "int":
        out.append(("dtype", values.filter((numbers - numbers.round()).abs() > 1e-6)))
    low, high = entry.get("range") or (None, None)
    outside = pl.repeat(False, len(numbers), eager=True)
    if low is not None and kind != "count":
        outside = outside | (numbers < low - 1e-9)
    if high is not None:
        outside = outside | (numbers > high + 1e-9)
    out.append(("share outside range" if kind == "share" else "outside range", values.filter(outside)))
    return out


def check(table: pl.DataFrame, schema: Union[str, Path, dict, list], source: Optional[str] = None, whole_counts: bool = True) -> pl.DataFrame:
    """Problems of a table's columns against a schema.

    Args:
        table: Polars table, or a pandas frame (geometry is ignored). Columns the schema does not name are skipped.
        schema: Path of a ``schema.json``, its parsed content or its list of features.
        source: Source key, to also match ``<source>_<feature_name>``; taken from the schema when None.
        whole_counts: Require integer counts; False for tables resampled to cells.

    Returns:
        One row per problem: ``column``, ``rule``, ``rows`` (how many) and ``example``.
    """
    if not isinstance(table, pl.DataFrame):
        table = pl.from_pandas(table.drop(columns="geometry", errors="ignore"))
    if isinstance(schema, (str, Path)):
        schema = json.loads(Path(schema).read_text(encoding="utf-8"))
    if source is None and isinstance(schema, dict):
        source = schema.get("source")
    found: list[dict] = []
    seen: set = set()
    for entry in _entries(schema):
        column = _table_column(entry, table.columns, source or entry.get("source"))
        if column is None or column in seen or not entry.get("dtype"):
            continue
        seen.add(column)
        values = table[column].drop_nulls()
        if values.dtype.is_float():
            values = values.drop_nans()
        if not len(values):
            continue
        for rule, bad in _violations(values, entry, whole_counts):
            if len(bad):
                found.append({"column": column, "rule": rule, "rows": len(bad), "example": str(bad[0])})
    return pl.DataFrame(found, schema=COLUMNS)
