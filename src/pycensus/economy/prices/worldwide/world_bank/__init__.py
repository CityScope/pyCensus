"""Price level by country (World Bank open data, no key): the PPP conversion factor (``PA.NUS.PPP``) over the official exchange rate (``PA.NUS.FCRF``).

The US is 1; a country where things cost less than in the US at the exchange rate is below 1.

    from pycensus.economy.prices.worldwide.world_bank import price_level
    price_level(["ESP", "USA"])      # {"ES": 0.602, "US": 1.0}
"""
from __future__ import annotations

import json
from typing import Dict, Sequence

from pycensus._http import fetch

API = "https://api.worldbank.org/v2/country/{}/indicator/{}?format=json&per_page=500&date={}"
ISO3_TO_2 = {"USA": "US", "CAN": "CA", "MEX": "MX", "CHL": "CL", "ESP": "ES", "DEU": "DE", "ISR": "IL", "AND": "AD", "TWN": "TW", "FRA": "FR", "ITA": "IT", "GBR": "UK",
             "NLD": "NL", "PRT": "PT", "AUT": "AT", "BEL": "BE", "CHE": "CH", "SWE": "SE", "NOR": "NO", "DNK": "DK", "FIN": "FI", "IRL": "IE", "POL": "PL", "CZE": "CZ",
             "HUN": "HU", "GRC": "GR", "ROU": "RO", "BGR": "BG", "HRV": "HR", "SVK": "SK", "SVN": "SI", "LTU": "LT", "LVA": "LV", "EST": "EE", "LUX": "LU", "MLT": "MT", "CYP": "CY"}


def _latest(countries: Sequence[str], indicator: str, years: str) -> Dict[str, tuple]:
    """``{ISO3: (year, value)}`` of the latest year of ``years`` (``2021:2023``) with a value."""
    url = API.format(";".join(countries), indicator, years)
    out: Dict[str, tuple] = {}
    for x in json.loads(fetch(url))[1]:
        k = x["countryiso3code"]
        if x["value"] is not None and (k not in out or x["date"] > out[k][0]):
            out[k] = (x["date"], x["value"])
    return out


def price_level(countries: Sequence[str] = tuple(ISO3_TO_2), years: str = "2021:2023") -> Dict[str, float]:
    """Price level of each country against the US (``{ISO 3166 alpha-2: ratio}``; ``UK`` for the United Kingdom, as in the Transit Costs Project).

    Args:
        countries: ISO 3166 alpha-3 codes.
        years: Years to look in (``first:last``); the latest with both indicators is used.
    """
    ppp, fx = _latest(countries, "PA.NUS.PPP", years), _latest(countries, "PA.NUS.FCRF", years)
    return {ISO3_TO_2.get(k, k): round(ppp[k][1] / fx[k][1], 3) for k in ppp if k in fx and ppp[k][0] == fx[k][0]}
