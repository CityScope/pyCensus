"""INE Urban Indicators (Indicadores Urbanos, the Spanish Urban Audit): share of commuting trips by car, on foot and by public transport, and the
mean commuting time, for about 126 municipalities (the larger cities). Table 69334 holds the years 2010-2014 and 2021; the 2021 values come from
the Census 2021. A municipal figure, not sub-municipal: INE publishes no commuting mode below the municipality (the Census 2021 section API, SDC21,
has no transport variable).

    from pycensus.transport.mobility.regions.spain import ine_urban
    ine_urban.municipalities()          # {municipality name as INE writes it: {2021: {"transit_share", "car_share", "walk_share", "minutes"}, ...}}
    ine_urban.municipalities(year=2021) # one year: {name: {"transit_share", ...}}
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Optional

import pandas as pd

URL = "https://www.ine.es/jaxiT3/files/t/csv_bd/{t}.csv"
TABLE = 69334
INDICATORS = {"Porcentaje de desplazamientos al trabajo en coche (Porcentaje)": "car_share",
              "Porcentaje de desplazamientos al trabajo a pie (Porcentaje)": "walk_share",
              "Porcentaje de desplazamientos al trabajo en transporte público (Porcentaje)": "transit_share",
              "Duración media del desplazamiento al trabajo (Minutos)": "minutes"}


def _cache(cache_dir: Optional[str]) -> Path:
    from pycensus.cache import default_cache_dir

    d = (Path(cache_dir) if cache_dir else Path(default_cache_dir())) / "spain" / "ine_urban"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _table(cache_dir: Optional[str] = None) -> pd.DataFrame:
    """The table as downloaded (tab separated; the ine.es certificate chain needs ``pycensus.clients.ine._http``)."""
    f = _cache(cache_dir) / f"urban_{TABLE}.csv"
    if not f.is_file():
        from pycensus.clients.ine import _http

        r = _http.get(URL.format(t=TABLE), timeout=180)
        r.raise_for_status()
        f.write_bytes(r.content)
    return pd.read_csv(io.BytesIO(f.read_bytes()), sep="\t", dtype=str)


def municipalities(year: Optional[int] = None, cache_dir: Optional[str] = None) -> dict:
    """Commuting figures of the municipalities with data (both sexes).

    Args:
        year: One year (2010-2014 or 2021); ``None`` = every year.
        cache_dir: Cache folder; ``None`` = the pycensus cache.

    Returns:
        ``{municipality: {year: figures}}``, or ``{municipality: figures}`` for one ``year``; shares are 0-1, ``minutes`` the mean time.
    """
    d = _table(cache_dir)
    d = d[(d["Sexo"] == "Total") & d["Municipios"].notna() & d["Indicadores"].isin(INDICATORS)]
    d = d.assign(v=pd.to_numeric(d["Total"].str.replace(".", "", regex=False).str.replace(",", ".", regex=False), errors="coerce")).dropna(subset=["v"])
    if year is not None:
        d = d[d["Periodo"] == str(year)]
    out: dict = {}
    for (name, per), g in d.groupby(["Municipios", "Periodo"]):
        fig = {INDICATORS[i]: (round(v / 100, 4) if INDICATORS[i].endswith("share") else float(v)) for i, v in zip(g["Indicadores"], g["v"])}
        if year is None:
            out.setdefault(name, {})[per] = fig
        else:
            out[name] = fig
    return out
