"""The <domain>/<topic>/<worldwide|regions>/<region>/[<subregion>/]<downloader> layout, its schema tree and the old import paths."""
import json

import pytest

from pycensus import naming


def test_downloaders_sit_at_the_fixed_depth():
    for d in naming.downloader_dirs():
        parts = d.relative_to(naming.ROOT).parts
        assert parts[0] in naming.DOMAINS and parts[2] in naming.SCOPES, parts


@pytest.mark.parametrize("topic", [("society", "elections"), ("society", "ethnocultural")])
def test_schema_tree_is_valid(topic):
    assert naming.validate(naming.ROOT / topic[0] / topic[1]) == []


def test_every_column_states_if_it_is_a_count_or_an_estimate():
    for d in naming.downloader_dirs():
        for c, m in naming.load_columns(d / "schema.json").items():
            assert m.get("measurement") in naming.MEASUREMENTS, (d.name, c)


def test_names_resolve_from_source_to_country():
    spain = naming.ROOT / "society/elections/regions/spain/infoelectoral"
    m = naming.to_country(spain)
    assert m["elec_national_2023_left_share"] == "national_left_block_share"
    usa = naming.to_country(naming.ROOT / "society/elections/regions/usa/medsl")
    assert usa["2016_president_democrat_share"] == "national_left_block_share"
    assert "elec_national_2023_eaj_pnv_share" not in m       # party columns have no common equivalent
    hamburg = naming.to_country(naming.ROOT / "society/elections/regions/germany/hamburg/wahlen_hamburg")
    assert "national_left_block_share" in hamburg.values()


def test_source_schema_finds_a_downloader_by_country_and_name():
    assert naming.source_schema("usa", "lodes_wac").parent.name == "lodes_wac"
    assert naming.source_schema("spain", "infoelectoral").parent.name == "infoelectoral"


def test_names_map_up_to_country_and_global():
    d = naming.ROOT / "demography/population/regions/spain/ine"
    assert naming.to_global(d).get("population") == "population"
    eus = naming.ROOT / "demography/population/regions/spain/euskadi/eustat_municipal"
    country = naming.to_country(eus)                    # through the part (euskadi) up to the Spain schema
    assert country["femalePopulation"] == "femalePopulation"
    assert naming.to_global(eus)["femalePopulation"] == "femalePopulation"
    assert not (naming.ROOT / "demography/population/schema.json").exists()      # no topic or regions group above the countries


def test_worldwide_products_keep_their_source_in_the_global_name():
    for d in naming.downloader_dirs():
        if "worldwide" not in d.relative_to(naming.ROOT).parts:
            continue
        source = json.loads((d / "schema.json").read_text())["source"]
        for col, glob in naming.to_global(d).items():
            assert glob.startswith(f"{source}_"), (d.name, col, glob)


def test_europe_wide_products_keep_their_source_in_the_global_name():
    for d in naming.downloader_dirs():
        if "europe" not in d.relative_to(naming.ROOT).parts:
            continue
        for col, glob in naming.to_global(d).items():
            assert glob.startswith(f"{d.name}_"), (d.name, col, glob)


def test_data_types_are_known_and_accurate_models_say_why():
    for d in naming.downloader_dirs():
        for c, m in naming.load_columns(d / "schema.json").items():
            if m.get("data_type"):
                assert m["data_type"] in ("real", "survey", "accurate_model", "model"), (d.name, c)
            if m.get("data_type") == "accurate_model":
                assert m.get("accuracy_reason"), (d.name, c)


def test_no_schema_lists_what_is_below_it():
    def keys(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield k
                yield from keys(v)
        elif isinstance(o, list):
            for v in o:
                yield from keys(v)
    for p in naming.ROOT.glob("*/*/*/**/schema.json"):
        if p.relative_to(naming.ROOT).parts[0] in naming.DOMAINS:
            ks = set(keys(json.loads(p.read_text())))
            assert "children" not in ks, p
