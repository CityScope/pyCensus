import os

import pandas as pd

from pycensus.documents import excel_columns


def test_a_sheet_is_read_again_only_when_the_file_changes(tmp_path):
    f = tmp_path / "a.xlsx"
    pd.DataFrame({"x": [1, 2], "y": ["a", None], "z": [0, 0]}).to_excel(f, sheet_name="S", index=False)
    assert excel_columns(f, "S", ["y", "x"]).to_dict(as_series=False) == {"y": ["a", None], "x": [1, 2]}
    kept = next(tmp_path.glob("*.parquet"))
    first = kept.stat().st_mtime_ns
    excel_columns(f, "S", ["y", "x"])
    assert kept.stat().st_mtime_ns == first
    pd.DataFrame({"x": [3], "y": ["b"], "z": [0]}).to_excel(f, sheet_name="S", index=False)
    os.utime(f, (kept.stat().st_mtime + 5,) * 2)
    assert excel_columns(f, "S", ["y", "x"])["x"].to_list() == [3]
