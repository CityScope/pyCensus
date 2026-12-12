"""Population: Eurostat GISCO Local Administrative Units (municipalities) with population (2 columns).

A view of :mod:`pycensus.clients.eurostat.lau` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.eurostat.lau", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
