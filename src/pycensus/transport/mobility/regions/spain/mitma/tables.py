"""The two MITMA tables of the Spain map (source prefix ``mitma``), and how to ask for others.

    from pycensus.transport.mobility.regions.spain.mitma import tables
    t = tables.spain_map()                  # {"by_distance": ..., "by_mode": ...} for a working day
    t = tables.spain_map(day_type="saturday")

* ``by_distance``: **no mode**. One row per distance bin (0-0.5, 0.5-2, 2-5, 5-10, 10-50, >50 km): ``trips_per_day`` (all modes, from the complete study's trip files), ``mean_km``,
  ``median_km`` and ``median_kmh`` (the speed of the stages of the travel-time study, all modes together; empty under 5 km where the durations are rounded).
* ``by_mode``: **no distance bins**. One row per mode (road, conventional rail, high-speed rail, air, maritime, undetermined): ``trips_per_day`` (road only: only the road file counts
  trips), ``median_km`` and ``median_kmh``.

Both are for the chosen kind of day. Ask for something else with the filters of the underlying functions: ``daily.by_distance(day_type=..., dates=..., bins=...)``,
``travel_times.by_mode_distance / by_mode / speed_by_distance(dates=..., day_types=..., modes=..., bins=...)``. Columns get the source as a prefix with ``speeds.with_source(df, "mitma")``.
"""
from __future__ import annotations

from typing import Iterable, Optional

import pandas as pd

from pycensus.transport.mobility.regions.spain.mitma import daily, travel_times


def spain_map(day_type: str = "working", dates: Optional[Iterable[str]] = None, travel_time_dates: Optional[Iterable[str]] = None, cache_dir: Optional[str] = None) -> dict:
    """``{"by_distance": DataFrame, "by_mode": DataFrame}`` for the Spain map.

    Args:
        day_type: ``working`` (typical Monday-Friday), ``saturday``, ``sunday`` or ``weekend``.
        dates: Days of the trip files (``YYYYMMDD``); None = three typical days of 2024 (``daily.typical_dates``).
        travel_time_dates: Days of the 2023 travel-time study for the speeds; None = six spread over the year.
        cache_dir: Cache folder.
    """
    types = daily.DAY_TYPES[day_type]
    by_distance = daily.by_distance(day_type, dates=dates, with_speed=False, cache_dir=cache_dir)
    sp = travel_times.speed_by_distance(travel_time_dates, cache_dir, types)
    by_distance = by_distance.merge(sp.astype({"bin": str}), on="bin", how="left")
    by_mode = travel_times.by_mode(travel_time_dates, cache_dir, types)[["mode", "trips_per_day", "median_km", "median_kmh"]]
    return {"by_distance": by_distance, "by_mode": by_mode}
