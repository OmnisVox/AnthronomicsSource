"""Versioned EconoSim peer-help skill matching experiment, isolated ledger.

Outcomes are synthetic task completions. No EconoSim essential needs or money
are changed. No behavioral parameters are inferred from observed human data.
"""
from __future__ import annotations
import argparse
import csv
from pathlib import Path
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "econsim_inspect/EconSimV8_10_Package"))
import econsim_v8_9_contribution as v89

ARMS = ("no_help", "random_help", "skill_matched", "skill_social_feedback")


def simulate(seed: int, arm: str, days: int, pop: int, leisure: float):
    manifest = v89.manifest_for("community_dynamic", pop=pop, days=days,
                                seeds=(seed,), leisure_cost=leisure)
    sim = v89.make_sim_from_manifest(manifest, seed)
    skills_rng = random.Random(seed * 7919 + 81)
    skills = [skills_rng.randrange(4) for _ in sim.ag]
    willing = [skills_rng.random() > 0.2 for _ in sim.ag]  # some never help
    links = [set() for _ in sim.ag]
    for i in range(pop):
        for d in (1, 2):
            j = (i + d) % pop
            links[i].add(j); links[j].add(i)
    ties = {(min(i, j), max(i, j)): 0.3 for i in range(pop) for j in links[i] if i < j}
    requested = completed = attempts = help_hours = 0
    people_helping = set()
    for day in range(days):
        sim.run(1)
        # Separate independent streams for request occurrence and helper choices.
        # The same demand schedule is used across all four arms.
        demand_rng = random.Random(seed * 100_003 + day)
        choice_rng = random.Random(seed * 100_003 + day + 99_999_937)
        for key in ties:
            ties[key] = max(0.05, ties[key] * 0.998)  # gradual tie erosion
        hours_left = [max(0., a.capacity_hours - a.employed_day - getattr(a, "cw_today", 0.0))
                      for a in sim.ag]
        for recipient in range(pop):
            if demand_rng.random() >= 0.16:
                continue
            need = demand_rng.randrange(4)
            requested += 1
            if arm == "no_help":
                continue
            candidates = sorted(links[recipient])
            if arm in ("skill_matched", "skill_social_feedback"):
                candidates = [i for i in candidates if skills[i] == need]
            if not candidates:
                continue
            helper = choice_rng.choice(candidates)
            if not willing[helper] or hours_left[helper] < 0.25:
                continue
            key = (min(recipient, helper), max(recipient, helper))
            p = min(.95, .20 * sim.ag[helper].traits.social +
                    (.55 * ties[key] if arm == "skill_social_feedback" else 0))
            if choice_rng.random() >= p:
                continue
            attempts += 1
            hours_left[helper] -= .25
            help_hours += .25
            people_helping.add(helper)
            if skills[helper] == need:
                completed += 1
                if arm == "skill_social_feedback":
                    ties[key] = min(1., ties[key] + .04)
            elif arm == "skill_social_feedback":
                # Not currently reachable, but explicitly model failure/erosion.
                ties[key] = max(.05, ties[key] - .03)
    return dict(seed=seed, arm=arm, leisure_cost=leisure, days=days, population=pop,
                requests=requested, completed=completed, attempted=attempts,
                completion_rate=completed / requested if requested else 0.,
                peer_hours=help_hours, ever_helped_pct=100 * len(people_helping) / pop,
                mean_tie_end=statistics.mean(ties.values()),
                native_unmet_per_person=sum(a.unmet_hours for a in sim.ag) / pop)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--population", type=int, default=30)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--out", default="EconSim_skill_help_pilot_results.csv")
    args = ap.parse_args()
    rows = []
    for leisure in (.5, 1.2):
        for seed in range(1, args.seeds + 1):
            for arm in ARMS:
                row = simulate(seed, arm, args.days, args.population, leisure)
                rows.append(row)
                print(f"leisure={leisure} seed={seed} arm={arm} completed={row['completed']}/{row['requests']}", flush=True)
    with open(args.out, "w", newline="") as out:
        writer = csv.DictWriter(out, rows[0].keys()); writer.writeheader(); writer.writerows(rows)
    for leisure in (.5, 1.2):
        for arm in ARMS:
            x = [r for r in rows if r['leisure_cost'] == leisure and r['arm'] == arm]
            print(f"SUMMARY leisure={leisure} {arm}: {sum(r['completed'] for r in x)}/{sum(r['requests'] for r in x)} completed; "+
                  f"mean rate={statistics.mean(r['completion_rate'] for r in x):.4f}")


if __name__ == "__main__":
    main()
