"""Valencia, Plan de Movilidad Urbana Sostenible 2013 (section 2.2.3): modal split of the residents by transport zone, shown only as pie charts on a map.

The plan prints no table: each of its transport zones has a pie chart (walk, bicycle, private vehicle, public transport) with a circle area proportional to the zone's trips. Everything
here was **digitized** from the plan's PDFs and is approximate:

* the zone polygons are the zones of the plan's own pie-chart map (page 54 of the PMUS document): the dark zone lines of that map were cut into one polygon per pie (watershed from each pie, the
  lines as barriers) and the map was placed on the ground by correlating its street lines with OpenStreetMap roads (a single sharp match, 5.6 m per pixel); the size of each pie follows the built
  area of its polygon (correlation 0.54), which confirms the match. ``data/zones.geojson`` holds the polygons (the zone number is the pie's, not the plan's numbering);
* the coloured slice areas of each pie were measured (accuracy a few percentage points; the pies weighted by their size give the plan's city totals: 45 % of trips on foot or by bicycle, plan 44.9 %);
  ``trips_weight`` is the pie's area (proportional to the zone's trips), zones (pies cut by the map frame or smaller than 5 px are left out). The survey was zoned by the 87 barrios, so the shares of the finer zones carry the survey's own noise.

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
