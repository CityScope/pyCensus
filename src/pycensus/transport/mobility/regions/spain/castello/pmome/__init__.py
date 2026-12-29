"""Plana de Castello, household mobility survey 2018 of the Plan de Movilidad Metropolitano (PMoMe, Generalitat Valenciana): trips by priority mode for each of the 14 municipalities.

Open Excel files, no key: http://www.pmome.es/castello/ (``downloads/890_RESUMEN_EDM_<n><MUNICIPALITY>.xlsx``; one file per municipality with the sheets Muestra, Matrices, Hogares, Personas, Viajes).
The *Viajes* sheet, section 4.7.1, gives the expanded weekday trips by priority mode; the *Matrices* sheet has origin-destination matrices of trips between the zones of the municipality **without
mode**, so the mode split is municipal only (a gap for the larger municipalities: Castello de la Plana has 172,000 inhabitants).

    from pycensus.transport.mobility.regions.spain.castello import pmome
    pmome.municipalities()     # one row per municipality: sample, trips, trips by mode group and their shares

Mode groups: ``walk``, ``bicycle`` (own and public), ``bus`` (urban, interurban, metropolitan, discretionary), ``rail`` (Cercanias, Renfe), ``tram``, ``taxi`` (taxi, Cabify), ``car`` (driver, passenger, van),
``motorcycle``. ``transit`` = bus + rail + tram.
"""
from __future__ import annotations
from typing import Union

import re
from pathlib import Path
from typing import Optional

import pandas as pd

from pycensus.cache import default_cache_dir
from pycensus.clients.ine._http import download

BASE = "http://www.pmome.es/castello/"
MODE_GROUP = {"A pie": "walk", "Bicicleta propia": "bicycle", "Bicicleta pública": "bicycle", "Bus discrecional": "bus", "Bus interurbano": "bus", "Bus metropolitano": "bus",
              "Bus urbano Castellón": "bus", "Bus Urbano de Vila-real": "bus", "Bus Urbano de Almassora": "bus", "Cabify u otros": "taxi", "Cercanías Renfe": "rail",
              "Renfe Regional/Larga distancia": "rail", "Taxi": "taxi", "TRAM": "tram", "Coche como acompañante": "car", "Coche como conductor": "car", "Furgoneta/camión": "car",
              "Moto como acompañante": "motorcycle", "Moto como conductor": "motorcycle"}
TRANSIT = ("bus", "rail", "tram")
#: file token -> municipality (the name in the workbook's RESUMEN sheet is wrong in the Almassora file, which says Borriol)
MUNICIPALITY = {"ALCORA": "Alcora, l'", "ALMAZORA": "Almazora/Almassora", "LES-ALQUERIES": "Alquerías del Niño Perdido", "BENICASSIM": "Benicasim/Benicássim", "BETXI": "Betxí",
                "BORRIANA": "Borriana/Burriana", "BORRIOL": "Borriol", "CASTELLON": "Castellón de la Plana/Castelló de la Plana", "NULES": "Nules", "ONDA": "Onda",
                "OROPESA": "Oropesa del Mar/Orpesa", "SANTJOAN": "Sant Joan de Moró", "VILAREAL": "Vila-real", "VILAVELLA": "Vilavella, la"}


def _dir(cache_dir: Optional[str]) -> Path:
    d = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "pmome_castello"
    d.mkdir(parents=True, exist_ok=True)
    return d


def files(cache_dir: Optional[str] = None) -> list:
    """File names of the municipality workbooks, read from the survey's page."""
    page = download(BASE, _dir(cache_dir) / "index.html")
    return sorted(set(re.findall(r"downloads/(890_RESUMEN_EDM_[^\"']+\.xlsx)", Path(page).read_text(errors="ignore"))))


def parse_workbook(path: Union[str, Path], municipality: Optional[str] = None) -> dict:
    """``{"municipality", "persons", "trips", "<mode group>": trips ...}`` of one municipality workbook (the *RESUMEN*, *Muestra* and *Viajes* sheets)."""
    x = pd.ExcelFile(path)
    res = x.parse("RESUMEN", header=None)
    name = municipality or next(str(r[2]) for r in res.values.tolist() if str(r[1]).strip().upper().startswith("MUNICIPIO"))
    v = x.parse("Viajes", header=None)
    start = next(i for i, c in enumerate(v[0].astype(str)) if str(c).startswith("4.7.1"))
    out = {"municipality": name, "persons": None}
    muestra = x.parse("Muestra", header=None).values.tolist()
    short = name.split("/")[0].strip().lower()   # the Muestra sheet names the municipalities the same way
    for r in muestra:
        if r[1] is not None and str(r[1]).split("/")[0].strip().lower() == short and isinstance(r[2], (int, float)):
            out["persons"] = float(r[2])
    groups: dict = {}
    for r in v.iloc[start:start + 40].values.tolist():
        strings = [c for c in r if isinstance(c, str) and c.strip()]
        label = next((s.strip() for s in reversed(strings) if s.strip() in MODE_GROUP), None)
        nums = [c for c in r if isinstance(c, (int, float)) and c == c]
        if label and len(nums) >= 6:
            groups[MODE_GROUP[label]] = groups.get(MODE_GROUP[label], 0.0) + float(nums[4])   # the fifth number: all trips (not obligatory, obligatory, total)
        if str(r[1]).strip() == "Total general" or "Total general" in strings:
            out["trips"] = float(nums[4])
            break
    out.update(groups)
    return out


def municipalities(cache_dir: Optional[str] = None) -> pd.DataFrame:
    """One row per municipality: ``municipality``, ``persons`` (sample), ``trips`` (weighted), a column per mode group and ``share_<group>``, ``share_transit``.

    Args:
        cache_dir: Cache folder; None = the pycensus cache.
    """
    rows = []
    for f in files(cache_dir):
        token = re.sub(r"^890_RESUMEN_EDM_\d+|\.xlsx$", "", f)
        rows.append(parse_workbook(download(BASE + "downloads/" + f, _dir(cache_dir) / f), MUNICIPALITY.get(token)))
    d = pd.DataFrame(rows).fillna({g: 0.0 for g in set(MODE_GROUP.values())}).set_index("municipality")
    for g in sorted(set(MODE_GROUP.values())):
        d[f"share_{g}"] = d[g] / d["trips"]
    d["share_transit"] = d[[f"share_{g}" for g in TRANSIT]].sum(axis=1)
    return d
