# EconoSim v0.3 — capacity-constrained informal-help coverage

**2026-11-29 Pacific. Result: predominantly negative.** Research-only shadow accounting; original EconoSim V8.10 and V8.9 engines unchanged.

## Version ledger

- **v0.1**: social reinforcement on a separate informal-help ledger; explicitly synthetic.
- **v0.2**: skill matching, nonparticipants, relationship decay and task completions; synthetic request completions, not native unmet needs.
- **v0.3**: map skill-limited help to **native EconoSim increments in unmet need**, constrain helper availability by actual unused capacity, and compare inequality-prioritizing allocation. Record covered hours as a *counterfactual shadow ledger* only, without erasing native unmet needs or inventing produced material.

## Experiment

Three matched seeds; 40 agents; 60 simulated days; community_dynamic regime; leisure cost 0.8. Four arms: no help, random available neighbor, skill-matched local neighbor, skill-matched with poorest-first recipient scheduling. Every agent has one of four static skills, four ring-network acquaintances, and an 80% chance of being willing to help. Each matched assistance event consumes 0.25 hours of unused capacity, may cover at most 0.25 native unmet-need hour; failures still consume time. Social ties update after successes or failures and decay daily. Parameters are speculative; native unmet need is measured in aggregate hours and may not represent services directly substitutable through neighbor assistance.

## Results

| Arm | Mean coverage of new native unmet need | Mean coverage within bottom wealth half |
|---|---:|---:|
| No peer help | 0.000% | 0.000% |
| Random neighbor | 0.141% | 0.142% |
| Skill-matched neighbor | 0.309% | 0.289% |
| Skill-matched, poorest first | 0.309% | 0.289% |

Native new unmet needs totaled 13,634, 14,159 and 10,393 hours across the three seeds. Skill-matched help covered 44.25, 40.75 and 32.75 hours respectively in the shadow ledger. Prioritizing the poorest did **not** change the outcome in any seed; with one local-match attempt per request, scarcity and network geometry dominate simple ordering. The unchanged result is a documented null finding, not evidence that equitable allocation never works.

## Interpretation

The v0.2 increase in generic task completion does **not** transfer to a material reduction in EconoSim's unmet essentials under the restrictive v0.3 assumptions. Available skills, acquaintance structure and helper hours yield very little coverage compared with the model's deficit. The social benefit is not economically established. This is a deliberately conservative but incomplete accounting proxy; actual help may replace or complement specific service types, which need independent validation. The native economic indicators remain untouched because no feasible physical production pathway has yet been specified.

## Next falsification tests

1. Separate unmet need into types that volunteer services can plausibly address versus goods or infrastructure gaps that they cannot; reject substitutions without physical inputs.
2. Sweep network density, helper availability, skills and time budgets; report the *resource cost per hour of deficit relieved*.
3. Introduce persistent requests, referral chains and cooperative multi-helper tasks. Test whether such mechanisms help disadvantaged or isolated agents **without** privileging connected agents.
4. Only after validated accounting, allow optional real model transitions and re-run macroeconomic stability comparisons with independent baselines.

## Reproduce

```bash
python econsim_need_coverage_pilot.py --days 60 --population 40 --seeds 3
```

Output: `EconSim_need_coverage_results.csv` plus full source. Unmodified EconoSim package expected extracted under `econsim_inspect/EconSimV8_10_Package/`.
