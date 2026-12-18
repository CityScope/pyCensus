"""Ethnocultural: INE Censo de Poblacion y Viviendas 2021 (Sistema de Difusion de los Censos - SDC21) (1 columns).

A view of :mod:`pycensus.clients.ine.censo2021` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.ine.censo2021", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
