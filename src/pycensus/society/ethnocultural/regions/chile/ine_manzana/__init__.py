"""Ethnocultural: INE Chile Censo 2024 block-level base (manzana-entidad) (4 columns).

A view of :mod:`pycensus.clients.ine_chile.ine.manzana` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.ine_chile.ine.manzana", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
