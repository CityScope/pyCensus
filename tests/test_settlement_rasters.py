import os

import numpy as np
import pytest
import rasterio
from pygeofeatures.clients.raster import write
from rasterio.transform import from_origin

from pycensus.land import urbanization
from pycensus.land.urbanization.worldwide.ghsl_built import loader as ghsl
from pycensus.land.urbanization.worldwide.wsf_evolution import loader as wsf

BOX = (-79.52, 8.96, -79.50, 9.01)


def test_tile_names():
    assert [u.rsplit("/", 1)[-1] for u in wsf._tiles(BOX)] == ["WSFevolution_v1_-80_8.tif"]
    assert ghsl._tiles((0.0, 0.0, 0.01, 0.01)) == [(9, 19), (10, 19)]


def test_ghsl_built_clips_cached_tiles(monkeypatch, tmp_path):
    tile = write(tmp_path / "tile.tif", np.full((1, 20, 20), 5.0, "float32"), from_origin(-80, 10, 0.1, 0.1), "EPSG:4326", -1)
    monkeypatch.setattr(ghsl, "zipped_tile", lambda url, member, folder: tile)
    out = urbanization.ghsl_built.download(BOX, tmp_path)
    with rasterio.open(out) as src:
        assert src.nodata == -1 and np.unique(src.read(1)).tolist() == [5.0]
    with pytest.raises(ValueError):
        urbanization.ghsl_built.download(BOX, tmp_path, epoch=2018)


def test_no_tile_is_an_error(monkeypatch, tmp_path):
    monkeypatch.setattr(wsf, "exists", lambda url: False)
    with pytest.raises(ValueError):
        urbanization.wsf_evolution.download(BOX, tmp_path)


@pytest.mark.live
@pytest.mark.skipif(os.environ.get("PTLOS_LIVE_TESTS") != "1", reason="network test")
def test_live_wsf(tmp_path):
    with rasterio.open(urbanization.wsf_evolution.download(BOX, tmp_path)) as src:
        assert src.read(1, masked=True).count() > 0
