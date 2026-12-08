# EconSim V8.8 — Community capital vs. market economies through an automation transition

**Model version:** `8.8-economy-comparison` (`econsim_v8_8_economy_comparison.py`, building on V8.7.3 and the V8.6.1 engine).
**Base engine:** gained more no-op hooks; still matches original V8.6 with 0 differences in any shared field.
**Money audit:** every run conserves money to ≤1e-9.
**Raw data:** `EconSimV8_8_comparison_set{A,B,C}_raw.csv`, `EconSimV8_8_strict_solvency_raw.csv`, `EconSimV8_8_strict_solvency_priority_raw.csv`.
**Consolidated scorecard:** `EconSimV8_8_scorecard.csv`.

All parameters are synthetic. These are model results under stated assumptions, not forecasts about real economies.

---

## 1. Question

Measured against the three goals:
1. **Protect the bottom** through the transition to automation.
2. **Fair play / no hoarding:** value can't pile up in a few hands.
3. **Pro-social benefit:** cooperation and community contribution.

Does the community-capital design do better than conventional market economies, and is there something in between that does better than either?

## 2. Systems compared (same physical economy for all)

| System | Essentials | Business profit | Taxes | Safety net | Social tips | Community work |
|---|---|---|---|---|---|---|
| `pure_market_no_credit` | bought with money from private firms | 100% to owners (10% of agents) | none | none | none | unpaid |
| `pure_market` | same | same | none | none; consumer credit from owners' idle cash | none | unpaid |
| `market_safety_net` | same | same | 20% wages / 40% owner income | cash top-up to 6 C/day (the essentials basket) + credit | none | unpaid |
| `market_safety_net_high` | same | same | 35% wages / 70% owner income | same | none | unpaid |
| `hybrid` | food + health via needs credits; clothes, transit, fun bought | 30% to fund, 70% to owners | 10% | needs credits for food/health + credit | none | unpaid |
| `community_65` | all via needs credits | 65% to fund / 35% to workers | none | needs credits | funded | 0.5 C/h |
| `community_80` | same | 80% / 20% | none | needs credits | funded | 0.5 C/h |

**Shared by every system:**
- Same population and archetypes, needs, recipes, input supply, ecology and governors.
- Luxury variants of each need, with satiation, choice and adaptation (V8.7.1).
- **Equal starting money supply.** In `pure_market_no_credit` and `pure_market`, which have no public spending, the fund's starting money goes to households.
- Employment by **hiring queue** (most productive first). Labor supply is scaled so ~85% of offered hours are used at baseline.
- **Automation scenario:** labor per unit falls by up to 70% between days 90 and 270. Each displaced hour adds 0.1 energy.
- **Community work:** people with spare hours contribute a share to ecological restoration, with the same propensity in every system. Systems differ only in whether it is paid.
- 360 days, 60-day burn-in, 3 seeds (2 for the public-utility and strict-solvency sets).

## 3. Fairness rules found necessary while building

Each was found by tracing a failure. Each applies identically to every system:

1. **Savings channel off.** In market systems the fund has no spending role, so bond deposits just removed money from circulation (550 C by day 30). It was inactive in community runs anyway.
2. **Labor supply calibrated.** V8.6 labor supply is ~2× demand. With a hiring queue that meant 55–60% unemployment *before* automation.
3. **Working capital = 2 days of each business's own costs**, not a flat 40 C. Market systems have twice as many businesses, so a flat amount locked up twice as much money.
4. **Upstream input payments routed the same way everywhere.** Default: paid out as upstream wages. Sensitivity run: public utility. Before this, the market systems sent them to owners as pure profit (~65% of household spending).
5. **Walking when there's no transit token.** Without it, poor agents were frozen in place.
6. **Opening stock owned equally by all households,** repaid from first profits. Before this, owners got a one-time windfall worth about half the money supply.
7. **High-wealth spending.** Cash above 30 C is spent at 5%/day on services and investment, paid as wages. Without an investment channel, a profit-collecting class with need-capped spending drains demand until the economy seizes. That's a modeling limit, not an economic finding.
8. **Public-fund surplus dividend.** A fund holding more than 5 days of obligations pays the excess out equally. The hybrid's fund had been hoarding.
9. **Benefit floor = cost of the essentials basket** (6 C/day), not below it.
10. **Strict solvency for every system** (the headline basis). Community needs-credit production is limited to what the fund can actually pay, exactly as a business is limited by its cash. Without this rule, community production continued on unpaid wages (arrears), which guaranteed "zero unmet need" by construction.
11. **Fund pays essentials first.** Social tips and community-work stipends may only use fund cash above 2 days of essential wages. Without this, the fund spent its last cash on tips and then couldn't pay food workers. Under strict solvency without this rule, 10 of 12 community settings collapsed (unmet ~80–90 h/person/day), one fell to 15.5, and only 80/20 + public utility + automation held at 0.

Rule 10 is the most important honesty correction in this round. The V8.7 results that showed zero unmet need had relied on that unpaid-wage assumption.

## 4. Results (strict solvency for all systems)

"Unmet" counts need-hours summed across food, fun, clothes and health, so it can exceed 24/day. Bottom 10% = lowest-income tenth over the post-automation window (whole run when there's no automation).

### 4a. Main case: pop 100, 70% automation, upstream paid as wages

| System | Unmet h/person/day | Bottom-10% unmet | Bottom-10% cash income C/day | Bottom-10% satiation | Wealth Gini | Top-10% wealth | Owner share of income | Tax C/day | Household debt C | Unemployment after automation |
|---|---|---|---|---|---|---|---|---|---|---|
| pure_market_no_credit | 73.7 | 90.0 | 0.00 | 0.000 | 0.96 | 0.98 | 49% | 0 | 0 | 96% |
| pure_market | 69.2 | 87.7 | 0.00 | 0.000 | 0.97 | 0.99 | 49% | 0 | 2,999 | 96% |
| market_safety_net | 43.4 | 61.7 | 0.96 | 0.015 | 0.82 | 0.73 | 26% | 93 | 2,470 | 89% |
| **market_safety_net_high** | **1.7** | **0.4** | **2.11** | 0.112 | **0.23** | **0.25** | 11% | 189 | 1,580 | 81% |
| hybrid | 33.3 | 42.3 | 0.40 | 0.032 | 0.84 | 0.73 | 34% | 20 | 2,494 | 90% |
| community_65 | 2.6 | 0.0 | 0.24 | 0.129 | 0.58 | 0.45 | 0% | 0 | 0 | 80% |
| **community_80** | **0.0** | **0.0** | 0.61 | **0.132** | 0.55 | 0.43 | **0%** | **0** | **0** | 80% |

### 4b. Other conditions (unmet h/person/day; bottom-10% unmet in brackets)

| System | Pop 100, no automation | Pop 125, 70% automation | Pop 100, 70% automation, public utility |
|---|---|---|---|
| pure_market_no_credit | 66.0 [91.6] | 75.0 [95.7] | 64.8 [77.6] |
| pure_market | 61.7 [81.7] | 73.5 [88.3] | 66.6 [83.1] |
| market_safety_net | 36.3 [58.4] | 45.3 [66.2] | **3.7 [0.4]** (Gini 0.32, tax 73/day) |
| market_safety_net_high | 4.6 [9.5] | 5.9 [0.3] | 1.5 [0.9] (Gini 0.08) |
| hybrid | 31.4 [49.2] | 33.6 [42.4] | 30.9 [37.3] |
| community_65 | 15.2 [19.1] | 18.0 [2.1] | **0.0 [0.0]** |
| community_80 | **0.0 [0.02]** | 7.5 [1.6] | **0.0 [0.0]** (Gini 0.37) |

Fund coverage (inflow ÷ obligations) for community systems is 0.47–0.93. Under strict solvency with essentials first, any shortfall falls on tips and stipends, not on essential production.

## 5. What the results say

### Goal 1 — protecting the bottom through automation

- **The community design protects the bottom's needs best**, especially with an 80/20 split. Zero unmet need with or without automation at pop 100, and zero with a public utility. Its advantage is structural: needs credits don't depend on income, so losing a job doesn't mean losing food.
- **But a well-funded conventional safety net comes close.** `market_safety_net_high` (35% wage / 70% owner tax, benefit = basket cost) keeps the bottom 10% at 0.3–0.9 unmet h/day once automation lands, and gives them **more cash** (2–3 C/day) than the community bottom (0–0.7 C/day). In the community economy, the bottom's needs are met in kind, but they have little money for luxury goods.
- **Automation helps the community fund** (coverage 0.65 → 0.81 at 80/20) because the essential wage bill falls. It hurts the low-tax market systems: unmet rises from 25 to 51 between before and after automation in `market_safety_net`.
- **Scaling is still a weakness:** at pop 125, `community_80` has 7.5 unmet (bottom 1.6) with coverage 0.60, similar to the high-tax safety net (5.9 [0.3]).

### Goal 2 — fair play / no hoarding

- **Only the community design structurally prevents capital concentration:** owner income share is 0% because there are no owners. Every market system concentrates income in owners (10–50%).
- **But the community design is *not* the most equal after automation.** Wealth Gini rises to 0.55–0.58 (top-10% share 0.43–0.45), because the people still employed keep wages plus the workers' profit share, while the unemployed get needs credits and whatever tips the fund can spare. The high-tax safety net ends more equal: Gini 0.23, or 0.08 with a public utility.
- **Debt:** every system with consumer credit builds household debt of 1,400–3,800 C. The community systems build none.

### Goal 3 — pro-social benefit

- Community work hours were essentially the same in every system (~0.4 h/person/day after automation). Propensity was set equal on purpose, so the model can't yet show the community design *creating* more cooperation. Its only difference is that the work is paid, which helps distribution, not behavior.
- Testing whether a system grows pro-social behavior needs behavior that responds to incentives, recognition and trust. That isn't modeled yet.

### Is there a better middle?

**Yes, and the report should say so plainly.**
- **A market economy with a public utility and a moderate safety net** (`market_safety_net` with public utility: 20% / 40% tax) reached 3.7 unmet (bottom 0.4) and Gini 0.32, with *lower* taxes (73 C/day) than the high-tax version.
- **The community design with a public utility** reached 0 unmet at Gini 0.37–0.46 with no taxes at all.
- **What both have in common:** upstream supply (energy, feedstock, materials) is publicly owned, and the cost of the bottom's essentials is covered collectively. That combination, more than "market vs community" as such, is what made the difference in these runs.
- **The `hybrid` as designed was the worst of the non-collapsing systems** (31–34 unmet). Its market-priced fun, clothes and transit became unaffordable for unemployed people. A better middle would guarantee *all* essentials, not just food and health.

### Overall

On these synthetic numbers, the community-capital design is **one of the two best performers**, alongside a well-funded market safety net:
- **Community capital is better on:** meeting needs, satiation, zero household debt, no capital concentration, and needing no taxes.
- **The safety net is better on:** cash income for the bottom, equality after automation, and robustness at the larger population.
- **Both depend on collective ownership of upstream supply** to stay solvent.

## 6. Caveats (read before citing any number)

- **No households.** Dependents, seniors and unemployed people have no family pooling or pensions. This makes the pure-market systems unrealistically harsh. They are included for completeness, not as a fair picture of real market economies.
- **No money creation, simplified investment, fixed cost-plus prices.** Real market economies stabilize through credit expansion, investment and price adjustment. Rule 7 is only a crude stand-in.
- **High unemployment levels** (80–96% after automation) follow from the 70% automation assumption and the queue. The point is the *relative* outcomes, not the levels.
- **Unmet-need units stack across needs,** and fun counts as an essential need in this model.
- **The ownership share** (10% of agents), tax rates, benefit level and markup are chosen settings, not calibrated values.
- **Seeds:** 2–3 per cell. Some differences, such as community_65 vs community_80, are within seed noise in some cells.

## 7. Next steps

1. **Households and pensions,** so the market baselines become realistic and the bottom is defined by household, not individual.
2. **Behavioral pro-social mechanisms:** voluntary contribution that responds to recognition, reputation and trust, to test goal 3 directly.
3. **A guaranteed-essentials hybrid** (all essentials via credits plus a market luxury layer plus a tax), the obvious "middle" candidate the data points to.
4. **Competing firms** within each luxury good (stage 2) to test whether profit sharing pushes businesses toward what people value.
5. **Calibration** of the ownership share, wage levels and the essentials basket against public data.
