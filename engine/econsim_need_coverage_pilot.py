"""EconoSim v0.3: capacity-constrained counterfactual coverage of native unmet needs.

Pure observational shadow ledger; does not modify underlying economy. Service
conversion is a synthetic assumption, not proof that help substitutes for goods.
"""
import argparse
import csv
from pathlib import Path
import random
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "econsim_inspect/EconSimV8_10_Package"))
import econsim_v8_9_contribution as v89

ARMS = ("no_help", "random", "skill_local", "skill_equity")


def run(seed, arm, days=60, population=40, leisure=0.8):
    m = v89.manifest_for("community_dynamic", pop=population, days=days,
                         seeds=(seed,), leisure_cost=leisure)
    sim = v89.make_sim_from_manifest(m, seed)
    rng = random.Random(seed * 991 + 310)
    skills = [rng.randrange(4) for _ in sim.ag]
    willing = [rng.random() > 0.2 for _ in sim.ag]
    tie = {(min(i, j), max(i, j)): .3
           for i in range(population) for j in {(i+1)%population, (i+2)%population,
                                                  (i-1)%population, (i-2)%population} if i != j}
    previous_unmet = [a.unmet_hours for a in sim.ag]
    total_new = total_covered = total_hours = 0.
    demand_by_recipient = [0.] * population
    covered_by_recipient = [0.] * population
    helpers_ever = set()
    for day in range(days):
        sim.run(1)
        delta = [max(0., a.unmet_hours - last) for a, last in zip(sim.ag, previous_unmet)]
        previous_unmet = [a.unmet_hours for a in sim.ag]
        # A need's service type is assigned independently of policy arm.
        need_rng = random.Random(seed * 100003 + day)
        need_types = [need_rng.randrange(4) for _ in range(population)]
        # Prevent double spending remaining time, including native community work.
        free = [max(0., a.capacity_hours - a.employed_day - getattr(a, "cw_today", 0.))
                for a in sim.ag]
        total_new += sum(delta)
        for j in range(population):
            demand_by_recipient[j] += delta[j]
        if arm == "no_help":
            continue
        # Sort recipient need: equitable arm prioritizes agents with low wealth.
        recipients = list(range(population))
        if arm == "skill_equity":
            recipients.sort(key=lambda j: (sim.ag[j].wealth, -delta[j], j))
        else:
            random.Random(seed * 100003 + day + 1).shuffle(recipients)
        for j in recipients:
            if delta[j] <= 0:
                continue
            local = [(j+d) % population for d in (-2, -1, 1, 2)]
            options = [i for i in local if willing[i] and free[i] >= .25]
            if arm != "random":
                options = [i for i in options if skills[i] == need_types[j]]
            if not options:
                continue
            choose_rng = random.Random(seed * 100003 + day * 1000 + j + 333)
            i = choose_rng.choice(options)
            k = (min(i, j), max(i, j))
            p = min(.95, .25 * sim.ag[i].traits.social + .4 * tie[k])
            if choose_rng.random() >= p:
                continue
            # A service requires real agent time. No effect if incompatible.
            free[i] -= .25
            total_hours += .25
            helpers_ever.add(i)
            if skills[i] == need_types[j]:
                amount = min(delta[j], .25)
                delta[j] -= amount
                total_covered += amount
                covered_by_recipient[j] += amount
                tie[k] = min(1., tie[k] + .025)
            else:
                tie[k] = max(.05, tie[k] - .01)
        for k in tie:
            tie[k] = max(.05, tie[k] * .998)
    # Fairness: share of coverage reaching bottom wealth half, not just aggregate.
    poor = sorted(range(population), key=lambda i: sim.ag[i].wealth)[:population // 2]
    poor_need = sum(demand_by_recipient[i] for i in poor)
    poor_covered = sum(covered_by_recipient[i] for i in poor)
    return dict(seed=seed, arm=arm, days=days, population=population,
                native_new_unmet=total_new, shadow_covered=total_covered,
                shadow_coverage_pct=100*total_covered/max(1e-9, total_new),
                peer_hours_spent=total_hours, helpers_ever=len(helpers_ever),
                bottom_half_coverage_pct=100*poor_covered/max(1e-9, poor_need),
                native_unmet_unchanged=sum(a.unmet_hours for a in sim.ag))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--population", type=int, default=40)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--out", default="EconSim_need_coverage_results.csv")
    a = ap.parse_args()
    rows = []
    for seed in range(1, a.seeds+1):
        for arm in ARMS:
            result = run(seed, arm, days=a.days, population=a.population)
            rows.append(result)
            print(f"seed={seed} {arm}: covered={result['shadow_covered']:.2f} / {result['native_new_unmet']:.2f}",flush=True)
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows(rows)
    for arm in ARMS:
        selected = [r for r in rows if r['arm'] == arm]
        print(f"SUMMARY {arm}: mean coverage={statistics.mean(r['shadow_coverage_pct'] for r in selected):.3f}% "+
              f"bottom half={statistics.mean(r['bottom_half_coverage_pct'] for r in selected):.3f}%")

if __name__ == "__main__":
    main()
