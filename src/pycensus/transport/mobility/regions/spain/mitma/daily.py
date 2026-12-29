"""MITMA trips per day by distance bin, over all modes (the complete study's trip files without mode, municipalities, 2022-2024).

Public files, no key: ``estudios_completos/por-municipios/viajes-sin-medio-modo/ficheros-diarios/<yyyy-mm>/<yyyymmdd>_Viajes_completa_sin_medio_modo_municipios.csv.gz``
(about 140 MB each, one row per origin-destination municipality pair, period of the day, distance bin and duration bin, with the number of trips and trip-km).

    from pycensus.transport.mobility.regions.spain.mitma import daily
    daily.typical_dates("working")         # for March, June and October 2024 the first published Tuesday-Thursday
    daily.by_distance                    # per distance bin: trips per working day, mean and median distance, median speed

Day types: ``working`` (a published Tuesday-Thursday), ``saturday``, ``sunday``, or any list of dates (the portal publishes 17 sampled days a month); ``tipo_dia`` of the file
(``MT`` typical Tuesday, ``ST`` typical Saturday, ``XE`` special Wednesday ...) is checked and rows of other day types are dropped, so a holiday given as a date is ignored.
Speed: the trip files have only whole-hour duration bins (0-1 h, 1-2 h ...), so the median speed per distance bin comes from the travel-time study
(``travel_times.speed_by_distance``, 2023, median duration of each segment); it is missing under 5 km, where those durations are rounded. Distances = trip-km / trips of the origin zones
(weighted median over the origins); rows whose trip-km per trip fall outside their bin are left out of the distances and kept in the trip counts. Cause:
in the 5-10 km bin 12,766 rows (2.1 % of its trips) carry trip-km = 5,000 x trips: the lower edge of the bin, 5 km, written in metres, alone or averaged with correct
rows of the same origin-destination row (kilometres per trip then between 7 and 5,000); the other bins have a few hundred rows slightly outside their edge (rounding).
"""
from __future__ import annotations
from typing import TYPE_CHECKING

import datetime as dt
import re
from pathlib import Path
from typing import Iterable, Optional

import numpy as np
import pandas as pd

from pycensus.cache import default_cache_dir
from pycensus.clients.ine._http import download
from pycensus.transport.mobility.regions.spain.speeds import LABELS, weighted_median

if TYPE_CHECKING:
    import geopandas as gpd

BASE = "https://movilidad-opendata.mitma.es"
TRIPS = BASE + "/estudios_completos/por-municipios/viajes-sin-medio-modo/ficheros-diarios/{ym}/{ymd}_Viajes_completa_sin_medio_modo_municipios.csv.gz"
DAY_TYPES = {"working": ("LT", "MT", "XT", "JT", "VT"), "saturday": ("ST",), "sunday": ("DT",), "weekend": ("ST", "DT")}
BOUNDS = {"0-0.5": (0.0, 0.5), "0.5-2": (0.5, 2.0), "2-5": (2.0, 5.0), "5-10": (5.0, 10.0), "10-50": (10.0, 50.0), ">50": (50.0, np.inf)}


def available_dates(cache_dir: Optional[str] = None) -> list:
    """Days (``YYYYMMDD``) whose trip file exists: the portal publishes a sample of 17 days a month, 2022-2024 (read from its file list)."""
    from pycensus.transport.mobility.regions.spain.mitma import travel_times

    return sorted(set(re.findall(r"viajes-sin-medio-modo/ficheros-diarios/\d{4}-\d{2}/(\d{8})_Viajes", travel_times.feed(cache_dir))))


WEEKDAYS = {"working": (1, 2, 3), "saturday": (5,), "sunday": (6,)}   # Tuesday-Thursday: the typical working days


def typical_dates(day_type: str = "working", months: Iterable[str] = ("202403", "202406", "202410"), cache_dir: Optional[str] = None) -> list:
    """For each month the first published day of the wanted kind (Tuesday-Thursday for ``working``, a Saturday, a Sunday).

    Args:
        day_type: ``working``, ``saturday`` or ``sunday``.
        months: ``YYYYMM`` months to take a day from (March, June and October 2024 by default: no holidays).
        cache_dir: Cache folder.
    """
    ok = WEEKDAYS["saturday" if day_type == "weekend" else day_type]
    av = available_dates(cache_dir)
    out = []
    for m in months:
        c = [x for x in av if x.startswith(m) and dt.datetime.strptime(x, "%Y%m%d").weekday() in ok]
        if c:
            out.append(c[0])
    return out


def _file(date: str, cache_dir: Optional[str]) -> Path:
    d = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "mitma_tiempos"
    return download(TRIPS.format(ym=f"{date[:4]}-{date[4:6]}", ymd=date), d / f"{date}_Viajes_completa_sin_medio_modo_municipios.csv.gz")


def day_table(date: str, day_types: Optional[Iterable[str]] = None, cache_dir: Optional[str] = None) -> pd.DataFrame:
    """Trips and trip-km of one day per (distance bin, origin municipality zone): ``bin, origin, trips, trip_km, rows`` plus ``km_per_trip`` of the aggregated row.

    Args:
        date: ``YYYYMMDD``.
        day_types: Keep only these ``tipo_dia`` values (None = all).
        cache_dir: Cache folder.
    """
    parts = []
    for ch in pd.read_csv(_file(date, cache_dir), sep="|", chunksize=2_000_000, dtype=str, usecols=["tipo_dia", "origen", "distancia", "viajes", "viajes_km"]):
        if day_types is not None:
            ch = ch[ch["tipo_dia"].isin(list(day_types))]
        if ch.empty:
            continue
        t = pd.to_numeric(ch["viajes"], errors="coerce")
        k = pd.to_numeric(ch["viajes_km"], errors="coerce")
        lo = ch["distancia"].map(lambda b: BOUNDS[b][0]) if len(ch) else ch["distancia"]
        hi = ch["distancia"].map(lambda b: BOUNDS[b][1]) if len(ch) else ch["distancia"]
        kpt = k / t.where(t > 0)
        good = (kpt >= lo - 1e-9) & (kpt <= hi + 1e-9)   # the source has rows whose trip-km are ~5,000 km per trip: out of their own bin, kept in the counts, left out of the distances
        ch = ch.assign(trips=t, trips_valid=t.where(good, 0.0), trip_km=k.where(good, 0.0), rows=1)
        parts.append(ch.groupby(["distancia", "origen"]).agg(trips=("trips", "sum"), trips_valid=("trips_valid", "sum"), trip_km=("trip_km", "sum"), rows=("rows", "sum")))
    if not parts:
        return pd.DataFrame(columns=["bin", "origin", "trips", "trips_valid", "trip_km", "rows", "km_per_trip"])
    g = pd.concat(parts).groupby(level=[0, 1]).sum().reset_index().rename(columns={"distancia": "bin", "origen": "origin"})
    g["km_per_trip"] = g["trip_km"] / g["trips_valid"].where(g["trips_valid"] > 0)
    return g


def by_distance(day_type: str = "working", dates: Optional[Iterable[str]] = None, with_speed: bool = True, cache_dir: Optional[str] = None, bins: Optional[Iterable[str]] = None) -> pd.DataFrame:
    """Per distance bin, all modes: trips per day, mean distance, median distance and median speed.

    Args:
        day_type: ``working``, ``saturday``, ``sunday`` or ``weekend`` (which ``tipo_dia`` values are kept, and which dates are taken when ``dates`` is None).
        dates: ``YYYYMMDD`` days; None = ``typical_dates``.
        with_speed: Add ``median_kmh`` from the 2023 travel-time study for the same type of day (downloads its stage files).
        cache_dir: Cache folder.
        bins: Only these distance bins; None = all.

    Returns:
        ``bin, trips_per_day, mean_km, median_km, median_kmh``.
    """
    types = DAY_TYPES[day_type]
    ds = list(dates) if dates is not None else typical_dates("saturday" if day_type == "weekend" else day_type, cache_dir=cache_dir)
    tables = [day_table(d, types, cache_dir) for d in ds]
    tables = [x for x in tables if len(x)]   # a day of another type (a special day) has no rows of the wanted types
    if not tables:
        raise ValueError(f"none of the days {ds} has rows of the day types {types}; pass other dates")
    ds = ds[: len(tables)] if len(tables) == len(ds) else ds
    t = pd.concat(tables, ignore_index=True)
    rows = []
    for b in (LABELS if bins is None else [x for x in LABELS if x in set(bins)]):
        g = t[t["bin"] == b]
        if g.empty:
            continue
        rows.append({"bin": b, "trips_per_day": float(g["trips"].sum() / len(ds)), "mean_km": float(g["trip_km"].sum() / g["trips_valid"].sum()),
                     "median_km": weighted_median(g["km_per_trip"].to_numpy(), g["trips_valid"].to_numpy())})
    out = pd.DataFrame(rows, columns=["bin", "trips_per_day", "mean_km", "median_km"])
    if with_speed:
        from pycensus.transport.mobility.regions.spain.mitma import travel_times as tt

        sp = tt.speed_by_distance(None, cache_dir, DAY_TYPES[day_type] if day_type != "working" else tt.WORKING)
        out = out.merge(sp.astype({"bin": str}), on="bin", how="left")
    return out


ZONES = BASE + "/zonificacion/zonificacion_municipios/zonificacion_municipios.{e}"


def municipality_zones(cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """GeoDataFrame of the MITMA municipality zones (``ID`` as in the trip files, geometry EPSG:4326)."""
    import geopandas as gpd

    d = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "mitma_tiempos"
    for e in ("shp", "dbf", "shx", "prj", "cpg"):
        download(ZONES.format(e=e), d / f"zonificacion_municipios.{e}")
    g = gpd.read_file(d / "zonificacion_municipios.shp")
    g["ID"] = g["ID"].astype(str)
    return g.to_crs(4326)


def by_areas(areas: dict, day_type: str = "working", dates: Optional[Iterable[str]] = None, cache_dir: Optional[str] = None) -> dict:
    """Trips per day and distances of the trips that start in each area, all modes, per distance bin and in total.

    Each municipality zone is assigned **whole** to the area that holds its representative point (units as published, never split), then the trips that start in the zone are summed.

    Args:
        areas: ``{name: GeoDataFrame}`` of the areas (any CRS).
        day_type: ``working``, ``saturday``, ``sunday`` or ``weekend``.
        dates: Days (``YYYYMMDD``); None = ``typical_dates``.
        cache_dir: Cache folder.

    Returns:
        ``{area: {"zones": n, "trips_per_day", "mean_km", "median_km", "by_bin": {bin: {"trips_per_day", "mean_km", "median_km"}}}}`` and under ``"_days"`` the days read.
    """
    import geopandas as gpd

    types = DAY_TYPES[day_type]
    ds = list(dates) if dates is not None else typical_dates("saturday" if day_type == "weekend" else day_type, cache_dir=cache_dir)
    zones = municipality_zones(cache_dir)
    pts = gpd.GeoDataFrame({"ID": zones["ID"]}, geometry=zones.geometry.representative_point(), crs=zones.crs)
    member = {}
    for name, a in areas.items():
        a = a.to_crs(zones.crs)
        member[name] = set(gpd.sjoin(pts, a[["geometry"]], predicate="within")["ID"])
    tabs = [x for x in (day_table(d, types, cache_dir) for d in ds) if len(x)]
    if not tabs:
        raise ValueError(f"none of the days {ds} has rows of the day types {types}")
    t = pd.concat(tabs, ignore_index=True)
    out: dict = {"_days": ds[: len(tabs)]}
    n = len(tabs)
    for name, ids in member.items():
        g = t[t["origin"].astype(str).isin(ids)]
        by_bin = {}
        for b in LABELS:
            x = g[g["bin"] == b]
            if len(x) and x["trips"].sum() > 0:
                by_bin[b] = {"trips_per_day": float(x["trips"].sum() / n), "mean_km": float(x["trip_km"].sum() / x["trips_valid"].sum()) if x["trips_valid"].sum() > 0 else None,
                             "median_km": weighted_median(x["km_per_trip"].to_numpy(), x["trips_valid"].to_numpy())}
        out[name] = {"zones": len(ids), "trips_per_day": float(g["trips"].sum() / n) if len(g) else None,
                     "mean_km": float(g["trip_km"].sum() / g["trips_valid"].sum()) if g["trips_valid"].sum() > 0 else None,
                     "median_km": weighted_median(g["km_per_trip"].to_numpy(), g["trips_valid"].to_numpy()) if len(g) else None, "by_bin": by_bin}
    return out
