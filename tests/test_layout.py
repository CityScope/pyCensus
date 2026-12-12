"""The <domain>/<topic>/<worldwide|regions>/<region>/[<subregion>/]<downloader> layout, its schema tree and the old import paths."""
import importlib

import pytest

from pycensus import _legacy, naming


def test_old_module_paths_are_the_new_modules():
    for old, new in _legacy.MODULES.items():
        assert importlib.import_module(old) is importlib.import_module(new)


def test_legacy_files_exist_at_their_new_place():
    for old, new in _legacy.FILES.items():
        assert (naming.ROOT / new).is_file(), new
    assert naming.schema_file("spain", "elections").parent.name == "infoelectoral"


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


def test_names_resolve_from_source_to_common():
    spain = naming.ROOT / "society/elections/regions/spain/infoelectoral"
    m = naming.to_common(spain)
    assert m["elec_national_2023_left_share"] == "national_left_block_share"
    usa = naming.to_common(naming.ROOT / "society/elections/regions/usa/medsl")
    assert usa["2016_president_democrat_share"] == "national_left_block_share"
    assert "elec_national_2023_eaj_pnv_share" not in m       # party columns have no common equivalent
    hamburg = naming.to_common(naming.ROOT / "society/elections/regions/germany/hamburg/wahlen_hamburg")
    assert "national_left_block_share" in hamburg.values()


def test_legacy_key_of_moved_schema():
    assert naming.legacy_key(naming.schema_file("usa", "elections")) == "usa/elections_schema.json"


def test_economy_downloaders_moved_and_aliased():
    import importlib

    pairs = {
        "pycensus.clients.us_census.lodes_wac": "pycensus.economy.employment.regions.usa.lodes_wac",
        "pycensus.clients.ine_chile.casen": "pycensus.economy.poverty.regions.chile.casen",
        "pycensus.clients.ine.adrh": "pycensus.economy.income.regions.spain.adrh",
        "pycensus.clients.destatis.ba": "pycensus.economy.employment.regions.germany.ba",
    }
    for old, new in pairs.items():
        assert importlib.import_module(old) is importlib.import_module(new)
    # ba_pendler (commuting) is not an economy downloader and keeps its place
    assert importlib.import_module("pycensus.transport.mobility.regions.germany.ba_pendler").__name__.endswith("ba_pendler")
    assert naming.schema_file("usa", "lodes_wac").name == "schema.json"


def test_land_and_transport_moved_and_aliased():
    import importlib

    pairs = {
        "pycensus.cadaster.countries.spain.catastro": "pycensus.land.cadaster.regions.spain.catastro",
        "pycensus.cadaster.countries.spain.gipuzkoa": "pycensus.land.cadaster.regions.spain.euskadi.gipuzkoa",
        "pycensus.cadaster.metrics": "pycensus.land.cadaster.metrics",
        "pycensus.clients.us_census.housing": "pycensus.land.housing.regions.usa.housing",
        "pycensus.clients.moi.motc_mode_use": "pycensus.transport.mobility.regions.taiwan.motc_mode_use",
        "pycensus.clients.ine.mobility.resample": "pycensus.transport.mobility.regions.spain.resample",
    }
    for old, new in pairs.items():
        assert importlib.import_module(old) is importlib.import_module(new)
    from pycensus import cadaster

    assert cadaster.__name__ == "pycensus.land.cadaster"
    assert cadaster.SOURCES["es_gipuzkoa"] == "regions.spain.euskadi.gipuzkoa"
