import numpy as np
import pandas as pd

import polars as pl
import pytest

from pycensus import resample


def test_count_flag_and_weight_from_schema():
    assert resample.is_count("acs5_population") is True
    assert resample.is_count("acs5_medianHouseholdIncome") is False
    assert resample.is_count("no_such_column_xyz") is None
    assert resample.weight_of("acs5_population") == "built_area"


def test_recompute_derived_uses_universe(monkeypatch):
    monkeypatch.setattr(resample, "index", lambda: {"transit_share": {"count": False, "weight": None, "relative_to": "population", "derived_from": ["transit"]}})
    df = pd.DataFrame({"transit": [1.0, 2.0], "population": [4.0, 0.0], "transit_share": [9.0, 9.0]})
    out = resample.recompute_derived(df)
    assert out["transit_share"].iloc[0] == 0.25 and np.isnan(out["transit_share"].iloc[1])


def test_aggregate_count_share_and_numeric():
    df = pl.DataFrame({"g": ["a", "a", "b"], "acs5_population": [10.0, 30.0, None], "acs5_medianHouseholdIncome": [1.0, 3.0, 5.0],
                       "households": [1.0, 3.0, 1.0]})
    out = resample.aggregate(df, "g")
    assert out["acs5_population"].to_list() == [40.0, None]
    assert out["acs5_medianHouseholdIncome"].to_list() == [2.5, 5.0]


def test_aggregate_share(monkeypatch):
    rec = {"kind": "share", "count_known": True, "weight": None, "relative_to": "den", "derived_from": ["num"], "categories": None}
    ix = {"x_share": rec, "published": {**rec, "derived_from": None}}
    monkeypatch.setattr(resample, "index", lambda: ix)
    df = pl.DataFrame({"g": ["a", "a"], "num": [1.0, 9.0], "den": [10.0, 10.0], "x_share": [0.1, 0.9], "published": [0.2, 0.6]})
    out = resample.aggregate(df, "g", ["x_share", "published"])
    assert out["x_share"].to_list() == [0.5] and out["published"].to_list() == [pytest.approx(0.4)]


def test_aggregate_categorical():
    df = pl.DataFrame({"g": ["a", "a", "a", "b"], "use_class": ["office", "residential", "residential", None]})
    out = resample.aggregate(df, "g")
    assert out["use_class"].to_list() == ["residential", None]
    assert out["use_class_office_share"].to_list() == [pytest.approx(1 / 3), None]
