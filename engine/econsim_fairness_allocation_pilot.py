"""EconoSim policy-fairness shadow test (v0.4).

Uses real simulated agent unmet-hours as demand. No native model state changes.
Demographic classes are synthetic randomized labels used solely for audit.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import random
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "econsim_inspect/EconSimV8_10_Package"))
import econsim_v8_9_contribution as v89


def allocate(needs: list[float], labels: list[int], budget: float, method: str):
    assert len(needs) == len(labels)
    weights = [n * (2. if label == 1 and method == "demographic_weighted" else 1.) for n, label in zip(needs, labels)]
    # All needs >0 for these runs; use water-filling so resources cannot exceed need.
    remaining = min(budget, sum(needs))
    given = [0.] * len(needs)
    eligible = set(i for i, n in enumerate(needs) if n > 0.)
    while eligible and remaining > 1e-9:
        norm = sum(weights[i] for i in eligible)
        if norm <= 0: break
        proposed = {i: remaining * weights[i] / norm for i in eligible}
        capped = [i for i in eligible if proposed[i] >= needs[i] - given[i]]
        if not capped:
            for i, v in proposed.items(): given[i] += v
            remaining = 0
        else:
            for i in capped:
                x = needs[i] - given[i]
                given[i] += x; remaining -= x; eligible.remove(i)
    return given


def one(seed: int, population: int, days: int, fraction: float):
    m = v89.manifest_for("community_dynamic", pop=population, days=days,
                         seeds=(seed,), leisure_cost=0.8)
    sim = v89.make_sim_from_manifest(m, seed).run(days)
    needs = [max(0., a.unmet_hours) for a in sim.ag]
    labels = [random.Random(seed * 10007 + i).randrange(2) for i in range(population)]
    relabeled = [1-l for l in labels]
    budget = fraction * sum(needs)
    records = []
    for method in ("needs_only", "demographic_weighted"):
        base = allocate(needs, labels, budget, method)
        flipped = allocate(needs, relabeled, budget, method)
        by_group = {}
        for label in (0, 1):
            indices = [i for i, l in enumerate(labels) if l == label]
            total_need = sum(needs[i] for i in indices)
            by_group[label] = sum(base[i] for i in indices) / total_need if total_need else 0.
        individual_rate = [base[i]/needs[i] for i in range(population) if needs[i] > 0]
        records.append({
            "seed":seed, "method": method, "population":population, "days":days,
            "resources_fraction":fraction, "total_need":sum(needs), "total_allocation":sum(base),
            "group0_coverage":by_group[0], "group1_coverage":by_group[1],
            "group_coverage_gap":abs(by_group[0]-by_group[1]),
            "max_individual_change_on_identity_relabel":max(abs(a-b) for a,b in zip(base,flipped)),
            "min_individual_need_coverage":min(individual_rate),
            "max_individual_need_coverage":max(individual_rate),
            "conservation_error":abs(sum(base)-budget),
        })
    return records


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--population",type=int,default=40)
    p.add_argument("--days",type=int,default=60)
    p.add_argument("--seeds",type=int,default=3)
    p.add_argument("--resources",type=float,default=.15)
    p.add_argument("--out",default="EconSim_fairness_allocation_results.csv")
    a = p.parse_args()
    rows = [row for seed in range(1,a.seeds+1) for row in one(seed,a.population,a.days,a.resources)]
    with open(a.out,"w",newline="") as f:
        w=csv.DictWriter(f,rows[0].keys());w.writeheader();w.writerows(rows)
    for method in ("needs_only","demographic_weighted"):
        group=[r for r in rows if r['method']==method]
        print(f"{method}: mean group coverage gap={statistics.mean(r['group_coverage_gap'] for r in group):.6f}; "
              f"max relabel delta={max(r['max_individual_change_on_identity_relabel'] for r in group):.6f}; "
              f"max conservation error={max(r['conservation_error'] for r in group):.3g}")

if __name__ == "__main__": main()
