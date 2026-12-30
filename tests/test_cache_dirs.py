"""Cache/data directory resolution: explicit > shared cache root (set / GEOHIERARCHY_CACHE_ROOT) > temp folder; never the CWD."""

from __future__ import annotations

import tempfile
from pathlib import Path

import geohierarchy.cache as ghc
from geohierarchy.cache import CACHE_ENV_VAR

from pycensus.cache import default_cache_dir, get_cache_dir, get_data_dir, get_worldpop_dir


def _reset(monkeypatch):
    monkeypatch.setattr(ghc, "_root", None)
    monkeypatch.delenv(CACHE_ENV_VAR, raising=False)


def test_default_is_temp_folder(monkeypatch):
    _reset(monkeypatch)
    root = Path(tempfile.gettempdir()) / "geohierarchy-cache"
    assert get_cache_dir("elections", create=False) == root / "pycensus" / "elections"
    assert default_cache_dir() == str(root / "pycensus")
    assert get_worldpop_dir(create=False) == root / "worldpop"   # shared with the other packages


def test_shared_root(monkeypatch, tmp_path):
    _reset(monkeypatch)
    monkeypatch.setenv(CACHE_ENV_VAR, str(tmp_path))
    assert get_cache_dir("elections") == tmp_path / "pycensus" / "elections"
    assert (tmp_path / "pycensus" / "elections").is_dir()  # created lazily on request
    assert get_data_dir("spain") == tmp_path / "pycensus" / "spain"
    ghc.set_cache_root(tmp_path / "set")
    assert get_data_dir("spain") == (tmp_path / "set").resolve() / "pycensus" / "spain"


def test_explicit_wins_and_is_unchanged(monkeypatch, tmp_path):
    _reset(monkeypatch)
    monkeypatch.setenv(CACHE_ENV_VAR, str(tmp_path / "env"))
    assert get_cache_dir("x", tmp_path / "explicit") == tmp_path / "explicit"
    assert get_data_dir("spain", str(tmp_path / "d")) == tmp_path / "d"


def test_no_cwd_pollution(monkeypatch, tmp_path):
    _reset(monkeypatch)
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    from pycensus.clients.catastro import loader as catastro
    from pycensus.land.housing.regions.usa.housing import loader as housing
    from pycensus.society.elections.common import default_elections_cache

    default_elections_cache()
    assert catastro._cache(None) == Path(tempfile.gettempdir()) / "geohierarchy-cache" / "pycensus" / "spain" / "raw" / "catastro"
    housing._raw(None)
    assert list(cwd.iterdir()) == []
