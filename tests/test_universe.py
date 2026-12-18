"""Universe columns: naming, visibility on maps and the check of every schema in the package."""
import json
from pathlib import Path

from pycensus import naming, universe

ROOT = Path(naming.__file__).parent


def test_name_and_visibility():
    assert universe.name("age") == "age_universe"
    assert universe.is_universe("toronto_age_universe") and not universe.is_universe("population")
    assert universe.visible(["population", "age_universe", "x"]) == ["population", "x"]


def test_of_returns_relative_to():
    feats = [{"feature_name": "a", "relative_to": "age_universe"}, {"feature_name": "b"}]
    assert universe.of(feats, "a") == "age_universe" and universe.of(feats, "b") is None and universe.of(feats, "z") is None


def test_problems_detects_a_missing_universe_and_a_non_count():
    feats = [{"feature_name": "s", "relative_to": "gone", "type": "share"}, {"feature_name": "x_universe", "type": "share"}]
    assert len(universe.problems(feats)) == 2
    assert universe.problems([{"feature_name": "s", "relative_to": "population"}], ["population"]) == []


def test_every_source_schema_names_real_universes():
    glob = {f["feature_name"] for f in json.loads((ROOT / "census" / "global_schema.json").read_text())}
    sources = {}                                         # one source serves several topics: a universe may sit in the view of another topic
    for p in ROOT.glob("*/*/*/*/**/schema.json"):
        j = json.loads(p.read_text())
        feats = j.get("features") if isinstance(j, dict) else None
        if feats and isinstance(feats[0], dict) and "feature_name" in feats[0]:
            sources.setdefault(p.parent.name, []).append((p, feats))
    bad = []
    for views in sources.values():
        names = {f["feature_name"] for _, feats in views for f in feats} | glob
        for p, feats in views:
            bad += [f"{p.relative_to(ROOT)}: {m}" for m in universe.problems(feats, names)]
    assert not bad, bad[:10]
