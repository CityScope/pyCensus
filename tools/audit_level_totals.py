"""Print the census-total consistency report of a city's results (written by the pipeline: results/consistency.json) and exit 1 when it holds flags.

    python tools/audit_level_totals.py <city results folder> [...]

Only the SAME source column is ever compared (project owner, 2026-11-30): the population column of one source (acs5_population, dhc_population, ine_cl_population ...) must have the same total
at every level of that source (0.5%: the AOI crop must not change a source's total), and the H3 tables must carry the same total of that column as the finest level the cells were built
from (0.1%). Levels of different sources, and the merged ``census_residents`` / ``population`` columns, are not compared.
"""
from __future__ import annotations

import json
import os
import sys


def main() -> int:
    bad = 0
    for r in sys.argv[1:]:
        f = os.path.join(r, "consistency.json")
        if not os.path.isfile(f):
            print(f"== {r}: no consistency.json (run the city once with the current pipeline)")
            bad += 1
            continue
        d = json.load(open(f))
        print(f"== {os.path.basename(os.path.dirname(os.path.abspath(f))) if os.path.basename(os.path.abspath(r)) != 'results' else os.path.basename(os.path.dirname(os.path.abspath(r)))}: H3 built from {d.get('finest_level')}")
        for k, v in d["levels"].items():
            print(f"   level {k:18s} {v['source']:14s} {v.get('pop_column') or '-':22s} {v['total']:>14,.0f}  vs finest of its source {v.get('vs_finest_of_source', 0):+.2%}")
        for k, v in d["h3"].items():
            print(f"   h3 res {k:11s} {'':14s} {v['pop_column']:22s} {v['total']:>14,.0f}  vs {d.get('finest_level')} {v['vs_finest_level']:+.2%}")
        for fl in d["flags"]:
            print(f"   FLAG {fl}")
        bad += len(d["flags"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
