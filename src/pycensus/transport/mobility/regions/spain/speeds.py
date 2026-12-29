"""Distance bins, weighted medians and the table "trips, distance and speed by mode and distance bin" shared by the Spanish mobility sources.

    from pycensus.transport.mobility.regions.spain.speeds import summarise
    summarise(df, "mode", "km", "hours", "weight")    # one row per (mode, bin): trips, mean_km, median_hours, median_kmh

The bins are the ones MITMA publishes (0.5-2, 2-5, 5-10, 10-50, >50 km) plus "0-0.5".
"""
from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

EDGES = [0.0, 0.5, 2.0, 5.0, 10.0, 50.0, np.inf]
LABELS = ["0-0.5", "0.5-2", "2-5", "5-10", "10-50", ">50"]


def distance_bin(km: pd.Series) -> pd.Series:
    """Distance bin label of each distance in km (NaN where the distance is missing)."""
    return pd.cut(pd.to_numeric(km, errors="coerce"), EDGES, labels=LABELS, right=False)


def weighted_median(x: np.ndarray, w: np.ndarray) -> float:
    """Median of ``x`` with weights ``w`` (NaN when empty)."""
    x = np.asarray(x, float)
    w = np.asarray(w, float)
    ok = np.isfinite(x) & np.isfinite(w) & (w > 0)
    if not ok.any():
        return float("nan")
    x, w = x[ok], w[ok]
    o = np.argsort(x)
    c = np.cumsum(w[o])
    return float(x[o][np.searchsorted(c, c[-1] / 2)])


def summarise(df: pd.DataFrame, mode: str, km: str, hours: str, weight: Optional[str] = None, max_kmh: float = 400.0, bin_col: Optional[str] = None, min_hours: float = 0.0) -> pd.DataFrame:
    """Trips, mean distance and speed per (mode, distance bin).

    Args:
        df: One row per trip (or per group of trips).
        mode: Column with the mode.
        km: Column with the distance of the trip in km (the bin is taken from it).
        hours: Column with the duration in hours.
        weight: Column with the number of trips each row stands for; None = 1.
        max_kmh: Rows faster than this (data errors) are dropped from the speed.
        min_hours: Rows shorter than this are left out of the speed (durations of very short trips are rounded in some sources).
        bin_col: Column with the distance bin of each row when the source publishes its own (it is then used instead of the bin of ``km``).

    Returns:
        Columns ``mode, bin, rows, trips, mean_km, median_km, median_hours, median_kmh`` (speed = distance over duration of each row, weighted median).
    """
    d = df[[mode, km, hours] + ([weight] if weight else []) + ([bin_col] if bin_col else [])].copy()
    d["w"] = d[weight] if weight else 1.0
    d["bin"] = d[bin_col].astype(str) if bin_col else distance_bin(d[km])
    d["kmh"] = d[km] / d[hours].where(d[hours] > max(min_hours, 0.0))
    rows = []
    for (m, b), g in d[d["bin"].notna() & (d["bin"] != "nan")].groupby([mode, "bin"], observed=True):
        s = g[(g["kmh"] > 0) & (g["kmh"] <= max_kmh)]
        if min_hours > 0 and g.loc[g[hours] > min_hours, "w"].sum() < 0.5 * g["w"].sum():
            s = s.iloc[0:0]   # most durations of the bin are rounded below the limit: no speed rather than one from the few that are not
        rows.append({"mode": m, "bin": str(b), "rows": len(g), "trips": float(g["w"].sum()),
                     "mean_km": float(np.average(g[km], weights=g["w"])) if g["w"].sum() > 0 else float("nan"),
                     "median_km": weighted_median(g[km].to_numpy(), g["w"].to_numpy()), "median_hours": weighted_median(g[hours].to_numpy(), g["w"].to_numpy()), "median_kmh": weighted_median(s["kmh"].to_numpy(), s["w"].to_numpy())})
    out = pd.DataFrame(rows, columns=["mode", "bin", "rows", "trips", "mean_km", "median_km", "median_hours", "median_kmh"])
    out["bin"] = pd.Categorical(out["bin"], LABELS + [b for b in out["bin"].unique() if b not in LABELS], ordered=True)   # a caller's own labels (``all``) stay
    return out.sort_values(["mode", "bin"]).reset_index(drop=True)


SOURCES = ("mitma", "edm2018", "emef", "state_bus")   # prefixes of the Spanish mobility sources (names such as ``mitma_median_km``, like ``worldpop_residents``)


def with_source(df: pd.DataFrame, source: str, keep: tuple = ("mode", "bin", "zone")) -> pd.DataFrame:
    """Name the value columns after their source as a prefix (``median_kmh`` -> ``mitma_median_kmh``); the key columns in ``keep`` stay.

    Two sources can report the same quantity (the trip distance of the Barcelona mobility survey and of the national MITMA study). At the level of a metro area or a
    municipality both are shown, each under its own name; in a comparison at national level only the national source is used (see ``pick_resolution``).

    Args:
        df: Table of one source.
        source: Short source name (``mitma``, ``edm2018``, ``emef`` ...).
        keep: Columns that identify the row and are not renamed.
    """
    return df.rename(columns={c: f"{source}_{c}" for c in df.columns if c not in keep})


def split_source(column: str, sources: tuple = SOURCES) -> tuple:
    """``(source, plain name)`` of a prefixed column; source is "" when it has none of ``sources``."""
    for s in sorted(sources, key=len, reverse=True):
        if column.startswith(s + "_"):
            return s, column[len(s) + 1:]
    return "", column


REGION_OF = {"edm2018": "madrid", "emef": "barcelona"}   # region (subregion folder) of each local source; national and above-country sources have none


def pick_resolution(columns: list, level: str, national: str = "mitma", sources: tuple = SOURCES, above: tuple = (), region_of: Optional[dict] = None) -> dict:
    """``{name shown: column or list of columns}`` out of source-prefixed columns (``source_name``) for a level of comparison.

    Below the national level (metro area, municipality, district, section) every source is shown under its own prefixed name.
    At the national level, for each quantity, the plain name is filled by the first of:

    1. the national source (``national``);
    2. a **combination of local sources** (the value is the list of their columns, one source per region) when they cover **at least two regions**, so that regions can
       be compared; a quantity that exists in only one region is of no interest above the regional level and is left out;
    3. a source above the country (``above``: worldwide, continental).

    The national (or regional) source has **no source in its name** (``population``); every supranational source **keeps the source in its name**
    (``worldpop_population``) and stays next to it, so a comparison can use either column: census population or WorldPop population.

    Args:
        columns: Column names.
        level: ``national``, ``region``, ``metro``, ``municipality`` ...
        national: Source name of the national source.
        sources: Known source prefixes.
        above: Sources above the country, narrowest first (``("eurostat", "worldpop")``): the first one that has the quantity is used.
        region_of: ``{local source: region}``; default ``REGION_OF``.
    """
    if level != "national":
        return {c: c for c in columns}
    regions = REGION_OF if region_of is None else region_of
    base: dict = {}
    for c in columns:
        src, b = split_source(c, sources + tuple(above))
        base.setdefault(b, []).append((src, c))
    out: dict = {}
    for b, items in base.items():
        nat = [c for src, c in items if src == national]
        loc = [(src, c) for src, c in items if src in regions]
        up = [c for a in above for src, c in items if src == a]   # ``above`` is ordered from the narrowest (continental) to the widest (worldwide)
        if nat:
            out[b] = nat[0]
        elif len({regions[src] for src, _ in loc}) >= 2:
            out[b] = [c for _, c in loc]
        elif up:
            out[b] = up[0]
        out.update({c: c for src, c in items if src in above})   # a supranational source always keeps the source in its name, next to the plain name
    return out


def compare_places(columns_a: list, columns_b: list, national: str = "mitma", sources: tuple = SOURCES, above: tuple = (), region_of: Optional[dict] = None, same_region: bool = False) -> dict:
    """``{name shown: (column of place A, column of place B)}`` for a comparison of two selected places, on the **common name** (the topic).

    * **Both places in the same region** (a comparison at local level, below the national level): every source the two places **share** is shown, each under its own
      prefixed name. Donostia against Bilbao: ``eustat_population``, ``ine_population`` and ``worldpop_population``, all three, each with the same source on both sides.
    * **Places of different regions** (national or world level): the plain common name uses the source both have (the national one: ``population`` = ``ine_population`` on
      both sides); every supranational source both have is also shown under its prefixed name (``worldpop_population``). A local source is not shared by places of
      different regions.
    * **No shared source** for a name: each place uses its **own most local source** under the plain name (Madrid ``edm2018_transit_share`` against Barcelona
      ``emef_transit_share``): different surveys, same topic.
    * A name with no source in one of the places is not compared.

    Args:
        columns_a: Source-prefixed columns available for place A.
        columns_b: The same for place B.
        national: Source name of the national source.
        sources: Known source prefixes.
        above: Sources above the country.
        region_of: ``{local source: region}``; default ``REGION_OF``.
        same_region: The two places are in the same region.
    """
    regions = REGION_OF if region_of is None else region_of

    def by_name(cols: list) -> dict:
        out: dict = {}
        for c in cols:
            src, b = split_source(c, sources + tuple(above))
            out.setdefault(b, {})[src] = c
        return out

    def rank(src: str) -> int:
        return 2 if src in regions else 1 if src == national else 0   # local > national > above

    a, b = by_name(columns_a), by_name(columns_b)
    out: dict = {}
    for name in a:
        if name not in b:
            continue
        shared = set(a[name]) & set(b[name])
        if same_region and shared:
            out.update({a[name][src]: (a[name][src], b[name][src]) for src in sorted(shared, key=lambda x: (-rank(x), x))})
            continue
        usable = {src for src in shared if src not in regions}   # places of different regions never share a local source
        if usable:
            best = max(usable, key=lambda x: (rank(x), x))
            out[name] = (a[name][best], b[name][best])
        else:
            ba, bb = max(a[name], key=lambda x: (rank(x), x)), max(b[name], key=lambda x: (rank(x), x))
            out[name] = (a[name][ba], b[name][bb])
        out.update({a[name][src]: (a[name][src], b[name][src]) for src in sorted(shared) if src in above})
    return out
