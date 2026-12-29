"""Barcelona area, Enquesta de Mobilitat en dia Feiner (EMEF, ATM / Idescat / Institut Metropoli): public-use microdata of the displacements of the residents (16+) of the SIMMB.

Open CSV files, no key, published by the Observatori de la Mobilitat a Catalunya: https://www.omc.cat/en/w/enquesta-emef (2018-2025, one displacements file and one
individuals file per year plus the variable dictionary). The server answers browser-like requests only (see ``clients.ine._http.download``).

    from pycensus.transport.mobility.regions.spain.barcelona import emef
    emef.trips(2024)                       # one row per displacement: mode, distance bin, duration, origin / destination zone, weights
    emef.speed_by_mode_distance(2024)      # trips, median speed per (mode, distance bin)
    emef.mode_shares(2024, by="metro")     # share of each mode in the displacements of the residents of each metropolitan zone (or ``comarca``)

What the files hold: the mode (25 groups, ``V03G_R1``), the duration in minutes (``V03F``), the orthodromic distance only as 7 bins (``DISTANCIA_ORTO_REC_R1``: <0.5,
0.5-2, 2-5, 5-10, 10-50, 50-100, >100 km), the metropolitan zone and the comarca of origin, destination and residence, the lifting factor ``PESAIX``. No municipality and no
zones below the comarca. Speeds use the middle of the distance bin (door to door). Same quantities exist nationally in MITMA (``mitma_*`` columns): below the national
level both are shown with their source as a prefix, at national level MITMA is used (``speeds.pick_resolution``).
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import pandas as pd

from pycensus.cache import default_cache_dir
from pycensus.clients.ine._http import download
from pycensus.transport.mobility.regions.spain.speeds import summarise

BASE = "https://www.omc.cat/documents/662112/"
FILES = {
    2018: "777519/Microdades+%C3%9As+p%C3%BAblic_EMEF2018_Despla%C3%A7aments.csv",
    2019: "777519/Microdades+%C3%9As+p%C3%BAblic_EMEF2019_Despla%C3%A7aments.csv",
    2020: "777519/Microdades+%C3%9As+p%C3%BAblic_EMEF2020_Despla%C3%A7aments.csv",
    2021: "0/Microdades+%C3%9As+p%C3%BAblic_EMEF2021_Despla%C3%A7aments+%281%29.csv",
    2022: "0/Microdades+%C3%9As+p%C3%BAblic_EMEF2022_Despla%C3%A7aments.csv",
    2023: "1628687/Microdades+%C3%9As+p%C3%BAblic_EMEF2023_Despla%C3%A7aments.csv",
    2024: "2084848/Microdades_OMC_Despl_EMEF2024.csv",
    2025: "2927047/Microdades_OMC_Despl_EMEF2025.csv",
}
VERIFIED_YEARS = (2024,)   # column names checked against the dictionary; other years: check the dictionary first (it has changed between editions)
MODE_OF_R1 = {0: "walk", 1: "walk", 2: "bicycle", 3: "bus", 4: "bus", 5: "metro", 6: "tram", 7: "rail", 8: "rail", 9: "bus", 10: "bus", 11: "bus", 12: "taxi", 13: "rail",
              14: "car", 15: "car", 16: "motorcycle", 17: "motorcycle", 18: "motorcycle", 19: "motorcycle", 20: "van_truck", 21: "van_truck", 22: "other", 23: "other", 24: "other"}
TRANSIT = ("bus", "metro", "tram", "rail")
BIN_OF_CODE = {1: "0-0.5", 2: "0.5-2", 3: "2-5", 4: "5-10", 5: "10-50", 6: ">50", 7: ">50"}
KM_OF_CODE = {1: 0.25, 2: 1.25, 3: 3.5, 4: 7.5, 5: 25.0, 6: 75.0, 7: 150.0}   # middle of each distance bin (the 50-100 and >100 km bins are merged in the public bins)
PURPOSE_OF_R1 = {1: "home", 2: "work", 3: "personal"}      # V03A_R1: the way home, work or study, everything else
METRO_ZONE = {1: "Barcelona", 2: "Resta 1a corona", 3: "Resta AMB", 4: "Resta RMB", 5: "Resta SIMMB", 6: "Fora SIMMB"}
WEIGHT = "PESAIX"
#: the survey's comarca codes (its own numbering, alphabetical) of the comarques it covers whole
COMARCA = {3: "Alt Penedès", 6: "Anoia", 7: "Bages", 11: "Baix Llobregat", 13: "Barcelonès", 14: "Berguedà", 17: "Garraf", 21: "Maresme", 22: "Moianès", 25: "Osona", 41: "Vallès Occidental", 42: "Vallès Oriental"}
MUNICIPALITIES = "https://analisi.transparenciacatalunya.cat/resource/9aju-tpwc.csv?$limit=5000"     # Generalitat de Catalunya, municipalities with their comarca


def trips(year: int = 2024, cache_dir: Optional[str] = None) -> pd.DataFrame:
    """One row per displacement of the survey ``year``.

    Args:
        year: Edition (``FILES``); ``VERIFIED_YEARS`` have been checked against their dictionary.
        cache_dir: Cache folder; None = the pycensus cache.

    Returns:
        ``person, mode, transit, bin, km (middle of the bin), hours, weight, origin_metro, destination_metro, residence_metro, residence_comarca, multimodal, purpose (home, work = work or study, personal)``.
    """
    d = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "barcelona_emef"
    f = download(BASE + FILES[year], d / f"emef{year}_desplacaments.csv")
    t = pd.read_csv(f, sep=";", decimal=",", encoding="utf-8-sig", dtype=str, low_memory=False)
    num = lambda c: pd.to_numeric(t[c].str.replace(",", ".", regex=False), errors="coerce")   # noqa: E731
    mode = num("V03G_R1").map(MODE_OF_R1)
    dist = num("DISTANCIA_ORTO_REC_R1")
    return pd.DataFrame({
        "person": t["ID"], "mode": mode, "transit": mode.isin(TRANSIT), "bin": dist.map(BIN_OF_CODE), "km": dist.map(KM_OF_CODE), "hours": num("V03F").where(num("V03F") < 999) / 60.0,
        "weight": num(WEIGHT), "origin_metro": num("CAMB_O1").map(METRO_ZONE), "destination_metro": num("CAMB_D1").map(METRO_ZONE),
        "residence_metro": num("CAMB").map(METRO_ZONE), "residence_comarca": num("COMARCA"), "multimodal": num("V03G_R5") == 2, "purpose": num("V03A_R1").map(PURPOSE_OF_R1),
    })


def speed_by_mode_distance(year: int = 2024, cache_dir: Optional[str] = None) -> pd.DataFrame:
    """Trips and median speed (door to door, km/h) per (mode, distance bin), weighted by the lifting factor; distance = middle of the bin.

    Args:
        year: Edition.
        cache_dir: Cache folder.
    """
    t = trips(year, cache_dir).dropna(subset=["mode", "km", "hours", "weight"])
    return summarise(t, "mode", "km", "hours", "weight", bin_col="bin", min_hours=1.0 / 60)


def mode_shares(year: int = 2024, by: str = "metro", cache_dir: Optional[str] = None) -> pd.DataFrame:
    """Share of each mode in the displacements of the residents of each metropolitan zone (``by="metro"``) or comarca (``"comarca"``).

    Args:
        year: Edition.
        by: ``metro`` or ``comarca``.
        cache_dir: Cache folder.

    Returns:
        One row per zone: ``trips`` (weighted), ``share_<mode>`` columns and ``share_transit``.
    """
    t = trips(year, cache_dir).dropna(subset=["mode", "weight"])
    key = "residence_metro" if by == "metro" else "residence_comarca"
    g = t.groupby([key, "mode"])["weight"].sum().unstack(fill_value=0.0)
    tot = g.sum(axis=1)
    out = g.div(tot, axis=0).add_prefix("share_")
    out["share_transit"] = out[[f"share_{m}" for m in TRANSIT if f"share_{m}" in out]].sum(axis=1)
    out.insert(0, "trips", tot)
    return out


def all_trips_ratio(year: int = 2024, cache_dir: Optional[str] = None) -> dict:
    """What a transit share of the way to work or study is multiplied by to be that of the trips of every purpose: ``{comarca: ratio}``, and ``Barcelona`` for the city (left out of its comarca).

    Both shares are transit / (transit + motorized) of the same residents: walking, cycling and other means are left out.

    Args:
        year: Edition.
        cache_dir: Cache folder.
    """
    t = trips(year, cache_dir).dropna(subset=["mode", "weight"])
    t = t[~t["mode"].isin(["walk", "bicycle", "other"])]
    zone = t["residence_comarca"].map(COMARCA).where(t["residence_metro"] != METRO_ZONE[1], METRO_ZONE[1])
    share = lambda x: (x["weight"] * x["transit"]).groupby(zone).sum() / x["weight"].groupby(zone).sum()   # noqa: E731
    return (share(t) / share(t[t["purpose"] == "work"])).to_dict()


def comarca_of_municipality(cache_dir: Optional[str] = None) -> dict:
    """``{INE municipality code (5 digits): comarca}`` of the comarques of :data:`COMARCA`.

    Args:
        cache_dir: Cache folder.
    """
    d = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "barcelona_emef"
    t = pd.read_csv(download(MUNICIPALITIES, d / "municipis_comarques.csv"), dtype=str)
    t["nom_comarca"] = t["nom_comarca"].replace("Lluçanès", "Osona")     # a comarca since 2023, part of Osona in the survey
    t = t[t["nom_comarca"].isin(COMARCA.values())]
    return dict(zip(t["codi"].str[:5], t["nom_comarca"]))
