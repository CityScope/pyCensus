"""Málaga, Plan Especial de Movilidad Urbana Sostenible 2015 (Documento de Avance II): modal split of residents and of trips by destination for 13 zones of the city.

The plan shows, for each of its zones (the city's planning areas grouped for the mobility model), two pie charts: the predominant mode of the *residents* and the mode of the
trips arriving in the zone (*destinations*). The pie labels are in the PDF only, so they were read once and are kept in ``data/macrozone_mode_share.csv`` (zone, basis, share of each mode,
PDF page, source URL); the survey behind them is the 2014 household mobility survey of the city.

The zones are not published as polygons. ``data/barrio_zone.csv`` assigns the city's barrios (open data of the city council, CC BY 4.0, ``da_cartografiaBarrio``) to the zones: the barrios
whose names are those of the plan's mobility macrozones (the plan lists which macrozones form each zone) and, for the rest, the zone of the nearest of those barrios within 6 km. The
polygons are therefore an approximation of the zones (``coarse``); one zone of the plan, Litoral Oeste (Este), has no chart and is left without a value.

    from pycensus.transport.mobility.regions.spain.malaga import pmus2015
    pmus2015.table()         # one row per zone and basis: walk, bus_emt, bus_charter, commuter_rail, car, motorcycle, other, share_transit
    pmus2015.zones()         # GeoDataFrame of the zones (residents' shares) on the barrio polygons
"""
from __future__ import annotations
from typing import TYPE_CHECKING

from pathlib import Path
from typing import Optional

import pandas as pd

if TYPE_CHECKING:
    import geopandas as gpd

HERE = Path(__file__).resolve().parent
BARRIOS_URL = "https://datosabiertos.malaga.eu/recursos/urbanismoEInfraestructura/planimetria/callejero/da_cartografiaBarrio-4326.geojson"
#: modes counted as public transport: the city bus, the suburban train and the (unspecified) interurban/charter buses are listed separately; the charter bus is not public transport
TRANSIT = ("bus_emt", "commuter_rail")


def table() -> pd.DataFrame:
    """The committed pie-chart values, one row per (zone, basis), with ``share_transit`` = city bus + commuter rail."""
    t = pd.read_csv(HERE / "data" / "macrozone_mode_share.csv", encoding="utf8")
    t["share_transit"] = t[list(TRANSIT)].sum(axis=1)
    return t


def zones(basis: str = "residents", cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """The zones as polygons (EPSG:4326) with the transit share of ``basis`` (``residents`` or ``destinations``)."""
    import geopandas as gpd

    from pycensus.cache import default_cache_dir
    from pycensus.clients.ine._http import download

    d = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "malaga"
    d.mkdir(parents=True, exist_ok=True)
    b = gpd.read_file(download(BARRIOS_URL, d / "da_cartografiaBarrio-4326.geojson"))
    m = pd.read_csv(HERE / "data" / "barrio_zone.csv", encoding="utf8")
    g = b.merge(m, left_on="ID_BARRIO", right_on="barrio_id").dissolve("zone", as_index=False)[["zone", "geometry"]]
    t = table()
    t = t[t["basis"] == basis].set_index("zone")
    out = g.merge(t[["share_transit", "walk", "car"]], left_on="zone", right_index=True)
    return out.set_crs(4326, allow_override=True)
