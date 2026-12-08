# Numerical parity — v0.2.0 candidate

On 2026-12-06, `tests/parity_18.py` submitted all 18 previously archived V8.10 seed runs through the authenticated staging API. For each, the test independently executed the original engine modules in the day-stepped worker and compared API `raw` and `daily` data to direct Python output, then compared the raw summary to the published source record. Numeric tolerance was relative 1e-11, absolute 1e-9; exact string and null values also matched. **18/18 passed.** The day-stepped worker also matched a direct 60-day `run_manifest` invocation exactly for manifest, summary and daily rows in an initial control check. The original Python engine files were not modified.

The preserved publication candidate's `verify.py` reproduced 16/16 V8.5 finance scenarios. `verify_v810.py` reproduced six V8.10 cells / 18 seeded runs and three pilot CSVs exactly. The 16 V8.5 cases validate archival fidelity and are not interchangeable with the V8.10 API.

Files `parity_18_data.json` and `matched_matrix_data.json` record the run identifiers, configurations and measurements. A source field that is undefined is carried as JSON null. Neither this parity test nor the illustrative market baseline establishes real-world calibration.

## ANTH-WORK-003A recheck

The original V8.10 modules are unchanged. Rerunning the local staging API parity test produced 18/18 API/direct/archived numeric matches using the existing tolerance. Historical publication verification again produced 16/16 finance scenarios and six V8.10 configurations / 18 seeded runs. No hosted engine parity result exists yet.
