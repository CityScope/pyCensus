import numpy as np
import pandas as pd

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
