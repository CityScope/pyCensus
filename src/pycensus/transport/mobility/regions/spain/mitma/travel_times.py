"""MITMA "tiempos de viaje" (complete study, 84 days of 2023): stages with their mode, distance bin and median duration between pairs of travel-time zones.

Public files, no key: https://movilidad-opendata.mitma.es/estudios_completos/tiempos%20de%20viaje/ (``etapas_duracion`` all modes, ``etapas_carretera_duracion`` road with
trip counts), zones in ``zonificacion/zonificacion_especial_matrices_tiempos_viaje``. Methodology: modes are identified for trips over 5 km only (road, conventional rail
FC, high speed rail AV, air A, maritime M, ND undetermined); a bus is told from a car only between autonomous communities, walking and cycling are not modes of the files.

    from pycensus.transport.mobility.regions.spain.mitma import travel_times as tt
    tt.available_dates()                 # the 84 days
    tt.by_mode_distance()                # per (mode, distance bin): segments, trips (road only), median_km, median_kmh

``median_kmh`` is distance over the median duration of each segment, weighted by the trips of the segment for road (``legs``) and unweighted (one per segment) for the
other modes, whose files carry no counts; the distance is ``legs_km / legs`` for road and the distance between the centroids of the two zones for the other modes (the bin
midpoint when both ends are in the same zone and the bin is closed). Speeds are door to door of the stage as the study measures it.
"""
from __future__ import annotations
from typing import TYPE_CHECKING

import re
from pathlib import Path
from typing import Iterable, Optional

import numpy as np
import pandas as pd

from pycensus.cache import default_cache_dir
from pycensus.clients.ine._http import download
from pycensus.transport.mobility.regions.spain.speeds import summarise

if TYPE_CHECKING:
    import geopandas as gpd

BASE = "https://movilidad-opendata.mitma.es"
TT = BASE + "/estudios_completos/tiempos%20de%20viaje"
ALL = TT + "/etapas_duracion/{d}_etapas.csv.gz"
ROAD = TT + "/etapas_carretera_duracion/{d}_etapas_C.csv.gz"
ZONES = BASE + "/zonificacion/zonificacion_especial_matrices_tiempos_viaje/zonificacion_matriz_tiempos.{e}"
RSS = BASE + "/RSS.xml"
WORKING = ("LT", "MT", "XT", "JT", "VT")   # typical (T) Monday to Friday; special days end in E
WEEKEND = ("ST", "DT")
MIN_HOURS = 0.05   # durations of the study are rounded at the second; under 3 minutes the speed is dominated by the rounding and left out
MODES = {"C": "road", "FC": "conventional_rail", "AV": "high_speed_rail", "A": "air", "M": "maritime", "ND": "undetermined"}
MIDPOINT = {"0-0.5": 0.25, "0.5-2": 1.25, "2-5": 3.5, "5-10": 7.5, "10-50": 25.0}   # km, for stages inside one zone (no centroid distance); ">50" has no midpoint


def _dir(cache_dir: Optional[str]) -> Path:
    d = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "mitma_tiempos"
    d.mkdir(parents=True, exist_ok=True)
    return d


def feed(cache_dir: Optional[str] = None) -> str:
    """Text of the portal's file list (``RSS.xml``, every file of the open-data server), downloaded once into the cache."""
    return Path(download(RSS, _dir(cache_dir) / "RSS.xml")).read_text(errors="ignore")


def available_dates(cache_dir: Optional[str] = None) -> list:
    """The days (``YYYYMMDD``) of the travel-time study, read from the portal's file list.

    Args:
        cache_dir: Cache folder; None = the pycensus cache.
    """
    return sorted(set(re.findall(r"etapas_duracion/(\d{8})_etapas\.csv\.gz", feed(cache_dir))))


def zones(cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """GeoDataFrame of the travel-time zones (``ID``, ``lon``, ``lat`` of the centroid, geometry in EPSG:4326).

    Args:
        cache_dir: Cache folder.
    """
    import geopandas as gpd

    d = _dir(cache_dir)
    for e in ("shp", "dbf", "shx", "prj", "cpg"):
        download(ZONES.format(e=e), d / f"zonificacion_matriz_tiempos.{e}")
    g = gpd.read_file(d / "zonificacion_matriz_tiempos.shp")
    g["ID"] = g["ID"].astype(str)
    c = g.geometry.centroid.to_crs(4326)
    g = g.to_crs(4326)
    g["lon"], g["lat"] = c.x, c.y
    return g


def _read(url: str, name: str, cache_dir: Optional[str]) -> pd.DataFrame:
    f = download(url, _dir(cache_dir) / name)
    return pd.read_csv(f, sep="|", dtype={"origin_zone": str, "destination_zone": str}, low_memory=False)


def _haversine(lon1, lat1, lon2, lat2):
    r = np.pi / 180
    a = np.sin((lat2 - lat1) * r / 2) ** 2 + np.cos(lat1 * r) * np.cos(lat2 * r) * np.sin((lon2 - lon1) * r / 2) ** 2
    return 12742.0 * np.arcsin(np.sqrt(a))


def stages(date: str, road: bool = False, cache_dir: Optional[str] = None) -> pd.DataFrame:
    """The stage file of one day (all modes, or the road file with ``legs`` and ``legs_km``).

    Args:
        date: ``YYYYMMDD`` (one of ``available_dates``).
        road: The road file with trip counts instead of the all-mode file.
        cache_dir: Cache folder.
    """
    if road:
        return _read(ROAD.format(d=date), f"{date}_etapas_C.csv.gz", cache_dir)
    return _read(ALL.format(d=date), f"{date}_etapas.csv.gz", cache_dir)


def _all_modes_frame(date: str, z: pd.DataFrame, cache_dir: Optional[str], day_types: Optional[Iterable[str]] = None) -> pd.DataFrame:
    s = stages(date, False, cache_dir)
    if day_types is not None:
        s = s[s["dia_tipo"].isin(list(day_types))]
    s = s[s["mode"] != "C"].copy()
    zi = z.set_index("ID")
    o, d = zi.reindex(s["origin_zone"]), zi.reindex(s["destination_zone"])
    km = _haversine(o["lon"].to_numpy(), o["lat"].to_numpy(), d["lon"].to_numpy(), d["lat"].to_numpy())
    same = s["origin_zone"].to_numpy() == s["destination_zone"].to_numpy()
    km = np.where(same | ~np.isfinite(km), np.nan, km)
    mid = s["route_distance"].map(MIDPOINT).to_numpy(float)
    s["km"] = np.where(np.isfinite(km), km, mid)
    s["hours"] = s["duration"]
    s["weight"] = 1.0
    s["bin"] = s["route_distance"]
    return s[["mode", "bin", "km", "hours", "weight", "origin_zone", "destination_zone"]]


def _road_frame(date: str, cache_dir: Optional[str], day_types: Optional[Iterable[str]] = None) -> pd.DataFrame:
    s = stages(date, True, cache_dir)
    if day_types is not None:
        s = s[s["dia_tipo"].isin(list(day_types))]
    s = s[s["legs"] > 0].copy()
    s["km"] = s["legs_km"] / s["legs"]
    return pd.DataFrame({"mode": s["mode"], "bin": s["route_distance"], "km": s["km"], "hours": s["duration"], "weight": s["legs"], "origin_zone": s["origin_zone"], "destination_zone": s["destination_zone"]})


def _mode_codes(modes: Optional[Iterable[str]]) -> Optional[set]:
    """Mode codes (``C``, ``FC`` ...) for names (``road``, ``high_speed_rail`` ...) or codes; None = every mode."""
    if modes is None:
        return None
    by_name = {v: k for k, v in MODES.items()}
    return {by_name.get(m, m) for m in modes}


def _frames(dates: Optional[Iterable[str]], day_types: Optional[Iterable[str]], cache_dir: Optional[str], modes: Optional[Iterable[str]] = None, bins: Optional[Iterable[str]] = None):
    av = available_dates(cache_dir)
    ds = list(dates) if dates is not None else [av[i] for i in np.linspace(0, len(av) - 1, 6).astype(int)]
    z = zones(cache_dir)
    frames = []
    for d in ds:
        frames.append(_all_modes_frame(d, z, cache_dir, day_types))
        frames.append(_road_frame(d, cache_dir, day_types))
    f = pd.concat(frames, ignore_index=True).dropna(subset=["km"])
    codes = _mode_codes(modes)
    if codes is not None:
        f = f[f["mode"].isin(codes)]
    if bins is not None:
        f = f[f["bin"].isin(list(bins))]
    return ds, f


def by_mode_distance(dates: Optional[Iterable[str]] = None, cache_dir: Optional[str] = None, day_types: Optional[Iterable[str]] = WORKING, modes: Optional[Iterable[str]] = None, bins: Optional[Iterable[str]] = None) -> pd.DataFrame:
    """Segments, trips, median distance and median speed per (mode, distance bin) over the chosen days.

    Args:
        dates: Days to read; None = six days spread over the year (each day is a 12-140 MB download).
        cache_dir: Cache folder.
        day_types: Keep the rows of these day types (``WORKING`` default, ``WEEKEND``, or any ``dia_tipo`` values such as ``("VT",)``); None = all.
        modes: Only these modes (names such as ``road``, ``high_speed_rail`` or codes such as ``C``, ``AV``); None = all.
        bins: Only these distance bins (``0-0.5``, ``0.5-2``, ``2-5``, ``5-10``, ``10-50``, ``>50``); None = all.

    Returns:
        ``mode`` (road, conventional_rail, high_speed_rail, air, maritime, undetermined), ``bin``, ``segments`` (stage rows), ``trips`` (road only: legs, per day),
        ``median_km`` and ``median_kmh`` (see the module text for the weights).
    """
    ds, f = _frames(dates, day_types, cache_dir, modes, bins)
    r = summarise(f, "mode", "km", "hours", "weight", bin_col="bin", min_hours=MIN_HOURS)
    r = r.rename(columns={"rows": "segments", "median_hours": "median_hours_of_segments"})
    r["trips"] = np.where(r["mode"] == "C", r["trips"] / len(ds), np.nan)
    r["mode"] = r["mode"].map(MODES).fillna(r["mode"])
    return r[["mode", "bin", "segments", "trips", "median_km", "median_hours_of_segments", "median_kmh"]]


def by_mode(dates: Optional[Iterable[str]] = None, cache_dir: Optional[str] = None, day_types: Optional[Iterable[str]] = WORKING, modes: Optional[Iterable[str]] = None, bins: Optional[Iterable[str]] = None) -> pd.DataFrame:
    """Per mode, over all distances (no bins): segments, trips per day (road only), median distance and median speed.

    Args:
        dates: Days to read (see ``by_mode_distance``).
        cache_dir: Cache folder.
        day_types: ``WORKING`` (default), ``WEEKEND`` or other ``dia_tipo`` values; None = all.

    Returns:
        ``mode, segments, trips_per_day, median_km, median_kmh``. ``trips_per_day`` is the number of road trips (``legs``) per day of the chosen days; the other modes' files
        carry no counts, so it is empty for them. The median speed leaves out the stages whose duration is rounded (under 3 minutes).
    """
    from pycensus.transport.mobility.regions.spain.speeds import weighted_median

    ds, f = _frames(dates, day_types, cache_dir, modes, bins)
    rows = []
    for m, g in f.groupby("mode"):
        ok = g[(g["hours"] > MIN_HOURS) & (g["km"] > 0)]
        kmh = ok["km"] / ok["hours"]
        kmh_ok = (kmh > 0) & (kmh <= 400)
        rows.append({"mode": MODES.get(m, m), "segments": len(g), "trips_per_day": float(g["weight"].sum() / len(ds)) if m == "C" else np.nan,
                     "median_km": weighted_median(g["km"].to_numpy(), g["weight"].to_numpy()), "median_kmh": weighted_median(kmh[kmh_ok].to_numpy(), ok["weight"][kmh_ok].to_numpy())})
    return pd.DataFrame(rows, columns=["mode", "segments", "trips_per_day", "median_km", "median_kmh"])


def speed_by_distance(dates: Optional[Iterable[str]] = None, cache_dir: Optional[str] = None, day_types: Optional[Iterable[str]] = WORKING, modes: Optional[Iterable[str]] = None, bins: Optional[Iterable[str]] = None) -> pd.DataFrame:
    """Median speed per distance bin over all modes together (``bin, median_kmh``), road stages weighted by their trips, other stages once each.

    Short bins (under 5 km) have no speed (rounded durations). Road is almost all the weight, so the figure is close to the road speed.

    Args:
        dates: Days to read.
        cache_dir: Cache folder.
        day_types: ``WORKING``, ``WEEKEND`` ...; None = all.
    """
    _, f = _frames(dates, day_types, cache_dir, modes, bins)
    f = f.assign(mode="all")
    r = summarise(f, "mode", "km", "hours", "weight", bin_col="bin", min_hours=MIN_HOURS)
    return r[["bin", "median_kmh"]]


#: bins in which the study tells the modes apart (it identifies modes for trips over 5 km only)
MODE_BINS = ("5-10", "10-50", ">50")


def stats(by: str = "mode_bin", dates: Optional[Iterable[str]] = None, cache_dir: Optional[str] = None, day_types: Optional[Iterable[str]] = WORKING, modes: Optional[Iterable[str]] = None, bins: Optional[Iterable[str]] = None) -> pd.DataFrame:
    """Median distance, time and speed of the stages, for all modes together, per mode, per distance bin, or per mode and bin.

    Args:
        by: ``all`` (one row), ``mode``, ``bin`` or ``mode_bin``.
        dates: Days to read (see ``by_mode_distance``).
        cache_dir: Cache folder.
        day_types: ``WORKING`` (default), ``WEEKEND`` or other ``dia_tipo`` values; None = all.
        modes: Only these modes (names or codes); None = all.
        bins: Only these distance bins; None = all.

    Returns:
        Columns ``mode`` and ``bin`` (``all`` where not split), ``segments``, ``trips_per_day`` (road only), ``median_km``, ``median_hours``, ``median_kmh``. The medians weigh road
        stages by their trips and the other modes' stages once each (their files carry no counts).
    """
    if by not in ("all", "mode", "bin", "mode_bin"):
        raise ValueError("by must be all, mode, bin or mode_bin")
    ds, f = _frames(dates, day_types, cache_dir, modes, bins)
    f = f.assign(mode=f["mode"].map(MODES).fillna(f["mode"]) if "mode" in by else "all", bin=f["bin"] if "bin" in by else "all")
    r = summarise(f, "mode", "km", "hours", "weight", bin_col="bin", min_hours=MIN_HOURS)
    r["trips_per_day"] = np.where(r["mode"] == "road", r["trips"] / len(ds), np.nan)
    r["bin"] = r["bin"].astype(str)
    return r.rename(columns={"rows": "segments"})[["mode", "bin", "segments", "trips_per_day", "median_km", "median_hours", "median_kmh"]].reset_index(drop=True)


def mode_shares(by: str = "origin_zone", dates: Optional[Iterable[str]] = None, cache_dir: Optional[str] = None, day_types: Optional[Iterable[str]] = WORKING, bins: Iterable[str] = MODE_BINS, trips_per_segment: Optional[float] = None) -> pd.DataFrame:
    """Share of each mode among the trips of the files, per zone of origin (or ``all``), for the trips the study can tell the modes of (over 5 km).

    The road file counts trips (``legs``); the files of the other modes do not, so a segment of rail, air or sea stands for an unknown number of trips. The shares are made with
    ``trips_per_segment`` trips per non-road segment: ``None`` takes the mean number of trips of a road segment in the same distance bin (the same privacy threshold applies to
    every segment, so this is the best guess the data allow); ``1.0`` counts a segment as one trip (a lower bound for the non-road modes).

    Args:
        by: ``origin_zone`` (the zone ids of ``zones()``) or ``all``.
        dates: Days to read (see ``by_mode_distance``).
        cache_dir: Cache folder.
        day_types: ``WORKING`` (default), ``WEEKEND`` ...; None = all.
        bins: Distance bins counted (``MODE_BINS``: the trips over 5 km, the only ones whose mode the study identifies).
        trips_per_segment: Trips a non-road segment stands for (see above).

    Returns:
        One row per zone: ``road_trips`` (counted), ``segments_<mode>`` and the shares ``share_road``, ``share_conventional_rail``, ``share_high_speed_rail``, ``share_rail`` (both rails),
        ``share_air``, ``share_maritime``, ``share_undetermined``, plus ``trips_equivalent`` (the denominator). A share of all trips of the place it is not: the short trips
        (walking, local bus) are absent from the files, so it is a share of the trips over 5 km, and a bus cannot be told from a car except between autonomous communities.
    """
    ds, f = _frames(dates, day_types, cache_dir, None, list(bins))
    road = f["mode"] == "C"
    k = ({b: g["weight"].mean() for b, g in f[road].groupby("bin")} if trips_per_segment is None else {b: float(trips_per_segment) for b in f["bin"].unique()})
    f = f.assign(trips=np.where(road, f["weight"], f["bin"].map(k).fillna(1.0)), code=f["mode"].map(MODES).fillna(f["mode"]))
    keys = ["origin_zone"] if by == "origin_zone" else []
    if not keys:
        f = f.assign(all="all"); keys = ["all"]
    t = f.pivot_table(index=keys, columns="code", values="trips", aggfunc="sum", fill_value=0.0)
    seg = f.pivot_table(index=keys, columns="code", values="trips", aggfunc="size", fill_value=0)
    out = pd.DataFrame(index=t.index)
    for name in MODES.values():
        out[name] = t[name] if name in t else 0.0
    tot = out.sum(axis=1)
    res = pd.DataFrame({"road_trips": f[road].groupby(keys)["weight"].sum().reindex(t.index).fillna(0.0) / len(ds)})
    for name in MODES.values():
        res["segments_" + name] = (seg[name] if name in seg else 0)
    for name in MODES.values():
        res["share_" + name] = out[name] / tot
    res["share_rail"] = res["share_conventional_rail"] + res["share_high_speed_rail"]
    res["trips_equivalent"] = tot / len(ds)
    return res
