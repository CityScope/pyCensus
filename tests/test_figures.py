"""The docs figures build from the schema tree."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build_schema_figures as bf  # noqa: E402


def test_tree_and_mappings_are_built():
    data = [t for d in bf.DOMAINS if (bf.PKG / d).is_dir() for t in [bf.tree(bf.PKG / d, d)] if t]
    names = {d["n"] for d in data}
    assert {"demography", "society", "economy", "transport", "land"} <= names
    maps = bf.mappings()
    assert "society/elections" in maps and maps["economy/employment"]["maps"]
