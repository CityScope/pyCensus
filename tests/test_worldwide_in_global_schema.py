"""The census global schema covers the worldwide columns (WorldPop, GBA) and the land use shares."""

import json
from pathlib import Path

import pycensus

PKG = Path(pycensus.__file__).resolve().parent


def test_census_worldwide_columns_are_global():
    glob = {f["feature_name"] for f in json.loads((PKG / "census" / "global_schema.json").read_text())}
    from pycensus.global_names import equivalents

    eq = equivalents()
    files = sorted((PKG / "demography" / "population" / "worldwide").glob("*/schema.json"))
    assert {f.parent.name for f in files} >= {"worldpop", "gba"}
    for f in files:
        d = json.loads(f.read_text())
        for feat in d["features"]:
            name = feat["feature_name"]
            assert name in glob or eq.get(f"{d['source']}_{name}") in glob, (f.name, name)


def test_landuse_names_are_global():
    from pygeofeatures import landuse

    glob = {f["feature_name"] for f in json.loads((PKG / "census" / "global_schema.json").read_text())}
    assert set(json.loads((Path(landuse.__file__).parent / "schema.json").read_text())) <= glob
