# EconSim V8.5 Finance Lab

V8.5 extends the V8.4 reproducible material-cycle lab with a **stylized financial-market layer** designed for controlled comparison, not for claiming a calibrated representation of any real stock market.

## Research question

What changes when persistent discretionary wealth can be diverted into financial claims, and how do different recirculation rules affect liquid demand, inequality, concentration, and system resilience while baseline survival access remains separate?

## Finance modes

- **OFF** — V8.4-compatible baseline. No financial assets or finance-pool flows.
- **RETAINED** — agents can move discretionary liquid wealth into financial assets; asset-servicing fees accumulate in a finance-sector pool and are not automatically returned.
- **RECYCLING** — same financialization process, but a configurable fraction of the finance pool is redistributed to households, with optional progressive weighting.
- **CONVERSION** — new finance inflows are throttled and a small configurable share of existing financial assets is gradually retired into the pool, then redistributed. This is the experimental “gradual financial-to-liquid conversion” path.

These are deliberately simplified archetypes. They are meant to make hypotheses testable, not to label real institutions.

## New accounting and metrics

V8.5 adds:

- per-agent `financial_assets`, separate from baseline credits and liquid discretionary wealth;
- a finance-sector pool and synthetic market index;
- daily contributions, fees, recycling, conversion, and book revaluation;
- liquid-wealth Gini and total-household-wealth Gini;
- financialization ratio;
- Maker-lab transactions/spending as a proxy for discretionary real-economy demand;
- an explicit **finance conservation residual**: transfers must conserve liquid wealth + financial claims + finance pool; only market revaluation is allowed to change nominal total claims;
- an independent finance PRNG stream, so enabling finance does not consume the behavioral RNG stream and paired seeded comparisons remain cleaner;
- finance-market haircut and return-multiplier scenarios for stress testing.

## Reproducibility / backward-compatibility check

With finance mode `off`, V8.5 produces the same common metrics as V8.4 for a matched seeded manifest. This was verified on a 60-day seeded conformance run. That means the new layer is opt-in rather than silently changing the prior baseline.

## Example run

```bash
python econsim_v8_5_finance_harness.py \
  --manifest EconSimV8_5_default_manifest.json \
  --out EconSimV8_5_aggregate.csv \
  --raw-out EconSimV8_5_raw.csv \
  --daily-out EconSimV8_5_daily.csv
```

Quick suite:

```bash
python econsim_v8_5_finance_harness.py --suite quick
```

Validation suite:

```bash
python econsim_v8_5_finance_harness.py --suite validation
```

## Initial V8.5 finance comparison

A focused 180-day / five-seed comparison at population 100, 35% agent heterogeneity, and core governors showed all four finance modes maintaining zero unmet essential access under the current parameterization. The finance modes materially changed the composition of household claims and discretionary demand, while the finance accounting residual remained around floating-point zero.

These results **do not establish that one finance policy is superior in the real world**. They establish that the finance layer is internally auditable and can now be swept, shocked, ablated, and calibrated instead of being discussed only qualitatively.

## Highest-value next tests

1. Sweep participation, contribution, fee, recycling, and conversion rates rather than treating the defaults as policy recommendations.
2. Add alternative ownership/participation structures (equal access, wealth-biased access, retirement-fund style broad ownership) as explicit hypotheses.
3. Compare the finance modes under identical shocks and common seeds.
4. Calibrate selected finance parameters against public empirical datasets or published macro/agent models, while keeping source assumptions separate from Anthronomics assumptions.
5. Add the planned explicit energy and logistics layers before making strong whole-economy claims.

## Files

- `EconSimV8_5_FinanceLab_App.jsx` — interactive seeded lab with finance-mode toggles and finance readouts.
- `econsim_v8_5_finance_harness.py` — deterministic headless experiment engine.
- `EconSimV8_5_default_manifest.json` — default reproducible manifest.
- `econsim_v8_5_run_manifest.schema.json` — manifest schema including finance settings and finance shocks.
- `EconSimV8_5_finance_mode_comparison.csv` — initial five-seed finance-mode comparison.
- `EconSimV8_5_finance_crash_example.json` / `EconSimV8_5_finance_crash_results.csv` — five-seed conversion-mode example with a day-60 30% financial-asset haircut.
- `EconSim_Research_Version_History_V5_to_V8_5.md/.docx` — updated research/version history.

## Caveat

V8.5 is still a toy dynamical-system test bed. Its finance layer represents abstract financial claims and transfers; it does not yet model firms issuing securities, order books, banks, leverage, interest-rate term structures, bankruptcy cascades, derivatives, or empirically calibrated investor behavior.
