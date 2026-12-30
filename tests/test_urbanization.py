import numpy as np
import geopandas as gpd
import pytest
from shapely.geometry import box

rasterio = pytest.importorskip("rasterio")

from pycensus.land import urbanization as u


@pytest.fixture()
def cache(tmp_path):
    """A 20 x 20 km synthetic SMOD grid (Mollweide, 1 km cells) with a core of urban centre, a ring of suburban and rural elsewhere."""
    from pyproj import Transformer
    from rasterio.transform import from_origin

    x0, y0 = Transformer.from_crs("EPSG:4326", "ESRI:54009", always_xy=True).transform(2.0, 41.0)
    a = np.full((20, 20), 11, np.int16)
    a[8:12, 8:12] = 21
    a[9:11, 9:11] = 30
    d = tmp_path / "land" / "ghsl_smod"
    d.mkdir(parents=True)
    with rasterio.open(d / "GHS_SMOD_E2020_fake.tif", "w", driver="GTiff", height=20, width=20, count=1, dtype="int16", crs="ESRI:54009",
                       transform=from_origin(x0 - 10000, y0 + 10000, 1000, 1000)) as dst:
        dst.write(a, 1)
    return str(tmp_path), (x0, y0)


def test_load_sample_and_polygon_resolution(cache):
    from pyproj import Transformer

    root, (x0, y0) = cache
    lon, lat = Transformer.from_crs("ESRI:54009", "EPSG:4326", always_xy=True).transform(x0, y0)
    g = u.load((lon - 0.2, lat - 0.2, lon + 0.2, lat + 0.2), root)
    assert set(g.cls) == {1, 2, 4} and len(g) == 400
    assert u.sample([lon], [lat], root).tolist() == [4]
    assert u.simple_class([11, 21, 22, 23, 30, 10]).tolist() == [1, 2, 3, 3, 4, 0]
    polys = gpd.GeoDataFrame(geometry=[box(lon - 0.003, lat - 0.003, lon + 0.003, lat + 0.003), box(lon - 0.2, lat - 0.2, lon + 0.2, lat + 0.2)], crs=4326)
    lab = u.polygon_resolution(polys, root)
    assert lab[0] == 3 and lab[1] == 0    # the centre polygon holds at most two cells that count (high); the whole box is far above 100 km2 (very low)
