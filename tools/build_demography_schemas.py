"""Tag the demography downloaders' columns with ``measurement`` and ``subtopic`` (WorldPop and GBA population models; the census sources follow with the source split).

    python tools/build_demography_schemas.py

Idempotent.
"""
from __future__ import annotations

import json

from build_economy_schemas import PKG, _first

DEM = PKG / "demography"
META = {  # downloader dir -> (measurement, {regex: subtopic}, {regex: measurement override})
    "population/worldwide/worldpop": ("model", {r".": "population_model"}, {}),
    "population/worldwide/gba": ("model", {r"estimation": "model_vs_census", r"^(building|builtFloor)": "building_stock", r".": "population_model"},
                                 {r"(over|under)estimation": "derived"}),
}

if __name__ == "__main__":
    for rel, (default, subs, over) in META.items():
        f = DEM / rel / "schema.json"
        j = json.loads(f.read_text())
        for x in (j["features"] if isinstance(j, dict) else j):
            x["measurement"] = _first(over, x["feature_name"]) or default
            x["subtopic"] = _first(subs, x["feature_name"])
        f.write_text(json.dumps(j, indent=1, ensure_ascii=False) + "\n")
    from pycensus.schema_types import fill_all
    fill_all()
