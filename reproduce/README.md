# Anthronomics: Reproduce it or prove it wrong

Does turning on community investment reduce unmet needs in the EconoSim V8.10 model? Start by reproducing the archived comparison. Then try to break the result. You don't have to agree with the theory to help test it.

## Run it offline

Use Python 3.12; no additional Python packages, account, or server are needed. Clone AnthronomicsSource. Its root should contain `engine/EconSimV8_10_Package/` and `dist/data/v810_runs.json`. From the repository root, run:

```sh
python reproduce/reproduce.py . --out observed.csv
```

The runner loads the original manifests and compares their settings. Except for the run label, only the community-investment flag differs between arms. It runs the unmodified engine for 60 days with 40 synthetic agents, checks six summary fields against the archived reference at each of the three matched seeds, and writes `observed.csv`. Compare it with [expected-60d.csv](expected-60d.csv). The numeric check allows 1e-11 relative or 1e-9 absolute tolerance. The money-conservation residual is a bookkeeping check, not a measure of welfare.

## What the archived results do and don't say

- The scheduled automation cap is 0.70, but the ramp starts on day 90. All 60-day cases had **zero scheduled automation**. Separately, with investment enabled, firm-level automation reached 57.2–63.2% on average by the end of the three runs. These are different quantities.
- On seed 1, investment on reduced average unmet hours per person per day from **3.3346 to 0** and the bottom income decile's average from **3.15 to 0**. On seeds 2 and 3, unmet hours were already zero with investment off. This is one improvement and two ties, not three wins.
- In seed 1 the share of essential orders filled actually dipped from **99.61% to 99.46%**, even as unmet hours improved. These measures capture different things. Check both, and don't let a high fill rate hide deprivation. The bottom decile is recomputed by income in each arm; it doesn't necessarily contain the same people.

## Try to break it

```sh
python reproduce/reproduce.py . --days 300 --seeds 4 5 6 --out challenge.csv
```

This is a new matched-seed experiment, not a reproduction. The longer horizon lets the scheduled ramp reach 70%. Look for a sign reversal in unmet hours, a burden shifted onto a subgroup, or a result sensitive to a modeling assumption. If you compare subgroups across arms, use the same membership definition. A 300-day run also changes the horizon and is not a clean estimate of what scheduling alone does.

Open an issue with the release or commit ID, Python version, exact command, seeds, any setting changes, expected vs. observed behavior, and your CSV. Say whether it's a reproduction mismatch, a counterexample within the model, or an objection to how the model represents the real world. A passing replay verifies this simulation result, not what a policy would do in an actual economy.

A first 300-day check at seed 1 did reach the scheduled 70% ramp in both arms. Whole-run unmet hours per person per day were 1.26325 with investment off and zero with it on. The post-transition bottom-decile measure was zero in both arms, so the whole-run result should not be described as a benefit at 70% automation. See [observed-300d-seed1.csv](observed-300d-seed1.csv).
