"""Names of the geometry levels as the maps show them (``pycensus.levels``)."""
import pytest

from pycensus import levels


def test_global_labels():
    assert levels.global_labels("spain")["region"] == "Autonomous community"
    assert levels.global_labels("germany")["subregion"] == "Kreis"
    assert levels.global_labels("usa")["subregion"] == "County"
    assert levels.level_label("tract", "usa") == levels.level_label("district", "usa") == "Census tract"
    assert levels.country_name("usa") == "United States"


@pytest.mark.skipif(not (levels.ROOT / "north_macedonia").is_dir(), reason="country not installed")
def test_country_name_of_two_words():
    assert levels.country_name("north_macedonia") == "North Macedonia"


@pytest.mark.parametrize("country", sorted(p.parent.name for p in levels.ROOT.glob("*/schema.json")))
def test_every_country_has_labels(country):
    labels = levels.global_labels(country)
    assert labels and all(v and "_" not in v for v in labels.values())


def test_country_key():
    assert {levels.country_key(c) for c in ("spain", "ES", "esp", "Spain")} == {"spain"}
    assert levels.country_key("us") == levels.country_key("United States") == "usa"
    assert levels.iso2("ESP") == "ES"
    with pytest.raises(ValueError):
        levels.country_key("atlantis")
