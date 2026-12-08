# EconSim V8.6.1 — queue behaviour, worst-stretch metrics, welfare re-ablation

**Model version:** `8.6.1-real-economy-lab-queue-patience`
**Changes from V8.6:** behaviour behind one flag (off by default), new diagnostics, CLI path fix.

## Backward conformance

With `queue_patience_ticks = 0` (the default), V8.6.1 matches V8.6 exactly. I compared baseline pop 100, pop 150, a food-feedstock cutoff, and a 75% labor-availability loss (2 seeds each, 90 days) across the aggregate, per-seed, daily and sector tables: **0 differences in every shared field**. The new fields only add columns.

## 1. CLI fix

The output paths defaulted to `/mnt/data/...` (left over from the sandbox where the code was written). If you left out `--manifest-copy`, the run finished and then crashed before writing any CSVs. All defaults now point at the current folder, in both `econsim_v8_6_1_real_economy_harness.py` and `econsim_v8_5_finance_harness.py`.

## 2. Queue patience (new, off by default)

**Problem (rejected method):** each agent holds one open order. An agent at an empty service retried every tick and could place no other order: no clinic care events, fun, clothes or park visits. In a 14-day food-feedstock cutoff at pop 100, all 100 agents ended up queued at FOOD, daily orders fell from ~200 to 38, and transit nearly stopped. A shortage in one sector became a total stall.

**New rule** (`real_economy.queue_patience_ticks > 0`):

- **Essential orders:** after `queue_patience_ticks` ticks backordered at the counter, the agent leaves the queue. The order **stays open** (backlog not reduced, original start time kept, no new order counted on retry). The agent retries after `defer_retry_ticks`. Its unmet need counts every tick it is deferred, so shortage metrics can't drop just because agents walk away.
- **Non-essential orders (MAKER):** the agent balks. The order is cancelled, and the agent won't re-order that service until the retry delay passes. (A first version kept these orders open too. 133 of 150 agents ended up holding MAKER orders nobody would collect, and the planner burned shared labor and bulk material on them. Rejected.)
- New daily fields: `order_deferrals`, `order_balks`, `deferred_need_hours`.

**Effect:** pop 100 baseline is unchanged. In the food cutoff, the worst-day queue is 12 agents instead of 100, the rest of the economy keeps running, and the food shortage stays fully visible in unmet hours.

## 3. Finding: pop 150 is past the energy limit

The V8.6 README says pop 150 shows "small access-delay pressure while remaining materially functional". **With normal queuing, that result doesn't hold.**

- With legacy queuing, pop 150 already uses more energy than comes in (73.4/day vs 70/day supply), and some seeds draw the 490-unit reserve down.
- When agents leave queues and travel normally, transit rises ~12% (transit is the energy-heavy sector, 0.40 energy per unit). The energy stock hits zero in every seed and never recovers, because supply is a fixed inflow.
- This happens across every patience/retry setting tested (patience 3–24 ticks, retry 6–24 ticks), so it isn't an artifact of one parameter choice.

The legacy result only looked stable because agents parked in a queue don't travel.

**Implication:** with the current synthetic coefficients, energy becomes the everyday binding constraint somewhere between pop 125 and 150. Making upstream supply endogenous (roadmap §19.3) is now the main missing mechanism, not a later refinement.

## 4. Worst-stretch metrics (new summary fields)

Run averages spread a short crisis over the whole run. In the V8.6 food-cutoff run, fill rate was 1.000 and mean wait 5.2 h (baseline levels), while every agent was stuck for about two days. New fields, computed over the post-burn window:

| Field | Meaning |
|---|---|
| `worst_day_unmet_pc` | Max daily unmet essential hours per person |
| `bad_days`, `longest_bad_streak_days` | Days with unmet ≥ `bad_day_unmet_pc` (default 0.5 h/person-day) |
| `peak_essential_waiting_pc` | Intraday peak share of the population blocked on an essential order (queued or deferred) |
| `p95_completed_wait_hours`, `max_completed_wait_hours` | From a per-order wait log |
| `recovery_days_after_last_shock` | Days after the last scenario window until `recovery_clear_days` (default 3) consecutive good days |
| `recovered_after_last_shock` | False if it never recovers within the run |
| `shock_inside_burn_window` | Warns when a scenario ends before the summary window starts |

Same V8.6 food-cutoff run, new view: worst day **20 unmet h/person**, peak **100%** of agents blocked, longest wait **55 h**, 3–5 bad days, recovery 1–3 days after the window ends.

## 5. Welfare/social governor re-ablation

**Design:** 6 cases × welfare governor (W) off/on × patience 0/4 × 8 seeds, 120 days, governors control mode, synthetic-mix population. Shocks start on day 45: 75% labor-availability loss for 24 days, 50% energy supply for 14 days, full food-feedstock cutoff for 14 days. Raw: `EconSimV8_6_1_welfare_ablation_raw.csv`. Summary: `EconSimV8_6_1_welfare_ablation_summary.csv`.

Median unmet essential h/person-day (failures = seeds classified `ACCESS_FAILURE`):

| Case | Patience 0, W off | Patience 0, W on | Patience 4, W off | Patience 4, W on |
|---|---|---|---|---|
| pop 100 | 0.00 (0/8) | 0.00 (0/8) | 0.00 (0/8) | 0.00 (0/8) |
| pop 125 | 0.00 (0/8) | 0.00 (0/8) | 0.00 (0/8) | 0.00 (0/8) |
| pop 150 | 0.02 (1/8) | 0.00 (0/8) | 8.46 (8/8) | 8.10 (8/8) |
| 75% labor loss, 24 d | 4.34 | 2.96 | 5.53 | 5.27 |
| 50% energy, 14 d | 0.00 | 0.00 | 0.00 | 0.00 |
| Food cutoff, 14 d | 0.46 | 0.47 | 0.37 | 0.36 |

**Reading:**

- **W never made access worse.** Ecology ends higher with W on in 10 of 12 cells (one equal, one lower; range −0.6 to +1.8 points).
- **W's large advantage depended on the queue artifact.** With legacy queuing, W prevents the pop 150 failure (it keeps energy at the 490 cap by cutting discretionary activity) and cuts labor-shock unmet by ~32%. With patience on, the difference shrinks to ~4% (pop 150) and ~5% (labor). At pop 150 both settings collapse on energy, which no governor can fix while upstream supply is exogenous.
- **W has a morale cost under stress** (pop 150 legacy: 72 → 61), because it cuts discretionary activity.
- The August pop-125 result (W on 10 vs W off 255 unmet/day) does **not** carry over at that size to V8.6.1 at pop 125. Both settings are at zero.

**Conclusion:** keeping W off by default is no longer clearly wrong, but the original reason (an ablation run before the material and physical layers existed) is still out of date. The honest current statement: W is mildly protective or neutral for access, usually slightly positive for ecology, costs morale under stress, and cannot fix input-supply limits. The default is a policy choice. If it stays off, the docs should cite this ablation, not the V8.1 one.

## 6. Open decisions

1. Turn queue patience on by default in the next version (suggest 3–8 ticks, reported with a sensitivity sweep), and possibly reduce wandering while deferred.
2. Update the README's pop 150 claim and record the queue freeze as a rejected method in the version history.
3. Prioritise endogenous upstream supply (energy first).
4. Choose the W default with the ablation above as the cited basis.

All coefficients remain synthetic model units. These are model results, not real-world forecasts.
