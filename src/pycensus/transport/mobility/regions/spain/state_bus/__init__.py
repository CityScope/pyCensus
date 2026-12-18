"""Spanish state bus lines (servicios publicos regulares de viajeros de uso general por carretera, concessions ``VAC-nnn`` of the Ministry of Transport):
passengers, passenger-km, vehicle-km and revenue per concession and quarter, 2017-2024.

Source: https://www.transportes.gob.es/transporte-terrestre/lineas-regulares-de-transporte-de-viajeros/datos-de-viajeros-de-los-servicios-publicos-de-transporte-de-viajeros-de-uso-general
(yearly PDF tables, read from the file; one concession is one (inter-regional) line with its branches).

    from pycensus.transport.mobility.regions.spain import state_bus
    state_bus.quarters(2024)      # one row per concession and quarter: passengers, passenger_km, vehicle_km, revenue_eur, mean_trip_km, occupancy
    state_bus.concessions(2024)   # one row per concession and year: the same sums and the derived columns
    state_bus.summary(2024)       # country totals and the weighted median of the mean trip length over the concessions

What the tables hold and do not hold: only sums per concession, so a *mean* trip length (passenger-km / passengers) and the mean occupancy (passenger-km / vehicle-km),
no trip lengths, no durations and therefore no speed, and no zones (the name of the line gives its end points). The weighted median is taken over concessions.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

import pandas as pd

from pycensus.cache import default_cache_dir
from pycensus.clients.ine._http import download
from pycensus.transport.mobility.regions.spain.speeds import weighted_median

BASE = "https://www.transportes.gob.es/recursos_mfom/comodin/recursos/"
FILES = {2024: "datos_viajeros_2024.pdf", 2023: "datosexplotacioncontrato_2023.pdf", 2022: "datosexplotacioncontrato_2022.pdf", 2021: "datos_2021.pdf",
         2020: "datos_2020.pdf", 2019: "datos_2019.pdf", 2018: "tabla_2018.pdf", 2017: "2017.pdf"}
QUARTERS = {"Primero": 1, "Segundo": 2, "Tercero": 3, "Cuarto": 4}
LINE = re.compile(r"^(VAC-\d+)\s*-\s*(.+?)\s+(Primero|Segundo|Tercero|Cuarto)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+(?:,\d+)?)\s*$")


def _num(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


def parse(text: str, year: int) -> pd.DataFrame:
    """Rows of the yearly table from the text of its PDF.

    Args:
        text: Text of the PDF (all pages).
        year: Year of the table.

    Returns:
        ``year, contract, line, quarter, passengers, passenger_km, vehicle_km, revenue_eur``.
    """
    rows = []
    lines = [x.strip() for x in text.splitlines()]
    merged = []
    for ln in lines:   # a long name wraps: "VAC-208 - MADRID-PAMPLONA ..." / "VALCARLOS ... Primero 44.215 ..." is one row
        if merged and merged[-1].startswith("VAC-") and not LINE.match(merged[-1]) and not ln.startswith("VAC-"):
            merged[-1] = merged[-1] + " " + ln
        else:
            merged.append(ln)
    for ln in merged:
        m = LINE.match(ln.strip())
        if m:
            rows.append({"year": year, "contract": m.group(1), "line": m.group(2).strip(), "quarter": QUARTERS[m.group(3)], "passengers": _num(m.group(4)),
                         "passenger_km": _num(m.group(5)), "vehicle_km": _num(m.group(6)), "revenue_eur": _num(m.group(7))})
    return pd.DataFrame(rows, columns=["year", "contract", "line", "quarter", "passengers", "passenger_km", "vehicle_km", "revenue_eur"])


def _pdf(year: int, cache_dir: Optional[str]) -> Path:
    d = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "state_bus"
    return download(BASE + FILES[year], d / FILES[year])


def _derive(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    d["mean_trip_km"] = d["passenger_km"] / d["passengers"].where(d["passengers"] > 0)
    d["occupancy"] = d["passenger_km"] / d["vehicle_km"].where(d["vehicle_km"] > 0)
    d["revenue_per_passenger_km"] = d["revenue_eur"] / d["passenger_km"].where(d["passenger_km"] > 0)
    return d


def quarters(year: int = 2024, cache_dir: Optional[str] = None) -> pd.DataFrame:
    """One row per concession and quarter of ``year`` (see ``parse``) plus ``mean_trip_km``, ``occupancy`` (passenger-km per vehicle-km) and ``revenue_per_passenger_km``.

    Args:
        year: 2017-2024.
        cache_dir: Cache folder; None = the pycensus cache.
    """
    import pdfplumber

    with pdfplumber.open(_pdf(year, cache_dir)) as pdf:
        text = "\n".join((p.extract_text() or "") for p in pdf.pages)
    return _derive(parse(text, year))


def concessions(year: int = 2024, cache_dir: Optional[str] = None) -> pd.DataFrame:
    """One row per concession and year: passengers, passenger-km, vehicle-km and revenue summed over the quarters, with the derived columns.

    Args:
        year: 2017-2024.
        cache_dir: Cache folder.
    """
    q = quarters(year, cache_dir)
    g = q.groupby(["year", "contract", "line"], as_index=False)[["passengers", "passenger_km", "vehicle_km", "revenue_eur"]].sum()
    return _derive(g)


def summary(year: int = 2024, cache_dir: Optional[str] = None) -> dict:
    """Totals of the state concessions in ``year``: passengers, passenger-km, vehicle-km, mean trip length, weighted mean and median of the concessions' mean trip length.

    Args:
        year: 2017-2024.
        cache_dir: Cache folder.
    """
    c = concessions(year, cache_dir)
    tot = c[["passengers", "passenger_km", "vehicle_km", "revenue_eur"]].sum()
    return {"year": year, "concessions": int(len(c)), **{k: float(v) for k, v in tot.items()}, "mean_trip_km": float(tot["passenger_km"] / tot["passengers"]),
            "median_concession_mean_trip_km": weighted_median(c["mean_trip_km"].to_numpy(), c["passengers"].to_numpy()), "occupancy": float(tot["passenger_km"] / tot["vehicle_km"])}
