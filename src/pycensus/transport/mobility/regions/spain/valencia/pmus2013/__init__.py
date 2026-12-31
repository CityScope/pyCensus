"""Valencia, Plan de Movilidad Urbana Sostenible 2013 (section 2.2.3): modal split of the trips by transport zone, shown only as pie charts on a map.

The plan prints no table: each of its transport zones has a pie chart (bicycle, private vehicle, public transport, walk) whose area is proportional to the zone's trips. Everything here
was **digitized** from the map of section 2.2.3 (page 66 of the PDF) and is approximate:

* ``data/zones.geojson``: one polygon per zone, cut along the dark zone lines of the map and placed on the ground by its street lines (OpenStreetMap roads, 5.6 m per pixel). The zone numbers are
  ours, not the plan's.
* ``data/zone_mode_share.csv``: each pie is fitted as a circle and its slices as angles, clockwise from 12 o'clock (the three cuts that explain most pixels; 90 % or more of the pixels of every pie
  agree, 99 % in most). Two pies in one polygon are joined by their trips (``n_pies``); zones without a readable pie are left out. ``trips_weight`` = thousands of trips by the legend.

The pies count every trip of a zone, those of people from outside the city too: together 2.7 million trips, 46 % by private vehicle and 17.5 % by public transport. The residents of the whole city make
1.9 million, 31.9 % and 23.2 %. Shares of transit are therefore lower here than in a survey of residents.

    from pycensus.transport.mobility.regions.spain.valencia import pmus2013
    pmus2013.table()    # zone, n_pies, walk, bicycle, car, transit, share_transit
    pmus2013.zones()    # GeoDataFrame of the zones with share_transit
"""
from __future__ import annotations
from typing import TYPE_CHECKING

from pathlib import Path
from typing import Optional

import pandas as pd

if TYPE_CHECKING:
    import geopandas as gpd

HERE = Path(__file__).resolve().parent
READABLE = 0.03     # a smaller slice of a pie cannot be measured


def table() -> pd.DataFrame:
    """The committed digitized values, one row per transport zone, with ``share_transit`` (= ``transit``)."""
    t = pd.read_csv(HERE / "data" / "zone_mode_share.csv", encoding="utf8")
    t["share_transit"] = t["transit"]
    return t


def zones(cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """The transport zones as polygons (EPSG:4326) with ``share_transit``, ``walk`` and ``car``, without those whose car or transit slice is under :data:`READABLE`: their ratio of transit to
    motorized trips would be 0 or 1 by the reading error (``cache_dir`` is unused: the polygons are committed)."""
    import geopandas as gpd

    g = gpd.read_file(HERE / "data" / "zones.geojson")
    t = table()
    out = g.merge(t.loc[t[["car", "transit"]].min(axis=1) >= READABLE, ["zone", "share_transit", "walk", "car"]], on="zone")
    return out.set_crs(4326, allow_override=True)
