from pycensus.transport.mobility.regions.spain.valencia import pmus2013


def test_table_shares_are_consistent():
    t = pmus2013.table()
    assert len(t) > 150
    assert t["trips_weight"].gt(0).all()
    assert t["share_transit"].between(0, 0.6).all()
    assert (t[["walk", "bicycle", "car", "transit"]].sum(axis=1).sub(1).abs() < 0.01).all()


def test_zones_have_polygons_in_valencia():
    z = pmus2013.zones()
    t = pmus2013.table()
    assert len(z) == ((t["car"] >= pmus2013.READABLE) & (t["transit"] >= pmus2013.READABLE)).sum() < len(t)
    assert z.geometry.is_valid.all()
    x0, y0, x1, y1 = z.total_bounds
    assert -0.5 < x0 < x1 < -0.2 and 39.3 < y0 < y1 < 39.6
