import numpy as np
import pandas as pd

from pycensus.derived_columns import add_housing_columns, add_worldpop_shares, median_of_classes


def test_median_of_classes():
    v = [[0, 1.0, 0], [0.5, 0.5, 0], [0.1, 0.1, 0.8], [np.nan] * 3, [0.2, 0.6, 0.2]]
    assert np.allclose(median_of_classes(v, [30, 45]), [37.5, 30, 45, np.nan, 37.5], equal_nan=True)


def test_household_and_dwelling_size():
    df = pd.DataFrame({"population": [250.0, 10.0], "households": [100.0, 0.0], "x_floor_area_Hasta_30_m2_share": 0.0, "x_floor_area_30_45_m2_share": [1.0, 0.0],
                       "x_floor_area_46_60_m2_share": [0.0, 1.0], "x_floor_area_M_s_de_180_m2_share": 0.0})
    assert add_housing_columns(df) == ["people_per_household", "home_size_m2_median"]
    assert df["people_per_household"].iloc[0] == 2.5 and np.isnan(df["people_per_household"].iloc[1])
    assert df["home_size_m2_median"].tolist() == [37.5, 52.5]


def test_a_published_household_size_is_kept():
    df = pd.DataFrame({"population": [250.0], "households": [100.0], "src_householdSizeMean": [2.4]})
    assert add_housing_columns(df) == [] and "people_per_household" not in df


def test_worldpop_shares_from_the_counts():
    df = pd.DataFrame({"census_residents": [100.0, 100.0, 0.0, 0.0], "population_overestimation_vs_census": [50.0, 0.0, 10.0, 0.0], "population_underestimation_vs_census": [0.0, 25.0, 0.0, 0.0]})
    add_worldpop_shares(df)
    np.testing.assert_allclose(df["worldpop_overestimation_share"], [1 / 3, 0, 1, 0])
    np.testing.assert_allclose(df["worldpop_underestimation_share"], [0, 0.25, 0, 0])
    assert add_worldpop_shares(df) == []
