"""Zaragoza, Encuesta Domiciliaria de Movilidad (PMUS 2017, Ayuntamiento de Zaragoza; 12,000 telephone interviews): mode of the trips and stages of the residents of each of the 18 districts / zones.

Open PDF, no key: https://www.zaragoza.es/contenidos/movilidad/resultados-encuesta-domiciliaria.pdf (tables "Reparto modal por distrito de residencia", trips and stages).

    from pycensus.transport.mobility.regions.spain.zaragoza import encuesta_domiciliaria as zgz
    zgz.districts()            # per district: trips (expanded) by mode and their shares (walk, bicycle, other, transit, car)
    zgz.districts("stages")
    zgz.zones()                # polygons of the urban districts 01-14 (Ayuntamiento de Zaragoza, WFS Distritos_Municipales), WGS84
    zgz.districts_geo()        # the shares on the polygons    # the same counted by stage (walking appears in most stages as access to a mode)

Modes: ``walk`` (a pie), ``bicycle``, ``other``, ``transit`` (transporte publico), ``car`` (vehiculo privado a motor). Districts 01-14 are the urban districts, 15-18 the rural zones
(North, South, East, West). The counts are the survey's expanded trips of a working day; shares are of the district's total. Only the residence district is given (no origin-destination by mode).
"""
from __future__ import annotations
from typing import TYPE_CHECKING

import re
from pathlib import Path
from typing import Optional

import pandas as pd

from pycensus.cache import default_cache_dir
from pycensus.clients.ine._http import download
from pycensus.documents import pdf_text

if TYPE_CHECKING:
    import geopandas as gpd

URL = "https://www.zaragoza.es/contenidos/movilidad/resultados-encuesta-domiciliaria.pdf"
ROW = re.compile(r"^(\d\d)\s*-\s*(.+?)\s+([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s+([\d.]+)\s+\d+%")
ORDER_TRIPS = ["walk", "bicycle", "other", "transit", "car"]    # column order of the trips table: A pie, Bicicleta, Otros, Transporte publico, Vehiculo privado a motor
ORDER_STAGES = ["walk", "bicycle", "other", "car", "transit"]   # column order of the stages table: A pie, Bicicleta, Otros, Vehiculo privado a motor, Transporte publico


def _n(s: str) -> float:
    return 0.0 if s.strip() == "-" else float(s.replace(".", ""))


def parse(text: str) -> dict:
    """Both tables of the PDF text: ``{"trips": DataFrame, "stages": DataFrame}`` indexed by district code, with ``district``, a count per mode, ``total`` and ``share_<mode>``.

    Args:
        text: Text of the PDF (all pages).
    """
    out = {"trips": [], "stages": []}
    kind = None
    for ln in text.splitlines():
        if "Reparto modal por distrito de residencia. N" in ln:
            kind = "stages" if "etapas" in ln else "trips"
            continue
        m = ROW.match(ln.strip())
        if m and kind:
            order = ORDER_TRIPS if kind == "trips" else ORDER_STAGES
            row = {"code": m.group(1), "district": m.group(2).strip(), **{k: _n(m.group(3 + i)) for i, k in enumerate(order)}, "total": _n(m.group(8))}
            out[kind].append(row)
    frames = {}
    for k, rows in out.items():
        d = pd.DataFrame(rows).drop_duplicates("code").set_index("code") if rows else pd.DataFrame()
        for m in ORDER_TRIPS:
            if m in d:
                d[f"share_{m}"] = d[m] / d["total"].where(d["total"] > 0)
        frames[k] = d
    return frames


def districts(kind: str = "trips", cache_dir: Optional[str] = None) -> pd.DataFrame:
    """The district table of the survey, by trips (``"trips"``) or stages (``"stages"``).

    Args:
        kind: ``trips`` or ``stages``.
        cache_dir: Cache folder; None = the pycensus cache.
    """
    d = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "zaragoza"
    f = download(URL, d / "resultados-encuesta-domiciliaria.pdf")
    text = pdf_text(f, x_tolerance=1.5)
    return parse(text)[kind]


ZONES_URL = "https://idezar-sig.zaragoza.es/servicios/geoserver/urbanismo/wfs"   # open data of the city (IDEZar), layer urbanismo:Distritos_Municipales


def zones(cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """Polygons of the urban districts 01-14 of the city (the survey's rural zones 15-18, north / south / east / west, have no polygon in the city's layer), WGS84.

    Args:
        cache_dir: Cache folder; None = the pycensus cache.

    Returns:
        GeoDataFrame with ``district`` (code ``01``-``14``, as in ``districts()``), ``name`` and the polygon.
    """
    import geopandas as gpd

    f = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "zaragoza_edm" / "distritos_municipales.geojson"
    if not f.is_file():
        import requests

        f.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(ZONES_URL, params={"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": "urbanismo:Distritos_Municipales",
                                             "outputFormat": "application/json", "srsName": "EPSG:4326"}, headers={"User-Agent": "Mozilla/5.0"}, timeout=120)
        r.raise_for_status()
        f.write_bytes(r.content)
    g = gpd.read_file(f)
    g = g[g["codigo"].astype(int) <= 14]
    return gpd.GeoDataFrame({"district": g["codigo"].astype(str).str.zfill(2).to_numpy(), "name": g["nombre"].to_numpy()}, geometry=g.geometry.to_numpy(), crs=4326).sort_values("district").reset_index(drop=True)


def districts_geo(kind: str = "trips", cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """``districts(kind)`` on the polygons of ``zones()`` (the rural zones have no polygon and are left out).

    Args:
        kind: ``trips`` or ``stages``.
        cache_dir: Cache folder.
    """
    d = districts(kind, cache_dir)
    import unicodedata

    def key(s):
        return "".join(c for c in unicodedata.normalize("NFD", str(s).lower()) if c.isalnum() and not unicodedata.combining(c))

    # the survey's district codes (alphabetical) are not the city layer's: the districts are matched by name
    d = d.reset_index(drop=True).rename(columns={"district": "survey_district"})
    d["_k"] = d["survey_district"].map(key)
    z = zones(cache_dir)
    z["_k"] = z["name"].map(key)
    return z.merge(d, on="_k", how="left").drop(columns="_k")
