# EconoSim social contribution pilot v0.2 — skill-based help

**Date:** November 29, 2026 (Pacific). **Status:** completed **synthetic mechanism test**, not empirical human-behavior validation.

## Change history

- v0.1: voluntary peer-help ledger with friendship feedback (previous report and code retained).
- **v0.2:** introduced task types and skill matching, randomly generated requests, nonparticipants, time-budget constraints, and decaying social ties. Added matched controls: no help, random helper, matching skill without reinforcement, matching skill with reinforcement. Native EconoSim V8.10/V8.9 code untouched.

## Procedure

3 paired seeds × 30 agents × 60 days; two leisure-cost levels (0.5, 1.2). All four arms see exactly the same synthetic daily requests within each seed. Each agent has one of four fixed skills and four initial network neighbors; 20% of agents are marked unwilling to help. Helpers need 0.25 available hour after normal EconoSim work, and have a willingness probability determined by their social trait. Skill-match arms select only skilled neighbors; random arm chooses any neighbor and succeeds only on incidental matches. Positive social feedback adds 0.55 × tie strength to willingness and +0.04 to successful ties, while all ties decay 0.2% per day. **All coefficients are invented for sensitivity probing.**

## Recorded results

Each leisure setting generated 818 requests across the three seeds. Numbers are completed / requested, aggregated across the three paired seeds.

| Condition | Leisure cost 0.5 | Leisure cost 1.2 |
| --- | ---: | ---: |
| No peer help | 0 / 818 (0.0%) | 0 / 818 (0.0%) |
| Random helper | 22 / 818 (2.7%) | 29 / 818 (3.5%) |
| Skill-matched helper | 77 / 818 (9.4%) | 81 / 818 (9.9%) |
| Skill-matched with social feedback | 125 / 818 (15.3%) | 130 / 818 (15.9%) |

Skill matching improves task completion versus incidental/random matching. Within these programmed behavioral assumptions, social reinforcement adds **48** and **49** completed tasks, respectively, on the same request schedules. Three seeds are insufficient for statistical precision.

**Critical caveat:** Neither peer-help hours nor task completions repair EconoSim agents' essential deficits or affect the simulator's economic ledger; the synthetic task type is not an actual EconoSim production/health/housing need. The intervention therefore demonstrates a tractable model pathway, not a measured increase in macroeconomic resilience. The effect is partly guaranteed by construction because the treatment adds a positive willingness term; empirical calibration and genuinely adverse feedback scenarios are needed before any predictive claim.

## Priority next tests

1. Calibrate request frequency, skills, tie distributions, and help propensity against published surveys or new observational data; evaluate held-out samples.
2. Connect *specific* assistance tasks to physically bounded outcomes, without double-counting paid/community hours and without automatically creating supplies.
3. Vary the sign of trust feedback, network isolation, unequal access, and capacity shortages; report null and harmful results.
4. Compare EconoSim essential fulfillment, welfare, and stability only after the causal pathways actually exist in the engine.

## Reproduce

With the user's original zip extracted at `econsim_inspect/EconSimV8_10_Package/`:

```bash
python econsim_skill_help_pilot.py --days 60 --population 30 --seeds 3
```

Raw output: `EconSim_skill_help_pilot_results.csv`. Experiment source: `econsim_skill_help_pilot.py`.
