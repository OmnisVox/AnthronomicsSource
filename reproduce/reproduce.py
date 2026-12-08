"""Reproduce the archived V8.10 matrix slice, or run new matched seeds."""
import argparse
import csv
import json
import math
import sys
from copy import deepcopy
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("release", type=Path, help="root of extracted v0.3.0 RC")
p.add_argument("--days", type=int, default=60)
p.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
p.add_argument("--out", type=Path, default=Path("observed.csv"))
args = p.parse_args()
if args.days < 1:
    p.error("--days must be positive")
sys.path.insert(0, str(args.release / "engine" / "EconSimV8_10_Package"))
import econsim_v8_10_invest as engine

cells = json.loads((args.release / "dist/data/v810_runs.json").read_text())
cells = sorted(
    (c for c in cells if c["manifest"]["transition"]["automation_max"] == 0.7),
    key=lambda c: c["manifest"]["invest"]["invest_enabled"],
)
assert len(cells) == 2
base = [deepcopy(c["manifest"]) for c in cells]
for m in base:
    m["experiment"].pop("name")
    m["invest"].pop("invest_enabled")
assert base[0] == base[1], "Configurations differ beyond name/investment"
fields = ["essential_fill_rate", "unmet_pc_day", "bottom10_unmet_per_day",
          "share_agents_with_unmet_over_1h_day", "mean_firm_automation_end",
          "money_conservation_max_abs_residual"]
rows = []
for c in cells:
    manifest = deepcopy(c["manifest"])
    manifest["experiment"].update(days=args.days, seeds=args.seeds)
    summaries, _, money = engine.run_manifest(manifest)
    for row in summaries:
        seed = row["seed"]
        ref = next((x for x in c["raw"] if x["seed"] == seed), None)
        if args.days == 60 and ref is not None:
            for field in fields:
                if not math.isclose(row[field], ref[field], rel_tol=1e-11, abs_tol=1e-9):
                    raise AssertionError((seed, field, row[field], ref[field]))
        peak = max(x["automation_level"] for x in money if x["seed"] == seed)
        rows.append(dict(seed=seed, days=args.days,
                         invest=manifest["invest"]["invest_enabled"],
                         peak_scheduled_automation=peak,
                         **{field: row[field] for field in fields}))
with args.out.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
print(f"Wrote {len(rows)} cases to {args.out}")
