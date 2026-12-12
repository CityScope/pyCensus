"""Population: INE Chile Censo 2017 - Division Politico Administrativa y Censal (5 columns).

A view of :mod:`pycensus.clients.ine_chile.ine` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.ine_chile.ine", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
