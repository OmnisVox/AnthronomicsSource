# EconSim V8.7 — Community Capital Lab (stage 1: the money loop)

**Model version:** `8.7-community-capital-lab`
**Files:** `econsim_v8_7_community_capital.py` (new layer), `econsim_v8_6_real_economy_harness.py` (V8.6.1 plus no-op extension hooks), `econsim_v8_5_finance_harness.py`.
**Backward conformance:** the hooks change nothing. V8.6.1 still matches the original V8.6 with 0 differences in any shared field across the four-case check.

## Research question

Can a dual-ledger economy guarantee everyone's daily needs, where the community side is funded **only** by profit from a luxury-goods layer, with no money creation?

## What V8.7 adds

**Two ledgers**
- **Needs ledger (unchanged):** daily essential credits per agent. They expire, can't be saved, and aren't money.
- **Money (C):** earned from wages, profit shares and social tips. Spent on luxury goods.

**Luxury business (MAKER sector)**
- Takes in the purchase price (`luxury_price`, default 4).
- Pays its costs as it produces: manufacturing labor at `luxury_base_wage`, plus materials and energy at input prices.
- Can't produce what it can't pay for (`luxury_money_blocked_units` records this).
- Keeps `working_capital_target` in cash. Profit above that is split: `profit_fund_share` to the community fund, the rest to workers by hours. `ownership_mode = community` sends all profit to the fund.

**Community fund**
- Starts with `fund_initial`. It **cannot create money**: it can only go below zero by `deficit_limit` (default 0).
- Pays: essential-sector wages (`essential_wage`; 0 = essentials treated as automated), infrastructure maintenance and expansion (`infrastructure_price` per material unit, paid out as community wages), and the social-tip dividend (`tip_funding = fund`; `none` makes tips non-monetary).
- Unpaid obligations are recorded as **arrears**, never quietly covered. A fund that can't pay can't build new capacity (`fund_gates_expansion`).
- Income: the profit levy, plus input purchases by businesses (the community utility; `inputs_paid_to = external` sends that money out of the economy instead).

**Demand:** luxury purchase probability now rises with wealth (`luxury_demand_elastic`). Before, it was fixed regardless of how much money an agent had.

**Known simplifications:** labor is pooled, so a business's "workers" are every labor provider, weighted by hours. Construction labor isn't a separate physical labor draw. There is only one luxury good.

## Logging and status

- **Money audit, every day:** total money = initial money − external outflow. Residual is about 5e-12 (roundoff). It caught a real bug during development: infrastructure payments were disappearing, 273 C over 120 days.
- **`EconSimV8_7_money_daily.csv`:** fund balance and change, arrears, every inflow and outflow (due vs paid), luxury revenue, cost, profit, units made and sold, money-blocked production, business cash, household money, wealth Gini, p10/p50/p90, top-10% share, daily income Gini, and agents who can't afford a luxury good.
- **`EconSimV8_7_agent_daily.csv`** (when `distribution_log_agents = true`): per agent per day, with archetype, wealth, income by source (wages, profit, tips), luxury spending, labor hours, needs debt and morale.
- **Summary fields:** `fund_regime` (STABLE / DRAWDOWN / INSOLVENT), `fund_coverage_ratio` (inflow ÷ obligations), levy share of fund inflow, income shares by source, wealth and income Gini, and a breakdown by archetype.

## First result (pop 100, 120 days, 3 seeds, 24 settings)

Raw data: `EconSimV8_7_first_sweep_raw.csv`.

| Setting | Fund coverage | Result |
|---|---|---|
| Essentials automated, tips funded, ≥80% of profit to fund | 0.98–1.00 | **Fund balances**; needs met; no arrears |
| Essentials automated, tips funded, 50% of profit to fund | 0.76–0.81 | Slow insolvency (~20% short) |
| Essential workers paid wages by the fund | 0.22–0.61 | **Insolvent in every setting.** Essential labor costs ~245 C/day; the whole luxury sector takes in ~90–130 C/day |
| No essential wages *and* non-monetary tips | — | Degenerate: no money reaches households, so luxury sales stop |

**Why the paid-wages case fails.** It isn't production capacity (MAKER was never capacity-limited) and it isn't business cash (0 money-blocked units). In a closed loop, money the fund pays out comes back **only** when households spend it on luxury goods. Within about 15 days, households were holding ~950 C idle: the fund's 500 C starting endowment ended up in household savings and stayed there. One luxury good with a purchase cooldown caps spending at ~30 purchases a day.

The accounting identity behind this: with stable household and business balances, fund inflow equals fund outflow automatically. So **the fund is sustainable exactly when households spend what they earn and the luxury layer is big enough to absorb that spending.** The profit split decides how much luxury volume is needed per C of community obligation. It can't make up for a luxury layer that's too small, or for money that sits idle.

**What this means for the thesis**
1. The mechanism works as an accounting loop, and the model shows the conditions where it balances.
2. Whether it can carry the full cost of needs, including paying essential workers, depends on the **size and variety of the luxury layer** and on **how money circulates**. With one product and the current demand rule, it can't.
3. Idle savings are the leak. That's a real economic point, not a modeling bug. Options to test: demurrage (money that slowly expires, like the needs credits do), more luxury products and services, or fund investment in luxury capacity.

## Stage 2 (next)

Competing luxury businesses with different products, quality and prices, and consumers who choose by value. That tests the incentive hypothesis (profit sharing pushes firms toward things people want) and grows the luxury layer, the binding constraint found above. Also planned: separate construction labor, labor assigned by sector, and a savings/demurrage experiment.

All prices, shares and coefficients are synthetic model units. These are model results, not real-world forecasts.
