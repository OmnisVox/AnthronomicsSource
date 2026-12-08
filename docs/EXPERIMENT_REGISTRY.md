# Experiment registry

| ID | Engine | Hypothesis / comparison | Configuration | Evidence | Limitations |
|---|---|---|---|---|---|
| V810-SHORT-6 | V8.10 | Capped investment and automation | Population 40, 60 days, seeds 1–3, automation 0/0.7/1 × investment off/on | `dist/data/v810_runs.json`, `dist/data/v810_archive.json` | Exploratory; synthetic; 3 seeds per cell. |
| V85-FINANCE-16 | V8.5 | Four financial modes | Population 40/100, 30/60 days, three seeds each | `dist/data/runs.json` | Earlier model, illustrative baseline. |
| V810-HISTORICAL | V8.10 | Dividend and investment sweeps | See notes and raw CSV for per-row settings | `dist/data/results/EconSimV8_10_raw.csv` | Mixed settings; do not compare unpaired rows causally. |
| NEED-COVERAGE-03 | Pilot V8.9 | Informal help coverage | See source pilot and report | `dist/data/EconSim_need_coverage_results.csv` | Shadow ledger, small effect. |
| FAIRNESS-04 | Pilot V8.9 | Demographic relabeling invariance | See source pilot and report | `dist/data/EconSim_fairness_allocation_results.csv` | Algorithmic fairness only. |

For exact charts, outputs, reproduction steps and source paths use the named notes, original Python modules, and `tests/` in this candidate. Negative findings are retained.
| ANTH-002-PARITY-18 | V8.10 original | API/direct/archive parity | Six cells × seeds 1–3; 40 agents, 60 days | `parity_18_data.json`, `NUMERICAL_PARITY_REPORT.md` | Numerical integrity, not economic validation. |
| ANTH-002-MATRIX-18 | V8.10 original | Exploratory intervention sensitivity | Nine cases × seeds 1–2; 40 agents, 60 days | `matched_matrix_data.json`, `BASELINE_CALIBRATION_PLAN.md` | Uncalibrated, small seed set; null values preserved. |

## ANTH-WORK-003A staging comparison

No new hosted experiment is registered. The interactive matched-pair workflow creates two separately identified newly executed V8.10 jobs with the same seed and environmental controls, then shows stored IDs and results side by side. The baseline is illustrative, not calibrated. API jobs remain in the persistent local SQLite staging store; prior archived experiment records and negative findings remain unchanged.
