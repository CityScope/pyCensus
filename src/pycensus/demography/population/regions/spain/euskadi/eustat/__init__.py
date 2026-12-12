"""Population: Euskadi municipal population (via Eurostat/GISCO LAU 2021) (3 columns).

A view of :mod:`pycensus.clients.eustat.eustat` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.eustat.eustat", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
