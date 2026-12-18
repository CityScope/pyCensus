"""One column per name in the three scopes."""
from pycensus import naming, resolve

D = {d.name: d for d in naming.downloader_dirs("demography", "population")}


def pick(*names):
    return [D[n] for n in names]


def test_source_scope_keeps_every_column_prefixed():
    p = resolve.plan(pick("acs5"), "source")
    assert all(k.startswith("acs5_") for k in p)
    assert "acs5_population" in p


def test_country_scope_joins_same_named_columns_of_two_sources():
    p = resolve.plan([D["acs5"], D["acs1"]], "country")
    assert {c.source for c in p["population"]} == {"acs5", "acs1"}
    assert "population" in resolve.duplicates(p)


def test_global_scope_has_global_names_only_and_worldwide_keep_source():
    import json

    glob = {f["feature_name"] for f in json.loads((naming.ROOT / "census" / "global_schema.json").read_text())}
    p = resolve.plan(pick("acs5", "worldpop"), "global")
    assert set(p) <= glob
    assert "worldpop_population" in p and "population" in p


def test_universes_are_hidden_unless_asked():
    toronto = [d for d in naming.downloader_dirs("demography", "population") if d.name == "neighbourhood_profiles"]
    hidden = resolve.plan(toronto, "country")
    shown = resolve.plan(toronto, "country", universes=True)
    assert not any(k.endswith("_universe") for k in hidden) and any(k.endswith("_universe") for k in shown)
