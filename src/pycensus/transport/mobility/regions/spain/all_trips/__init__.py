"""Spanish cities: mode shares of ALL trips (not only commuting) from the household mobility surveys whose results are only printed in reports.

``data/mode_shares.csv`` holds the values read from the PDFs, with the survey year, the address and the table of each: the capital cities of the metropolitan mobility observatory's
report, Las Palmas de Gran Canaria, and Palma with the other districts (comarques) and islands of the Balearics. The national sources (``ine_urban``, ``ecepov``) ask only for the trip to work or study.

    from pycensus.transport.mobility.regions.spain import all_trips
    all_trips.municipalities()     # share_transit, share_car, share_walk, share_active (0-1), survey_year, source_url, source_table, by municipality
    all_trips.table()              # also the Balearic groups of municipalities (level = macrozone)
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent / "data" / "mode_shares.csv"


def table() -> pd.DataFrame:
    """The committed table, one row per place."""
    return pd.read_csv(DATA, encoding="utf8")


def municipalities() -> pd.DataFrame:
    """The rows of one municipality, by its name. ``share_active`` is the walking share where the report gives no other active mode, and ``share_motorized`` the rest of the trips
    (cycling counts there for those cities, as in the commuting tables)."""
    t = table()
    t = t[t["level"] == "municipality"].set_index("place")
    t["share_active"] = t["share_active"].fillna(t["share_walk"])
    t["share_motorized"] = 1.0 - t["share_transit"] - t["share_active"]
    return t
