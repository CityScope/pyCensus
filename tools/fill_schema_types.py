"""Write ``scope``, ``dtype``, ``kind``, ``range`` and ``categories`` into every schema file (rules: ``pycensus.schema_types``).

    python tools/fill_schema_types.py           # write, then list what is unclear
    python tools/fill_schema_types.py --check   # only report; fails if a file is out of date

The columns without an established scale go to ``tools/schema_unclear.local.md``.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from pycensus import schema_types

UNCLEAR = Path(__file__).resolve().parent / "schema_unclear.local.md"


def main(check: bool = False) -> int:
    """Fill or check every schema.

    Args:
        check: Only report.

    Returns:
        Exit code: 1 when ``check`` finds an out-of-date file.
    """
    files = schema_types.schema_files()
    counts: Counter = Counter()
    unclear: dict = {}
    changed = []
    for path in files:
        old = path.read_text(encoding="utf-8")
        data = json.loads(old)
        before = json.dumps(data, sort_keys=True)
        data = schema_types.fill(data, path)
        if json.dumps(data, sort_keys=True) != before:
            changed.append(path)
            if not check:
                path.write_text(schema_types.dumps(data, old), encoding="utf-8")
        for f in schema_types._entries(data):
            counts["columns"] += 1
            counts.update(k for k in (*schema_types.FIELDS, "relative_to", "resampling_weight") if f.get(k) is not None)
            if f.get("kind") == "share":
                counts["share"] += 1
                counts["share with universe"] += bool(f.get("relative_to"))
            if f.get("kind") in ("count", "numeric", "share", "ratio") and "range" not in f:
                unclear.setdefault((f.get("feature_name") or f.get("name"), f.get("unit", ""), f["kind"]), []).append(path)
    print(dict(counts), f"| files changed {len(changed)} | unclear names {len(unclear)}, entries {sum(map(len, unclear.values()))}")
    if not check:
        lines = [f"- `{n}` ({k}, unit `{u}`): {len(p)} entries, e.g. `{p[0].relative_to(schema_types.ROOT)}`" for (n, u, k), p in sorted(unclear.items())]
        UNCLEAR.write_text("# Columns whose scale is not established (no `range`)\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return int(check and bool(changed))


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
