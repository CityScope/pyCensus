import json

from pycensus.transport.mobility.regions.spain.madrid import edm2018


def test_zones_reads_the_cached_feature_service(tmp_path):
    d = tmp_path / "spain" / "madrid_edm2018"
    d.mkdir(parents=True)
    feat = lambda z, c, x: {"type": "Feature", "properties": {"FID": c, "D_R": " ", "CD_ZT1259": c, "ZT1259": z},
                            "geometry": {"type": "Polygon", "coordinates": [[[x, 40.0], [x + 0.01, 40.0], [x + 0.01, 40.01], [x, 40.01], [x, 40.0]]]}}
    (d / "zt1259.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [feat("002-001", 855, -3.7), feat("005-024A", 9, -3.6)]}))
    z = edm2018.zones(str(tmp_path))
    assert z["zone"].tolist() == ["002-001", "005-024A"] and z["code"].tolist() == [855, 9] and z.crs.to_epsg() == 4326
