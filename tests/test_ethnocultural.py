import numpy as np
import pandas as pd
import pytest

from pycensus import ethnocultural
from pycensus.derived_columns import add_derived_columns


@pytest.mark.parametrize("country", ["usa", "israel", "germany", "europe", "spain", "andorra", "canada"])
def test_every_preset_is_valid(country):
    assert ethnocultural.validate(country) == []


def test_overlapping_groups_are_not_a_valid_minority(monkeypatch):
    # Black residents (race alone) and Hispanic residents (origin, any race) overlap (a Hispanic Black person is in both): different partitions, so refused
    bad = {"partition": "us_race_alone", "components": ["blackPopulation", "hispanicPopulation"], "universe": "population"}
    monkeypatch.setattr(ethnocultural, "preset", lambda country, region=None: bad)
    problems = ethnocultural.validate("usa")
    assert any("hispanicPopulation" in p for p in problems)               # hispanicPopulation is not in the race-alone partition
    mixed = {"partition": "us_race_alone", "components": ["blackPopulation", "muslimAdherents"], "universe": "population"}
    monkeypatch.setattr(ethnocultural, "preset", lambda country, region=None: mixed)
    assert any("muslimAdherents" in p for p in ethnocultural.validate("usa"))     # race and religion never share a partition


def test_the_us_minority_is_the_non_white_population_and_israel_is_the_non_jewish_population():
    df = pd.DataFrame({"population": [1000.0, 2000.0], "nonwhitePopulation": [400.0, 1500.0]})
    assert ethnocultural.add_ethnocultural_minority(df, "usa") is not None
    assert df["ethnoculturalMinority"].tolist() == [400.0, 1500.0]
    il = pd.DataFrame({"population": [1000.0], "muslimPopulation": [100.0], "christianPopulation": [30.0], "druzePopulation": [20.0], "otherReligionPopulation": [10.0], "jewishPopulation": [840.0]})
    add_derived_columns(il, country="israel")
    assert il["ethnoculturalMinority"].tolist() == [160.0] and np.isclose(il["ethnoculturalMinority_share"].iloc[0], 0.16)   # everyone who is not Jewish
    none = pd.DataFrame({"population": [1000.0], "nonwhitePopulation": [600.0]})
    assert ethnocultural.add_ethnocultural_minority(none, "chile") is None and "ethnoculturalMinority" not in none   # no preset: nothing invented
