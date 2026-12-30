"""Make census columns comparable: counts become shares of their own denominator, money and density columns are logged."""
from __future__ import annotations
import json
import re
from pathlib import Path
import numpy as np
import pandas as pd

SCHEMA = Path(__file__).resolve().parents[1] / "census" / "global_schema.json"
LOG_NAME = re.compile(r"(income|Income|rent|Rent|homeValue|earnings|Earnings|density)")
_COUNT_NAME = re.compile(r"(population|households|units|workers|commuters|workplaces|industry|dwellings|education|vacant|snap|veteran|disab|insur|citizen|nativ|english)", re.I)


def _schema() -> dict:
    return {f["feature_name"]: f for f in json.loads(SCHEMA.read_text(encoding="utf-8"))}


def ratio_columns(df: pd.DataFrame, columns: list[str], denominators: dict[str, str] | None = None, default_denominator: str = "population") -> pd.DataFrame:
    """Counts become shares of their denominator; money and density columns become logs.

    Args:
        df: Census table.
        columns: Columns to prepare.
        denominators: Column -> denominator column, overrides the schema.
        default_denominator: Denominator when nothing else is known.

    Returns:
        Table with ``<count>_per`` shares, ``log_<name>`` for strictly positive money / density columns, other columns unchanged; infinities are NaN.

    Example:
        >>> df = pd.DataFrame({"population": [100, 200], "malePopulation": [40, 90], "medianHouseholdIncome": [50e3, 80e3]})
        >>> sorted(ratio_columns(df, ["malePopulation", "medianHouseholdIncome"]).columns)
        ['log_medianHouseholdIncome', 'malePopulation_per']
    """
    sch = _schema(); den_map = denominators or {}; out = {}
    for c in columns:
        f = sch.get(re.sub(r"^(acs5_|dhc_)", "", c), sch.get(c, {}))
        v = pd.to_numeric(df[c], errors="coerce")
        is_count = f.get("type") == "count" or (not f and bool(_COUNT_NAME.search(c)) and not re.search(r"(share|rate|median|mean|per)$", c, re.I))
        if is_count:
            den = den_map.get(c) or f.get("relative_to") or default_denominator
            den = df[den] if den in df.columns else df[default_denominator]
            out[c + "_per"] = v / den.where(den > 0)
        else:
            out[c] = v
    res = pd.DataFrame(out).replace([np.inf, -np.inf], np.nan)
    for c in list(res):
        if LOG_NAME.search(c) and not c.startswith("log_") and not c.endswith("_per") and res[c].min() > 0:
            res["log_" + c] = np.log(res.pop(c))
    return res


def drop_near_duplicates(X: pd.DataFrame, threshold: float = 0.98, sample: int = 60000, seed: int = 0) -> list[str]:
    """Columns to keep for multivariate models: the first of every group with |r| above ``threshold`` (univariate tables keep every column).

    Args:
        X: Variables.
        threshold: |r| above which a column is a duplicate.
        sample: Rows used for the correlations.
        seed: Random seed.

    Returns:
        Kept column names.
    """
    cm = (X.sample(min(sample, len(X)), random_state=seed) if len(X) > sample else X).corr().abs(); keep = []
    for c in X:
        if all(cm.loc[c, k] < threshold for k in keep):
            keep.append(c)
    return keep


def coverage(X: pd.DataFrame, weight: pd.Series) -> pd.Series:
    """Share of the weight (e.g. population) that has a value, per column.

    Args:
        X: Variables.
        weight: Weight per row.

    Returns:
        Series column -> share in [0, 1].
    """
    w = weight.to_numpy(float)
    return pd.Series({c: float((w * X[c].notna().to_numpy()).sum() / w.sum()) for c in X})
