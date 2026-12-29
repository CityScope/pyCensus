"""Schema check of tables."""
import polars as pl

from pycensus import validate

SCHEMA = {"source": "s", "features": [
    {"feature_name": "people", "dtype": "int", "kind": "count", "range": [0, None]},
    {"feature_name": "rate", "dtype": "float", "kind": "share", "range": [0, 1]},
    {"feature_name": "age", "dtype": "float", "kind": "numeric", "range": [0, None]},
    {"feature_name": "use", "dtype": "str", "kind": "categorical", "categories": {"a": "A"}},
]}


def test_good_table_and_nulls_give_nothing():
    t = pl.DataFrame({"s_people": [1.0, None, float("nan")], "rate": [0.0, 1.0, None], "age": [3, 4, 5], "use": ["a", None, "a"], "other": [-1, -1, -1]})
    assert validate.check(t, SCHEMA).is_empty()
    assert validate.check(t.clear(), SCHEMA).is_empty()


def test_every_rule():
    t = pl.DataFrame({"s_people": [-1.0, 2.5, 3.0], "rate": [1.5, 0.5, -0.1], "age": ["1", "2", "3"], "use": ["b", "a", "b"]})
    got = {(r["column"], r["rule"]): r["rows"] for r in validate.check(t, SCHEMA).iter_rows(named=True)}
    assert got == {("s_people", "negative count"): 1, ("s_people", "non-integer count"): 1, ("rate", "share outside range"): 2,
                   ("age", "dtype"): 3, ("use", "category"): 2}
    assert ("s_people", "non-integer count") not in {(r[0], r[1]) for r in validate.check(t, SCHEMA, whole_counts=False).rows()}
