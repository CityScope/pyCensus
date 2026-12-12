"""Population: INE Padron Municipal (Cifras oficiales de poblacion) (3 columns).

A view of :mod:`pycensus.clients.ine.ine` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.ine.ine", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
