# EconSim V8.7.2 — Why pop 125 fell short, and the profit-split frontier

**Model version:** `8.7.1-community-capital-luxury-needs`, plus one optional mechanism (`reinvest_share_when_short`, default 0, rejected below).
**Base engine:** unchanged since V8.7.1; still matches original V8.6 with 0 differences in any shared field.
**Raw data:** `EconSimV8_7_2_split_eco_sweep_raw.csv`.

## 1. Cause of the pop 125 shortfall: the ecology governor's luxury throttle

**Symptom:** at pop 125 with 100% of profit to the fund, coverage was 0.75–0.81. Needs were still met physically.

**Diagnosis** (pop 100 vs 125, per person, days 60–180):
- Essential wages due per person were the same (1.38 vs 1.39), and so were tips. Costs scale linearly with population.
- Luxury revenue per person fell (2.79 → 2.25 C/day), while household money per person rose (6.4 → 8.1). People had money and nothing to buy.
- Fine-dining and premium-entertainment shelves were almost empty (inventory ~0.5 vs 8–10).
- No labor, energy, feedstock or money limits were binding.

**Cause:** the ecology governor cuts discretionary (luxury) production by up to `discretionary_cut_max` = 0.75 × ecology pressure. Pressure is measured from a target of 70. Ecology sits around 50 in every run, so pressure is ~0.55 at pop 125 and the throttle cuts luxury output by ~40% even when ecology is stable and far above its floors.

**Test** (pop 125, 100% to fund, 240 days): throttle off → coverage **1.00** (from 0.80); ecology ends 49.6 vs 50.7; ecology minimum is the same.

**Year-long frontier** (pop 125, 3 seeds, 360 days):

| Fund share | Throttle | Coverage | Ecology, last 60 days | Ecology min | Ecology trend |
|---|---|---|---|---|---|
| 80% | 0.00 | 0.99 | 50.2 | 43.9 | +0.005/day |
| 80% | 0.25 | 0.89 | 49.7 | 44.1 | 0.000 |
| 80% | 0.50 | 0.78 | 50.5 | 44.4 | +0.015 |
| 80% | 0.75 (current default) | 0.65 | 51.0 | 46.0 | −0.002 |
| 65% | 0.00 | 0.89 | 49.3 | 43.9 | +0.014 |
| 65% | 0.75 | 0.58 | 50.2 | 44.9 | +0.009 |

The throttle buys about 1 point of end ecology (≈2 at the minimum) and costs about a third of the fund's coverage. Ecology is flat or rising at every throttle level. The governor's other tools (restoration gain, park triggers) keep running.

**Decision for you:** in community-capital runs, lower `governors.ecology.discretionary_cut_max` (0 to 0.25), or redesign the throttle so it only acts near the soft or hard floor. I haven't changed the default, because it affects every earlier result. A better long-term tool is probably an **ecological fee**: luxury buyers pay extra in proportion to the good's footprint, and the fund spends it on restoration. That keeps luxury income and still prices the damage. Not built yet.

## 2. Profit-split frontier (ecology throttle off, 240 days, 2 seeds)

| Pop | Fund share / workers | Coverage | Worker profit share of household income | Wealth Gini |
|---|---|---|---|---|
| 100 | 50 / 50 | 0.89 | 31% | 0.29 |
| 100 | **65 / 35** | **0.999** | 22% | 0.29 |
| 100 | 80 / 20 | 1.000 | 12% | 0.28 |
| 125 | 50 / 50 | 0.76 | 31% | 0.30 |
| 125 | 65 / 35 | 0.89 | 22% | 0.29 |
| 125 | **80 / 20** | **0.997** | 12% | 0.31 |

With the throttle off, **pop 100 balances with workers keeping 35% of profit**, and pop 125 balances at 20%. Needs were fully met in every cell (unmet 0.000). With the throttle on (the earlier V8.7.1 runs), pop 100 needed 80–100% to balance.

## 3. Rejected method: retaining profit to expand when stocks run low

`reinvest_share_when_short = 0.5` keeps half of distributable profit on days a business is running short, and makes it available for expansion.

**Result:** coverage *fell* in every cell (pop 100, 50/50: 0.89 → 0.74; pop 125, 65/35: 0.89 → 0.65). Installed capacity didn't grow. Luxury expansion is limited by the material bank and the production governor, not by business cash, so the retained money just stopped circulating. Same failure as the earlier `working_capital_target = 200` test (coverage 0.80 → 0.56).

**Status:** rejected; default stays 0. The setting is kept so the result can be reproduced.

## 4. The main finding so far: idle money is the leak

Every result points the same way. In a closed loop with no money creation, the fund balances exactly when the money it pays out comes back through spending. Anything that holds money still lowers coverage: household savings, business reserves, retained profit.

Household luxury demand is bounded by **how often needs come up**. Satiation slows needs down, and adaptation weakens the pull of luxury. So a larger worker share of profit becomes household money that partly sits idle. That's why higher worker shares fall short.

Levers that address that directly (none built yet):
1. **More general discretionary goods** not tied to a need (like MAKER), so spending isn't capped by need frequency.
2. **Demurrage:** money slowly loses value, as needs credits already do. This pushes circulation, but it's a strong policy choice.
3. **A savings channel:** households can lend idle money to the fund, for example for infrastructure, and get paid back later. This keeps savings voluntary.
4. **Fund revenue share instead of profit share:** a small cut of sales, which is less sensitive to cost structure.

## Status

The community-capital economy funds everyone's needs, including paid essential workers, from business profit alone:
- at pop 100 with workers keeping up to 35% of profit, and
- at pop 125 with workers keeping 20%,

provided the ecology governor doesn't throttle luxury production. Ecology stays flat or rising over a year either way. All parameters remain synthetic. These are model results, not real-world forecasts.
