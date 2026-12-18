"""Ethnocultural: Destatis GENESIS-Online (Fortschreibung des Bevoelkerungsstandes) (8 columns).

A view of :mod:`pycensus.clients.destatis.destatis` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.destatis.destatis", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
