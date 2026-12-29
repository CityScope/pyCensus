import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

from pycensus.geometry import metro_areas as ma


def test_europe(tmp_path):
    box = lambda x: shapely.geometry.mapping(shapely.box(x, 40, x + 1, 41))   # noqa: E731
    feats = [{"type": "Feature", "properties": {"CNTR_CODE": c, "URAU_CATG": k, "URAU_CODE": n, "URAU_NAME": n}, "geometry": box(x)} for c, k, n, x in
             (("ES", "F", "A", 0), ("ES", "C", "city", 0), ("PT", "F", "P", 2), ("EL", "F", "G", 4))]
    (tmp_path / ma.URAU).write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    u = gpd.GeoDataFrame({"GEOID": ["1", "2"]}, geometry=[shapely.box(0.2, 40.2, 0.4, 40.4), shapely.box(2.2, 40.2, 2.4, 40.4)], crs=4326)
    assert ma.members(u, "spain", str(tmp_path)) == {"areas": {"A": "A"}, "members": {"1": "A"}}
    if (Path(ma.__file__).parents[1] / "census_units" / "regions" / "greece").is_dir():          # Eurostat's code of Greece is not the ISO one
        assert list(ma.functional_urban_areas("GRC", str(tmp_path))["code"]) == ["G"]


def test_us(tmp_path):
    t = pd.DataFrame({"CBSA Code": ["1", "2"], "CBSA Title": ["Big", "Small"], "Metropolitan/Micropolitan Statistical Area": ["Metropolitan Statistical Area", "Micropolitan Statistical Area"],
                      "FIPS State Code": ["25", "25"], "FIPS County Code": ["001", "003"]})
    with pd.ExcelWriter(tmp_path / ma.CBSA) as x:
        t.to_excel(x, index=False, startrow=2)
    u = gpd.GeoDataFrame({"GEOID": ["25001", "25003"]}, geometry=[shapely.Point(0, 0)] * 2, crs=4326)
    assert ma.members(u, "US", str(tmp_path)) == {"areas": {"1": "Big"}, "members": {"25001": "1"}}
    assert len(ma.us_delineation(cache_dir=str(tmp_path))) == 2
