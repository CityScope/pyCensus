"""Topic views: columns split by topic, one source request for several topics, several years."""
import importlib
import json
import sys
import types

import pandas as pd
import pytest

from pycensus import naming
from pycensus.topic_view import TopicView, load_topics

DOMAINS = ("demography", "society", "economy", "transport", "land")


@pytest.mark.parametrize("domain", DOMAINS)
def test_schema_tree_of_every_domain_is_valid(domain):
    for topic in sorted((naming.ROOT / domain).iterdir()):
        if topic.is_dir() and topic.name != "__pycache__":
            assert naming.validate(topic) == [], topic


def test_every_view_column_is_in_exactly_one_topic_of_its_source():
    seen: dict[tuple, str] = {}
    for d in naming.downloader_dirs():
        j = json.loads((d / "schema.json").read_text())
        if not isinstance(j, dict) or "client" not in j:
            continue
        for c in naming.load_columns(d / "schema.json"):
            key = (j["client"], c)
            assert key not in seen, (key, seen[key], d)
            seen[key] = str(d)
    assert seen


@pytest.fixture()
def fake_clients(monkeypatch, tmp_path):
    calls = []

    def make(name, cols):
        mod = types.ModuleType(name)

        def load(aoi=None, year="latest", features=None):
            calls.append((name, year, None if features is None else sorted(features)))
            return pd.DataFrame({"GEOID": ["1", "2"], **{c: [1.0, 2.0] for c in cols if features is None or c in features}})

        mod.load = load
        monkeypatch.setitem(sys.modules, name, mod)

    make("fake_client_a", ["population", "medianAge", "income"])
    make("fake_client_b", ["cars"])
    return calls


def _view(tmp_path, client, cols, all_cols):
    import json

    f = tmp_path / f"{client}_{'_'.join(cols)}.json"
    f.write_text(json.dumps({"source_features": all_cols, "features": [{"feature_name": c} for c in cols]}))
    return TopicView(client, f)


def test_view_keeps_only_its_columns(fake_clients, tmp_path):
    a = ["population", "medianAge", "income"]
    pop = _view(tmp_path, "fake_client_a", ["population", "medianAge"], a)
    out = pop.load()
    assert list(out.columns) == ["GEOID", "population", "medianAge"] or set(out.columns) == {"GEOID", "population", "medianAge"}


def test_two_topics_of_one_source_make_one_request(fake_clients, tmp_path):
    a = ["population", "medianAge", "income"]
    pop = _view(tmp_path, "fake_client_a", ["population"], a)
    inc = _view(tmp_path, "fake_client_a", ["income"], a)
    out = load_topics([pop, inc])
    assert len(fake_clients) == 1 and fake_clients[0][2] == ["income", "population"]
    assert set(out.columns) == {"GEOID", "population", "income"}


def test_two_sources_are_joined_on_geoid(fake_clients, tmp_path):
    pop = _view(tmp_path, "fake_client_a", ["population"], ["population", "medianAge", "income"])
    cars = _view(tmp_path, "fake_client_b", ["cars"], ["cars"])
    out = load_topics([pop, cars])
    assert len(fake_clients) == 2 and {"population", "cars"} <= set(out.columns) and len(out) == 2


def test_several_years_stack_with_a_year_column(fake_clients, tmp_path):
    pop = _view(tmp_path, "fake_client_a", ["population"], ["population", "medianAge", "income"])
    out = pop.load(year=[2019, 2023])
    assert sorted(out["year"].unique()) == [2019, 2023] and len(out) == 4
    assert [c[1] for c in fake_clients] == [2019, 2023]


def test_real_acs5_view_modules_import_and_list_their_columns():
    emp = importlib.import_module("pycensus.economy.employment.regions.usa.acs5")
    pop = importlib.import_module("pycensus.demography.population.regions.usa.acs5")
    assert "laborForce" in emp.FEATURES and "laborForce" not in pop.FEATURES and "population" in pop.FEATURES
