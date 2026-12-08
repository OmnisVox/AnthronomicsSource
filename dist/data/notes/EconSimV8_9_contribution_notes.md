# EconSim V8.9 — Contribution choice: do people still contribute when needs are guaranteed?

**Model version:** `8.9-contribution-lab` (`econsim_v8_9_contribution.py`, on top of V8.8).
V8.8 gained one no-op hook (`_split_profit`). V8.6.1 still matches original V8.6 with 0 differences in any shared field.
**Money audit:** conserved to ≤5e-10 in every run.
**Raw data:** `EconSimV8_9_main_raw.csv`, `EconSimV8_9_drive_raw.csv`, `EconSimV8_9_bonus_raw.csv`.
All behavioural parameters are synthetic. These are model results, not forecasts.

## What's new

Until V8.8, everyone offered fixed hours regardless of reward. V8.9 makes contribution a choice.

**1. Drive.** Each person has a fixed drive, drawn from a lognormal distribution (σ = 0.5). Some people want more and will work for it; others are content with the floor.

**2. Daily choice of paid work.** Each day, a person chooses what share of their capacity to offer:

> value = drive × reward per offered hour × money value(wealth) + urgency
> share offered = logistic(4 × (value − leisure cost 0.4))

- *Reward per offered hour* is the work income people actually received yesterday, divided by the hours they offered. That captures job scarcity: offering an hour when there's little work pays little.
- *Money value* = 1 / (1 + wealth/12). Extra money matters less the more you have.
- *Urgency* rises only when a person recently couldn't get an essential, because it was unaffordable or out of stock. In needs-credit systems needs are met, so urgency stays near zero. **This is the main motivational difference between the systems.**

**3. Community-work choice.** People can give part of their spare time to community work. They value any stipend plus recognition, scaled by their social trait.

**4. Work-sharing.** The hours the economy needs are shared in proportion to hours offered. Offering more means working more and earning more. This also fixes the "last jobs" capture found earlier at 95% automation.

**5. `community_dynamic`, a new design option.** Same as community_80, except:
- **Needs first.** Profit first covers the fund's expected daily obligations.
- **Then contributors.** Contributors get a bonus of 0.5 C per hour actually worked, capped at 50% of a business's distributable profit.
- **Then the community.** Any remainder goes to the fund.
- **No workers means no workers' share,** and everything goes to the fund. This replaces the code fallback with an explicit rule.
- **The social dividend goes to contributors,** in proportion to hours of paid work plus community work. Needs credits stay unconditional for everyone.

**One fix during the round:** the first version measured reward per hour *worked*. At high automation, a few remaining hours got credited with all non-production pay, including money that had fallen back to the fund, so reward appeared to be 40–58 C/hour. Replaced with reward per hour *offered*, from money actually received. All results below are from the corrected version.

## Results (pop 100, 360 days, 3 seeds, strict solvency, work-sharing)

### Main comparison

| System | Automation | Unmet h/person/day | Bottom-10% unmet | Hours offered (share of capacity) | Contribution ↔ income correlation | Income/day, top vs bottom contributor fifth | Wealth Gini | Fund coverage | Bottom-10% cash C/day |
|---|---|---|---|---|---|---|---|---|---|
| market_safety_net | 0% | 13.9 | 51.9 | 0.80 | 0.14 | 4.7 vs 4.2 | 0.50 | 0.35 | 2.05 |
| market_safety_net | 70% | 6.5 | 6.6 | 0.65 | 0.07 | 4.2 vs 4.1 | 0.51 | 0.36 | 1.94 |
| market_safety_net | 100% | 4.4 | 0.05 | 0.58 | 0.08 | 4.0 vs 3.7 | 0.47 | 0.38 | 1.52 |
| market_safety_net_high | 0% | 2.5 | 7.2 | 0.78 | 0.63 | 4.9 vs 3.7 | **0.16** | 0.65 | **3.20** |
| market_safety_net_high | 70% | 1.1 | 1.6 | 0.65 | 0.43 | 4.6 vs 3.6 | **0.16** | 0.83 | 2.88 |
| market_safety_net_high | 100% | 1.0 | 1.7 | 0.59 | 0.37 | 4.4 vs 3.5 | 0.17 | 0.86 | 2.47 |
| community_80 | 0% | **0.0** | 0.02 | 0.73 | **0.96** | 5.2 vs 1.1 | 0.33 | 0.60 | 0.01 |
| community_80 | 70% | **0.0** | 0.00 | 0.59 | **0.96** | 4.9 vs 1.4 | 0.29 | 0.83 | 0.76 |
| community_80 | 100% | **0.0** | 0.00 | 0.47 | **0.95** | 4.5 vs 1.4 | 0.27 | 0.86 | 0.72 |
| community_dynamic | 0% | **0.0** | 0.03 | 0.70 | **0.98** | 5.0 vs 1.2 | 0.31 | 0.74 | 0.01 |
| community_dynamic | 70% | **0.0** | 0.00 | 0.57 | **0.98** | 5.0 vs 1.2 | 0.30 | **0.93** | 0.00 |
| community_dynamic | 100% | **0.0** | 0.00 | 0.35 | **0.98** | 4.3 vs 1.1 | 0.27 | **0.94** | 0.00 |

"Hours offered" is the no-automation level for 0%, and the post-automation level for 70% and 100%. Labor was never the binding limit at baseline drive (labor-limited units ≈ 0).

### Stress test: lower drive (people value free time more; no automation, 2 seeds)

| System | Leisure cost | Unmet | Bottom-10% unmet | Hours offered | Labor-limited units/day |
|---|---|---|---|---|---|
| market_safety_net | 0.8 / 1.2 | 12.9 / 13.8 | 49.8 / 54.1 | 0.69 / 0.57 | 0.1 / 61 |
| market_safety_net_high | 0.8 / 1.2 | 2.4 / 4.8 | 6.7 / 13.5 | 0.66 / 0.59 | 0.7 / 175 |
| community_80 | 0.8 / 1.2 | 4.0 / 7.4 | 5.8 / 10.5 | 0.90 / 0.94 | 69 / 70 |
| community_dynamic | 0.8 / 1.2 | 4.1 / 6.1 | 4.0 / 6.3 | 0.83 / 0.87 | 93 / 92 |

### Reward sweep: per-hour profit bonus (community_dynamic, 70% automation, 2 seeds)

| Bonus C/hour | Hours offered after automation | Reward per offered hour | Fund coverage | Workers' profit C/day | Unmet |
|---|---|---|---|---|---|
| 0.00 | 0.53 | 0.57 | 0.94 | 0.0 | 0.0 |
| 0.25 | 0.56 | 0.64 | 0.93 | 10.0 | 0.0 |
| 1.00 | 0.61 | 0.76 | 0.93 | 22.2 | 0.0 |
| 2.00 | 0.61 | 0.78 | 0.93 | 22.9 | 0.0 (cap binds) |

## What the results say

**1. People still contribute when their needs are guaranteed, though somewhat less.** With no automation, people offered 70–73% of their capacity in the community systems vs 78–80% in the market systems: about 10% less. At baseline drive that never caused a labor shortage. The drop comes from losing urgency: nobody works out of fear of going without.

**2. In the community designs, contribution is what pays.** The correlation between hours contributed and income is 0.95–0.98, and the top fifth of contributors earns about 4× the bottom fifth. In the market systems the link is much weaker (0.07–0.63), because ownership and benefits matter more than effort. This is the clearest support yet for the "reward contributors" principle.

**3. The per-hour bonus works, and in an automated economy it costs nothing.** Raising it from 0 to 1 C/hour raised hours offered by ~15% (0.53 → 0.61), with no change to fund coverage or needs, because needs are funded first. Beyond ~1 C/hour the 50% cap binds.

**4. `community_dynamic` keeps the fund healthier than a fixed 80/20 split:** coverage 0.74–0.94 vs 0.60–0.86, with the same zero unmet need and similar equality.

**5. Low drive is a real risk for the community design.** It meets everyone's needs, so it needs *more* labor than a market economy that lets poor people go without. When people value free time more, the community systems hit labor limits (69–93 units/day) and unmet need appears (4–7 h/person/day), about the same as the high-tax market (2.4–4.8) and far better than the moderate one (13–14). Guaranteeing needs doesn't make labor optional until automation covers it.

**6. Trade-offs to be honest about**
- **The high-tax market safety net remains the most equal** (Gini 0.16–0.17 vs 0.27–0.33) and gives the bottom 10% the most cash.
- **In `community_dynamic` the bottom 10% has zero cash income.** By design, the dividend goes only to contributors. That includes dependents and seniors who *can't* contribute: their needs are met, but they have no spending money. **The design should give people who can't contribute a base dividend.** That's a design decision, not a model result.
- **At full automation, `community_dynamic` hours offered fall to 35%** and participation to 83%, because there's little paid work to offer. That's expected, not a failure: needs stay met and the fund stays at 0.94.

## Caveats

- The choice model (steepness, leisure cost, drive spread, urgency) is a plausible, standard form with synthetic values. The *direction* of effects is more trustworthy than the levels.
- Labor was never binding at baseline drive, so lower contribution had no cost there. The drive stress test is the more informative experiment.
- Still no households or pensions, so dependents and seniors have no family support in any system.
- 2–3 seeds per cell.

## Next (from Adrian's notes)

**A saving and investment mechanism that can't be used to hoard or take control:**
- **Capped, non-voting community investment shares.** Contributors can invest savings in community enterprises (luxury-business expansion) and earn a capped return out of profit, ahead of the community remainder. The shares carry no control rights, can't be transferred, and holdings are capped per person.
- **Excess above the cap slowly returns to the fund** (demurrage on hoards only), so saving is rewarded and hoarding isn't possible.
- **A base dividend for people who can't contribute,** so the bottom isn't money-less.
- Then measure whether investment raises luxury capacity and income without concentrating wealth or control.
