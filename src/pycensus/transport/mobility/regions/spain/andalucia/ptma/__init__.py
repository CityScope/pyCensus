"""Andalusia: transit share of the household mobility surveys published in the Regional Government's metropolitan transport plans (PTMA).

The numbers were read from the plans' PDF annexes and are kept in ``data/transit_share_municipal.csv`` (one row per municipality, with the plan, survey, source URL and table), because
the PDFs have no machine-readable form. Only the municipalities of a plan whose table lists a public-transport share per municipality are there (Jaen so far).

    from pycensus.transport.mobility.regions.spain.andalucia import ptma
    ptma.municipalities()                      # DataFrame: municipality, share_transit, population, survey, source (municipalities under 10,000 inhabitants)
    ptma.municipalities(max_population=None)   # all of them
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import pandas as pd

DATA = Path(__file__).resolve().parent / "data" / "transit_share_municipal.csv"
#: municipalities above this size need a finer source than the municipal value (district level)
MAX_POPULATION = 10_000


def table() -> pd.DataFrame:
    """The committed table, one row per (plan, municipality)."""
    return pd.read_csv(DATA, encoding="utf8")


def municipalities(max_population: Optional[int] = MAX_POPULATION) -> pd.DataFrame:
    """Municipal transit share of the plans' surveys.

    Args:
        max_population: Keep municipalities up to this population (the one of the plan's table); ``None`` keeps all.

    Returns:
        One row per municipality: ``share_transit`` (0-1), ``population``, ``plan``, ``survey``, ``survey_year``, ``source_url``, ``source_table``.
    """
    t = table()
    if max_population is not None:
        t = t[t["population"] <= max_population]
    return t.set_index("municipality")


MACROZONES = Path(__file__).resolve().parent / "data" / "transit_share_macrozone.csv"


def macrozones() -> pd.DataFrame:
    """The committed macrozone table of the Almería and Huelva plans: one row per macrozone with the mode shares of all trips (0-1) and the municipalities it groups."""
    return pd.read_csv(MACROZONES, encoding="utf8")


def macrozone_municipalities() -> pd.DataFrame:
    """The macrozone value given to each municipality of the macrozone (``share_transit``), indexed by municipality name. Coarse: a group of municipalities shares one value."""
    t = macrozones()
    rows = [{"municipality": m.strip(), "share_transit": r["transit"], "macrozone": r["macrozone"], "source_url": r["source_url"]} for _, r in t.iterrows() for m in r["municipalities"].split(";")]
    return pd.DataFrame(rows).set_index("municipality")
