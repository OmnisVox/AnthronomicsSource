# EconSim V8.7.3 — Floor-only luxury brake, savings channel, and a correction

**Model version:** `8.7.3-community-capital-savings`
**Base engine:** one more no-op hook (`_luxury_eco_pressure`); still matches original V8.6 with 0 differences in any shared field.
**Raw data:** `EconSimV8_7_3_savings_sweep_raw.csv` (pop 100/125 × fund share 50/65/80% × savings on/off × 2 seeds × 360 days).

## Changes

**1. Luxury ecology brake now acts only near the floors** (`luxury_eco_throttle_mode = "floor"`, the new V8.7 default). There's no brake while ecology is above the soft floor (50). It ramps to the full `discretionary_cut_max` at the hard floor (35). The old behaviour is available as `"target"`, where pressure is measured from the target of 70 and brakes almost always.

Over a year, ecology with the floor-only brake: last-60-day mean 49.2–52.7, minimum 43.9–48.0. Unmet needs were 0 in every run.

**2. Savings channel** (`savings_enabled`). Each day, households deposit `savings_rate` (25%) of cash above a buffer (3 average luxury purchases) into community bonds. The fund can spend that money. Households redeem when their cash falls below one purchase. Bonds pay ~3.7%/year from the fund. Logged: bonds outstanding, the fund's net position (cash − bonds), deposits, redemptions, redemptions the fund couldn't meet, and interest. New fund status `FUND_BORROWING_TO_COVER_GAP`: the fund pays its bills only because its net position is falling.

## Results

**The savings channel had no effect:** bonds outstanding were 0 in every run. Households never held more than the buffer (~24 C); they carry ~7–9 C each, about one luxury purchase. There are no idle household savings to recycle. Lowering the buffer would just shuffle everyday spending cash in and out of bonds.

**Status:** kept in the code (it would matter in a richer or more unequal population), but it doesn't change the current results.

## Correction to V8.7.2

V8.7.2 said "idle money is the leak." **That's only true for money held inside businesses**, where larger working capital or retained profit did lower coverage. It is **not** true for households.

The actual mechanism (no-savings runs, 360 days):

| Pop | Fund share | Luxury revenue/day | Luxury profit/day | Fund inflow/day | Obligations/day |
|---|---|---|---|---|---|
| 100 | 50% | 391 | 242 | 178 | 201 |
| 100 | 65% | 369 | 228 | 203 | 203 |
| 100 | 80% | 324 | 200 | 208 | 208 |
| 125 | 50% | 413 | 258 | 188 | 256 |
| 125 | 65% | 408 | 255 | 224 | 255 |
| 125 | 80% | 397 | 247 | 255 | 258 |

- **Luxury demand saturates.** Raising the workers' share from 20% to 50% raises luxury revenue only ~20% at pop 100, and ~4% at pop 125. People buy luxury goods when a need comes up, and satiation slows needs down, so extra income can't turn into proportionally more spending.
- **So the fund balances when** *fund share × luxury profit + utility revenue ≥ community obligations*. That's ~200 C/day at pop 100 and ~256 at pop 125. Luxury profit is roughly fixed at 200–260 C/day, so the balancing fund share is ~65% at pop 100 and ~80% at pop 125.
- **Obligations grow with population; luxury profit barely does.** That's why the required fund share rises with population.

## What this means

The question isn't how to stop money sitting idle. It's **how large luxury profit can be compared with the cost of community obligations.** Levers that act on that directly:
- Lower community costs per person. For example, do automated essentials need paid labor? How large should the social-tip dividend be?
- Raise luxury profit per person. More goods not tied to a need, or better margins.
- A different fund rule, such as a share of revenue.

And, as requested, test the whole design against a **conventional-economy baseline** and hybrids between the two, in the same engine and with the same metrics.

All parameters are synthetic. These are model results, not real-world forecasts.
