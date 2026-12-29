"""Camp de Tarragona, daily mobility survey (EMQ, Observatori de la Mobilitat de Catalunya / ATM Camp de Tarragona, 2020): weekday trips by mode group for the main municipalities.

Open Excel file, no key: the survey page of the observatory (``Resultats - Desplaçaments feiner principals municipis - [1a onada].xlsx``). The vertical percentages of the
*Mode principal del desplaçament* block (not motorised / public / private) are given for the residents of the comarques and, as municipalities, Tarragona, Reus and Calafell.
Of these only Calafell is missing from the INE sources; the layer still holds all three (the common column takes the finest or best value per place).

    from pycensus.transport.mobility.regions.spain.tarragona import emq_camp_tarragona
    emq_camp_tarragona.municipalities()     # one row per municipality: share_transit (public), share_active (not motorised), share_private, trips
"""
from __future__ import annotations
from typing import Union

import re
from pathlib import Path
from typing import Optional

import pandas as pd

from pycensus.cache import default_cache_dir
from pycensus.clients.ine._http import download

PAGE = "https://omc.cat/en/web/observatori/w/emq-camptarragona-en"
BASE = "https://omc.cat"
FILE_TOKEN = "Despla%C3%A7aments+feiner+principals+municipis"   # the workday-trips workbook of the main municipalities (first wave)


#: names of the workbook that differ from the official municipal names (the article is left out)
NAMES = {"Vendrell": "El Vendrell", "Vila-Seca": "Vila-seca"}


def _dir(cache_dir: Optional[str]) -> Path:
    d = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "emq_camp_tarragona"
    d.mkdir(parents=True, exist_ok=True)
    return d


def workbook_url(cache_dir: Optional[str] = None) -> str:
    """Address of the workbook, read from the survey's page."""
    page = Path(download(PAGE, _dir(cache_dir) / "page.html")).read_text(errors="ignore")
    m = re.search(r'href="(/documents/[^"]*' + re.escape(FILE_TOKEN) + r'[^"]*?\.xlsx[^"]*)"', page)
    if not m:
        raise LookupError("the workbook of the main municipalities is not linked on the survey page")
    return BASE + m.group(1).replace("&amp;", "&")


def parse(path: Union[str, Path]) -> pd.DataFrame:
    """The mode block of the workbook: one row per municipality with ``trips`` (weekday trips of its residents), ``share_active``, ``share_transit`` and ``share_private``."""
    rows = pd.read_excel(path, header=None).values.tolist()
    head = next(i for i, r in enumerate(rows) if str(r[3]).strip() == "TOTAL")
    first = next(c for c, v in enumerate(rows[head - 1]) if str(v).startswith("Municipi de resid"))   # the municipalities are the columns from this label on
    base = next(r for r in rows[head + 1:head + 4] if str(r[0]).startswith("BASE"))
    start = next(i for i, r in enumerate(rows) if str(r[0]).startswith("Mode principal"))
    pick = {str(r[1]).strip(): r for r in rows[start:start + 3]}
    out = []
    for col in range(first, len(rows[head])):
        name = rows[head][col]
        if isinstance(name, str) and name.strip():
            out.append({"municipality": NAMES.get(name.strip(), name.strip()), "trips": float(base[col]), "share_active": float(pick["No motoritzat"][col]),
                        "share_transit": float(pick["Públic"][col]), "share_private": float(pick["Privat"][col])})
    return pd.DataFrame(out).set_index("municipality")


def municipalities(cache_dir: Optional[str] = None) -> pd.DataFrame:
    """One row per municipality (Tarragona, Reus, Calafell): ``trips``, ``share_active``, ``share_transit``, ``share_private``.

    Args:
        cache_dir: Cache folder; None = the pycensus cache.
    """
    return parse(download(workbook_url(cache_dir), _dir(cache_dir) / "emq_workday_main_municipalities.xlsx"))
