"""Madrid, Encuesta Domiciliaria de Movilidad 2018 (EDM2018, Consorcio Regional de Transportes): 222,744 weighted trips of 52,822 households in 1,259 zones.

Open microdata (no key) on the CRTM open-data hub, https://datos.crtm.es (licence https://www.crtm.es/licencia-de-uso).

    from pycensus.transport.mobility.regions.spain.madrid import edm2018 as edm
    edm.speed_by_mode_distance()         # trips, mean km and speed per (mode, distance bin)
    edm.mode_shares(by="zone")           # transit / car / walk / bicycle ... shares of the trips of the residents of each ZT1259 zone
    edm.zones()                          # the 1,259 zone polygons (ZT1259 code, WGS84) of the CRTM, to put the shares on a map or resample them
    edm.mode_shares_geo()                # the shares joined to the polygons

Modes are grouped as car (private car, driver or passenger, company and rental cars), taxi, motorcycle, bicycle, walk, bus, metro (metro, light rail, tram), rail
(Cercanias and other Renfe), other. ``transit`` = bus + metro + rail. The duration of a trip is the survey's arrival time minus its start time.
"""
from __future__ import annotations
from typing import TYPE_CHECKING

from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from pycensus.cache import default_cache_dir
from pycensus.clients.ine._http import download
from pycensus.documents import excel_columns
from pycensus.transport.mobility.regions.spain.speeds import summarise

if TYPE_CHECKING:
    import geopandas as gpd

ITEMS = {"trips": "6afd4db8175d4902ada0803f08ccf50e", "households": "d9e8c48ae6a1474faa34083239007307"}
URL = "https://www.arcgis.com/sharing/rest/content/items/{id}/data"
ZONES_URL = "https://services5.arcgis.com/UxADft6QPcvFyDU1/arcgis/rest/services/ZonificacionZT1259/FeatureServer/0/query"   # CRTM feature service, licence https://www.crtm.es/licencia-de-uso
WEIGHT = "ELE_G_POND_ESC2"
MODE_OF_CODE = {1: "rail", 7: "rail", 4: "metro", 5: "metro", 2: "bus", 3: "bus", 6: "bus", 8: "bus", 9: "bus", 10: "taxi", 17: "motorcycle", 18: "motorcycle", 19: "motorcycle",
                20: "bicycle", 21: "bicycle", 22: "bicycle", 23: "other", 24: "walk"}   # every other code (11-16) is a car trip
TRANSIT = ("bus", "metro", "rail")


def _file_path(cache_dir: Optional[str]) -> Path:
    d = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "madrid_edm2018"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _file(name: str, cache_dir: Optional[str]) -> Path:
    return download(URL.format(id=ITEMS[name]), _file_path(cache_dir) / f"edm2018_{name}.xlsx")


def _hours(hhmm: pd.Series) -> pd.Series:
    t = pd.to_numeric(hhmm, errors="coerce")
    return (t // 100) * 60 + t % 100


def trips(cache_dir: Optional[str] = None) -> pd.DataFrame:
    """One row per surveyed trip: ``mode`` (grouped), ``km``, ``hours``, ``weight``, ``zone_origin``, ``zone_destination``, ``zone_home`` (ZT1259 of the household), ``municipality``.

    Args:
        cache_dir: Cache folder; None = the pycensus cache.
    """
    v = excel_columns(_file("trips", cache_dir), "VIAJES", ["ID_HOGAR", "MODO_PRIORITARIO", "DISTANCIA_VIAJE", "VDESHORAFIN", "VORIHORAINI", WEIGHT, "VORIZT1259", "VDESZT1259"]).to_pandas()
    h = excel_columns(_file("households", cache_dir), "HOGARES", ["ID_HOGAR", "ZT1259", "NOMMUNI"]).to_pandas()
    out = pd.DataFrame({
        "household": v["ID_HOGAR"], "mode": v["MODO_PRIORITARIO"].map(MODE_OF_CODE).fillna("car"), "km": v["DISTANCIA_VIAJE"],
        "hours": ((_hours(v["VDESHORAFIN"]) - _hours(v["VORIHORAINI"])) % (24 * 60)) / 60.0, "weight": v[WEIGHT],
        "zone_origin": v["VORIZT1259"], "zone_destination": v["VDESZT1259"],
    })
    return out.merge(h.rename(columns={"ID_HOGAR": "household", "ZT1259": "zone_home", "NOMMUNI": "municipality"}), on="household", how="left")


def speed_by_mode_distance(cache_dir: Optional[str] = None) -> pd.DataFrame:
    """Trips, mean distance and median speed (door to door, km/h) per (mode, distance bin), weighted by the survey's trip weight.

    Args:
        cache_dir: Cache folder.
    """
    t = trips(cache_dir)
    return summarise(t.dropna(subset=["km"]), "mode", "km", "hours", "weight")


def mode_shares(by: str = "zone", cache_dir: Optional[str] = None) -> pd.DataFrame:
    """Share of each mode in the trips of the residents of each zone (``by="zone"``: ZT1259; ``"municipality"``).

    Args:
        by: ``zone`` or ``municipality``.
        cache_dir: Cache folder.

    Returns:
        One row per zone: ``trips`` (weighted), ``households`` (sample size), a ``share_<mode>`` column per mode and ``share_transit``.
    """
    t = trips(cache_dir)
    key = "zone_home" if by == "zone" else "municipality"
    g = t.groupby([key, "mode"])["weight"].sum().unstack(fill_value=0.0)
    tot = g.sum(axis=1)
    out = g.div(tot, axis=0).add_prefix("share_")
    out["share_transit"] = out[[f"share_{m}" for m in TRANSIT if f"share_{m}" in out]].sum(axis=1)
    out.insert(0, "households", t.groupby(key)["household"].nunique())
    out.insert(0, "trips", tot)
    return out


def zones(cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """The 1,259 transport-zone polygons of the survey (CRTM ``ZonificacionZT1259``), in WGS84.

    Args:
        cache_dir: Cache folder; None = the pycensus cache.

    Returns:
        GeoDataFrame with ``zone`` (ZT1259 code such as ``002-001``, as in ``trips`` / ``mode_shares``), ``code`` (the layer's numeric code) and the polygon.
    """
    import geopandas as gpd

    f = _file_path(cache_dir) / "zt1259.geojson"
    if not f.is_file():
        from pycensus.clients.ine._http import get

        r = get(ZONES_URL, params={"where": "1=1", "outFields": "*", "outSR": 4326, "f": "geojson"}, timeout=180)
        r.raise_for_status()
        f.write_bytes(r.content)
    g = gpd.read_file(f)
    return gpd.GeoDataFrame({"zone": g["ZT1259"].astype(str), "code": g["CD_ZT1259"]}, geometry=g.geometry, crs=4326)


def mode_shares_geo(cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """The mode shares of the residents of each zone (``mode_shares(by="zone")``) on the zone polygons; zones without surveyed trips have NaN shares.

    Args:
        cache_dir: Cache folder.
    """
    sh = mode_shares("zone", cache_dir)
    sh.index = sh.index.astype(str)
    return zones(cache_dir).merge(sh, left_on="zone", right_index=True, how="left")
