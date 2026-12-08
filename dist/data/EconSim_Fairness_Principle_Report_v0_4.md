# Anthronomics / EconoSim: universal fairness allocation pilot v0.4

**November 29, 2026 (Pacific).** Synthetic policy-rule unit test using agent demand from the user's EconoSim V8.10 package (V8.9 contribution branch). Original engine unchanged.

## Research and design history

- v0.1: relationship feedback on voluntary helping.
- v0.2: skill-matched tasks and social reinforcement.
- v0.3: capacity-constrained informal assistance covers only ~0.31% of native unmet need under initial assumptions; poorest-first ordering had null effect.
- **v0.4:** test universal needs-only allocation, demographic relabel invariance, group-level auditing, and conservation against a deliberately demographic-weighted control.

## Method

40 agents, 60 days, 3 seeds. Agent demand is cumulative unmet hours from unmodified EconoSim community_dynamic runs. A separate shadow allocator distributes exactly 15% of aggregate demand; actual simulation resources and outcomes are not changed. Each agent receives an arbitrary binary demographic label, unrelated to their need. Two allocations:

- **Needs-only:** weights = unmet hours; allocates available resources in proportion to need, capped by demand.
- **Demographic-weighted negative control:** doubles weights for agents assigned label 1.

Each allocator is rerun after **flipping every demographic label while preserving all actual needs and resource limits**. Metrics: maximum individual's allocation change; need-coverage ratio by label; conservation error.

## Results

| Metric | Needs-only | Demographic-weighted |
| --- | ---: | ---: |
| Average group coverage gap | **0.000 percentage points** | **10.093 percentage points** |
| Maximum individual allocation change after demographic relabeling | **0 hours** | **76.329 hours** |
| Resource conservation error | **0** | **0** |

The needs-only mechanism passes this explicit counterfactual invariance test. The demographic-weighted control fails as intended and produces unequal coverage of otherwise equivalently defined needs. These are **tests of the algorithm**, not evidence of real-world justice or of an economically viable level of redistribution.

## Critical limitations

- Binary demographic labels and the weighting bias are synthetic and chosen to make the negative control interpretable.
- Proportional-need allocation produces zero coverage gap here **by construction**. This verifies implementation and is not independent evidence that this is the optimal or universally fair policy.
- Uniform coverage ratios can still fail people with non-linear or urgent needs. A fair policy may need severity, survival thresholds, accessibility, location and time-to-help factors.
- The audit groups do not influence needs-only decisions, but demographic variables may correlate with unmet need in real societies. Evaluating *outcomes* across such groups remains important.
- Individuals who cannot report needs or are missing from data could be neglected even by a mathematically neutral allocation rule.
- The EconoSim engine is read only; no native benefits or budgets were modified.

## Next tests

1. Add urgency and minimum security floors; determine whether proportional allocation fails threshold needs and whether a floor-first method preserves demographic invariance.
2. Test hidden-proxy discrimination through location, wealth, and missing-data patterns; independently evaluate actual outcomes rather than only decision inputs.
3. Test identical need, different irrelevant identity, under many random label assignments and stress scenarios; require zero counterfactual difference.
4. Assess unserved regions and severe needs, with an auditable explanation for every allocation.

## Reproduction

```bash
python econsim_fairness_allocation_pilot.py --population 40 --days 60 --seeds 3 --resources 0.15
```

Produces `EconSim_fairness_allocation_results.csv`; code is standalone beside the extracted `econsim_inspect/EconSimV8_10_Package/` files.
