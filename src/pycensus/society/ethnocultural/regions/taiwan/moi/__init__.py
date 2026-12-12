"""Ethnocultural: MOI RIS resident population by sex (現住人口數按性別、身分分), ODRP013 (5 columns).

A view of :mod:`pycensus.clients.moi.moi` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.moi.moi", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
