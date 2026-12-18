"""Mean yearly income per person by country (World Bank open data, no key): GNI per capita in current international dollars at PPP (``NY.GNP.PCAP.PP.CD``).

    from pycensus.economy.income.worldwide.world_bank import income
    income(["ESP", "USA"])      # {"ES": 57920, "US": 85270}
"""
from __future__ import annotations

from typing import Dict, Sequence

from pycensus._http import fetch
from pycensus.economy.prices.worldwide.world_bank import ISO3_TO_2, _latest

API = "https://api.worldbank.org/v2/country/{}/indicator/{}?format=json&per_page=500&date={}"


def income(countries: Sequence[str] = tuple(ISO3_TO_2), years: str = "2021:2024") -> Dict[str, float]:
    """Mean yearly income per person of each country (``{ISO 3166 alpha-2: international dollars at PPP}``).

    Args:
        countries: ISO 3166 alpha-3 codes.
        years: Years to look in (``first:last``); the latest with a value is used.
    """
    return {ISO3_TO_2.get(k, k): round(v[1]) for k, v in _latest(countries, "NY.GNP.PCAP.PP.CD", years).items()}
