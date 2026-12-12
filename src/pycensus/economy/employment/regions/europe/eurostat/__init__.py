"""Employment: Eurostat regional statistics (dissemination API, NUTS 2 / NUTS 3) (2 columns).

A view of :mod:`pycensus.clients.eurostat.eurostat` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.eurostat.eurostat", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
