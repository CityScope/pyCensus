"""Housing: Direccion General del Catastro INSPIRE Buildings (+ Gipuzkoa foral cadastre, B5M) (15 columns).

A view of :mod:`pycensus.clients.catastro` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.catastro", Path(__file__).parent / "schema.json", "load_attributes")
load = VIEW.load
FEATURES = VIEW.features
