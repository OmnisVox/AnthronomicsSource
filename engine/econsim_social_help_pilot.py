"""EconoSim V8.10 package / V8.9 behavior: isolated peer-help ablation.

This is a *hypothesis probe*, not an empirically validated behavior model.
The native economy and core simulator are unchanged. Peer help is a parallel
nonmonetary ledger; it does not automatically fulfill essential needs.
"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "econsim_inspect/EconSimV8_10_Package"))
import econsim_v8_9_contribution as v89


def probe(seed: int, feedback: bool, population: int, days: int, leisure: float):
    manifest = v89.manifest_for("community_dynamic", pop=population, days=days,
                                seeds=(seed,), leisure_cost=leisure)
    sim = v89.make_sim_from_manifest(manifest, seed)
    # Stable, sparse undirected acquaintance graph, independent of simulation RNG.
    rng = random.Random(seed + 810_900)
    links = [set() for _ in sim.ag]
    for i in range(population):
        for step in (1, 2):
            j = (i + step) % population
            links[i].add(j); links[j].add(i)
    # Social weights initially homogeneous, so the treatment's only new
    # behavioral mechanism is the effect of past help on future propensity.
    ties = {(min(i, j), max(i, j)): 0.25 for i in range(population) for j in links[i] if i < j}
    total_hours = 0.0
    total_events = 0
    active_people = set()
    daily = []
    for day in range(days):
        # Run ONE native day, maintaining the EconoSim state and production.
        sim.run(1)
        today = 0.0
        for i, agent in enumerate(sim.ag):
            spare = max(0.0, agent.capacity_hours - agent.employed_day - getattr(agent, "cw_today", 0.0))
            if spare <= 0 or not links[i]:
                continue
            j = rng.choice(sorted(links[i]))
            key = (min(i, j), max(i, j))
            # Fixed traits, available time and opportunity affect willingness.
            # Treatment has a bounded tie-strength bonus; control has none.
            motivation = 0.24 * agent.traits.social + (0.55 * ties[key] if feedback else 0)
            probability = min(0.95, max(0.0, motivation))
            if rng.random() < probability:
                h = min(0.5, 0.12 * spare)
                today += h; total_events += 1; active_people.add(i)
                if feedback:
                    ties[key] = min(1.0, ties[key] + 0.03 * h)
        total_hours += today
        daily.append(today)
    return {
        "seed": seed, "feedback": int(feedback), "days": days,
        "population": population, "leisure_cost": leisure,
        "peer_help_hours_per_person_day": total_hours / population / days,
        "peer_help_events": total_events,
        "people_ever_helped_pct": 100 * len(active_people) / population,
        "mean_tie_strength_end": statistics.mean(ties.values()),
        "peer_help_first_half_per_day": statistics.mean(daily[:days // 2]),
        "peer_help_second_half_per_day": statistics.mean(daily[days // 2:]),
        # Native EconoSim outcome retained to make missing coupling explicit.
        "native_unmet_hours_per_person_total": sum(a.unmet_hours for a in sim.ag) / population,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="EconSim_social_help_pilot_results.csv")
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--population", type=int, default=30)
    ap.add_argument("--seeds", type=int, default=3)
    args = ap.parse_args()
    rows = []
    for leisure in (0.5, 1.2):
        for seed in range(1, args.seeds + 1):
            for treatment in (False, True):
                row = probe(seed, treatment, args.population, args.days, leisure)
                rows.append(row)
                print(f"leisure={leisure} seed={seed} feedback={treatment} help={row['peer_help_hours_per_person_day']:.5f}", flush=True)
    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0]); w.writeheader(); w.writerows(rows)
    for leisure in (0.5, 1.2):
        groups = {t: [r for r in rows if r["leisure_cost"] == leisure and r["feedback"] == int(t)] for t in (False, True)}
        delta = statistics.mean(r["peer_help_hours_per_person_day"] for r in groups[True]) - statistics.mean(r["peer_help_hours_per_person_day"] for r in groups[False])
        print(f"SUMMARY leisure={leisure}: feedback-minus-control help hours/person/day = {delta:+.6f}")


if __name__ == "__main__":
    main()
