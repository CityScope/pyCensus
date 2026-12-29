"""Barcelona city, EMEF 2022 (ATM / Idescat / Institut Metropoli): displacements of the residents by mode, for each of the 10 districts, by district of origin and of destination.

Open PDF, no key: https://www.omc.cat/documents/662112/1182871/EMEF+2022_Informe+BCN_setembre2023.pdf (section 3, "Mode de transport", "Segons districtes origen / destinacio",
tables of expanded displacements and of shares). Other years of the Barcelona report show these tables as images (2024) or not at all, so this loader reads 2022 only.

    from pycensus.transport.mobility.regions.spain.barcelona import emef_districts as bcn
    bcn.districts("origin")         # per district: displacements by mode and the shares (walk, bicycle, bus, metro, ..., active / transit / private)
    bcn.districts("destination")
    bcn.zones()                     # the 10 district polygons (Ajuntament de Barcelona, administrative units, CC BY 4.0), WGS84
    bcn.districts_geo("origin")     # the shares on the polygons

Columns: ``walk, bicycle, other_active, bus_tmb, bus_other, metro, rail_tram, transit_other, car, motorcycle, moped, van_truck`` (counts), ``active, transit, private``
(the report's totals), ``total`` and ``share_<name>`` for each. Cells the report suppresses (``..``, too few interviews) are empty, so the sums of the listed modes can fall short
of the totals. The sample per district is small: treat single districts with care (the 2014 report says the same).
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

URL = "https://www.omc.cat/documents/662112/1182871/EMEF+2022_Informe+BCN_setembre2023.pdf"
MODES = {"Caminant": "walk", "Bicicleta": "bicycle", "Cadira de rodes i mitjans mobilitat reduida": "reduced_mobility", "VMP i altres ginys": "other_active",
         "Total mobilitat activa": "active", "Autobús TMB": "bus_tmb", "Altres autobús": "bus_other", "Metro": "metro", "Altres ferroviaris (FGC, Rodalies Renfe, Tramvia)": "rail_tram",
         "Resta transport públic": "transit_other", "Total transport públic": "transit", "Cotxe": "car", "Moto": "motorcycle", "Ciclomotor": "moped", "Furgoneta i camió": "van_truck",
         "Total vehicle privat": "private", "Total Barcelona": "total"}
NUM = re.compile(r"^\.\.$|^[\d.]+(?:,\d+)?%?$")


def _value(tok: str) -> float:
    if tok == "..":
        return float("nan")
    if tok.endswith("%"):
        return float(tok[:-1].replace(",", ".")) / 100
    return float(tok.replace(".", ""))


COLUMNS = ["Ciutat Vella", "Eixample", "Sants-Montjuïc", "Les Corts", "Sarrià-Sant Gervasi", "Gràcia", "Horta-Guinardó", "Nou Barris", "Sant Andreu", "Sant Martí", "Resta SIMMB", "Total"]


def parse(text: str) -> dict:
    """The four tables of the report text: ``{("origin", "count"|"share"), ("destination", ...)}`` -> DataFrame (rows = modes, columns = districts, ``Resta SIMMB``, ``Total``).

    A table starts at a line with ``Districte origen`` / ``Districte destinació`` and ends at its ``Total Barcelona`` row; a row is a mode label followed by 12 values.

    Args:
        text: Text of the PDF (page layout kept; spaces may be collapsed to one).
    """
    out: dict = {}
    lines = [ln.strip() for ln in text.splitlines()]
    labels = sorted(MODES, key=len, reverse=True)
    i = 0
    while i < len(lines):
        side = "origin" if "Districte origen" in lines[i] else "destination" if "Districte destinació" in lines[i] else None
        if side and any("Ciutat Vella" in x and "Total" in x for x in lines[i:i + 4]):
            rows, kind, k = {}, None, i + 1
            while k < len(lines):
                row = lines[k]
                lab = next((x for x in labels if row.startswith(x + " ") or row == x), None)
                if lab:
                    toks = row[len(lab):].split()
                    if len(toks) == len(COLUMNS) and all(NUM.match(t) for t in toks):
                        rows[MODES[lab]] = [_value(t) for t in toks]
                        kind = kind or ("share" if any(t.endswith("%") for t in toks) else "count")
                    if lab == "Total Barcelona":
                        break
                k += 1
            if rows:
                out[(side, kind)] = pd.DataFrame(rows, index=COLUMNS).T
            i = k
        i += 1
    return out


def districts(by: str = "origin", cache_dir: Optional[str] = None) -> pd.DataFrame:
    """One row per district: displacement counts by mode, ``total`` and ``share_<mode>``.

    Args:
        by: ``origin`` (residents' district of origin) or ``destination``.
        cache_dir: Cache folder; None = the pycensus cache.
    """
    d = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "barcelona_emef"
    f = download(URL, d / "EMEF_2022_Informe_BCN.pdf")
    text = pdf_text(f, layout=True)
    t = parse(text)
    counts = t[(by, "count")]
    out = counts.T.drop(index="Resta SIMMB", errors="ignore").drop(index="Total", errors="ignore")
    out["total"] = counts.loc["total"].drop(["Resta SIMMB", "Total"], errors="ignore")
    for m in [c for c in out.columns if c != "total"]:
        out[f"share_{m}"] = out[m] / out["total"]
    return out


UNITS_URL = "https://opendata-ajuntament.barcelona.cat/data/dataset/808daafa-d9ce-48c0-925a-fa5afdb1ed41/resource/cd800462-f326-429f-a67a-c69b7fc4c50a/download"   # open data of the city: administrative units (zip of GeoJSON layers), CC BY 4.0


def zones(cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """The 10 district polygons of the city (Ajuntament de Barcelona, administrative units; downloaded once), in WGS84.

    Args:
        cache_dir: Cache folder; None = the pycensus cache.

    Returns:
        GeoDataFrame with ``district`` (name as in ``districts()``), ``code`` (01-10) and the polygon.
    """
    import io
    import zipfile

    import geopandas as gpd

    f = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "bcn_emef" / "unitats_administratives_bcn.zip"
    if not f.is_file():
        f.parent.mkdir(parents=True, exist_ok=True)
        download(UNITS_URL, f)
    with zipfile.ZipFile(f) as z:
        g = gpd.read_file(io.BytesIO(z.read("0301100100_UNITATS_ADM_POLIGONS.json")))
    g = g[g["TIPUS_UA"] == "DISTRICTE"].to_crs(4326)
    return gpd.GeoDataFrame({"district": g["NOM"].to_numpy(), "code": g["CODI_UA"].to_numpy()}, geometry=g.geometry.to_numpy(), crs=4326)


def districts_geo(by: str = "origin", cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """``districts(by)`` on the district polygons (``zones()``).

    Args:
        by: ``origin`` or ``destination``.
        cache_dir: Cache folder.
    """
    return zones(cache_dir).merge(districts(by, cache_dir), left_on="district", right_index=True, how="left")
