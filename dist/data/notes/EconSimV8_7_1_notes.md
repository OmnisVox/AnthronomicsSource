# EconSim V8.7.1 — Luxury variants of each need, satiation, and choice

**Model version:** `8.7.1-community-capital-luxury-needs`
**Files:** `econsim_v8_7_community_capital.py`, `econsim_v8_6_real_economy_harness.py` (V8.6.1 plus no-op hooks; still matches original V8.6 with 0 differences in any shared field).

## Research question

Can a luxury layer covering *every* need, not just one MAKER good, carry the community fund, including wages for essential workers?

## Mechanisms added

**1. Luxury variant of each need, each run by its own business**

| Good | Need | Price | Recipe per unit | Satiation | Lasts (half-life) |
|---|---|---|---|---|---|
| Fine dining | Food | 6 | 1.0 h labor, 0.08 energy, 0.9 feedstock, 2 h lead, 4%/day spoilage | 1.0 | 16 h (basic: 0.3, 8 h) |
| Premium entertainment | Fun | 6 | 1.5 h labor, 0.10 energy | 1.0 | 24 h (basic: 0.3, 8 h) |
| Designer clothing | Clothes | 14 | 3.0 h labor, 0.12 energy, 1.0 bulk, 24 h lead | 1.0 | 10 days (basic: 0.4, 3 days) |
| Premium / preventive care | Health | 10 | 3.0 h labor, 0.12 energy, 0.6 medical | 1.0 | 5 days (basic: 0.3, 2 days) |

Each luxury service sits at the same location as its basic counterpart. It has its own inventory, production, capacity control, material wear and eco footprint. It competes with essentials for labor, energy and inputs, with essentials produced first. Each has a money account: it pays its own costs, pays for its own expansion out of cash above working capital, and splits profit between the community fund and workers.

**2. Satiation stock per need** (food, fun, clothes, health)
- A purchase raises satiation to the good's level. It then fades with that good's half-life, so durables last longer.
- While satiated, the need comes back more slowly: growth × (1 − 0.6 × satiation). For health, the care-event risk is reduced the same way.
- Morale rules are unchanged. Satiation is a separate outcome.

**3. Logit choice** when a need comes up
- Benefit = 4 × (satiation level − habit) for each option.
- The luxury option also has a price cost: price × 1.0 / (1 + wealth/10). Price hurts less the richer the agent is.
- Basic goods use needs credits; luxury goods use money. An agent can only choose luxury if they can afford it.
- If the luxury counter is empty, the agent gives up after the patience window and gets the basic good.
- An essential order that is still open (deferred) is always retried as the basic good.
- Choices use their own random stream.

**4. Hedonic adaptation.** Each agent has a habit level per need that tracks experienced satiation with a 10-day half-life. "Felt satisfaction" = satiation − habit. Regular luxury buyers feel less from it over time, and its pull on their choices weakens.

**Transit** has no luxury variant this round: a premium ride has no clear satiation effect.

## Logging added

- `money_daily`: per business revenue, profit, units sold and cash. Per need: mean satiation, felt satisfaction, habit, luxury share of purchases, basic vs luxury purchase counts. Plus a satiation index and felt-satisfaction index.
- `agent_daily` (when enabled): satiation and habit per need for every agent.
- Summary: luxury share per need, satiation and felt satisfaction, satiation by archetype, and a per-business ledger (revenue, profit to fund, profit to workers, investment, cash, money-blocked units).
- The money audit still holds (residual ~1e-12). Businesses now pay for their own expansion; before, the fund paid for MAKER's.

## Results

### 120 days, pop 100, 3 seeds: luxury goods on vs off (`EconSimV8_7_1_luxury_sweep_raw.csv`)

| Essential workers | Profit to fund | Coverage, no luxury goods | Coverage, with luxury goods |
|---|---|---|---|
| Paid by fund | 50% | 0.24 | 0.74 |
| Paid by fund | 80% | 0.30 | 0.99 |
| Paid by fund | 100% | 0.35 | 1.00 |
| Automated | 50% | 0.77 | 1.00 |
| Automated | 80–100% | 0.99–1.00 | 1.00 |

Two effects:
1. **More spending flows back.** Luxury revenue rises from ~123 to ~280–335 C/day when essentials are paid.
2. **Luxury purchases reduce what the fund has to pay.** People who buy fine dining with their own money aren't consuming basic meals, so essential wages due fall from ~245 to ~205 C/day.

Needs stay fully met in every cell.

### 360 days, 4 seeds, paid essential workers

| Case | Coverage | Arrears added per day | Result |
|---|---|---|---|
| Pop 100, 100% of profit to fund | 1.00 | 0.0 in every seed | **Fund stable for a full year** (~400–430 C), needs met, wealth Gini ~0.29 |
| Pop 100, 80% to fund | 0.98–0.99 | 0–6, intermittent | ~1% short; small, recurring arrears |
| Pop 100, 50% to fund | 0.72–0.76 | ~40 | ~25% short, steady |
| Pop 125, 100% to fund | 0.75–0.81 | ~37–56 | **Does not scale**: ~20% short |

## How to read this

- **In this model, the dual-ledger economy can fund everyone's daily needs, including paying essential workers, from business profit alone, at pop 100.** It needs nearly all profit to go to the fund. At 80/20 it's about 1% short.
- **There's a tension with the "split with workers" goal.** At 100% to fund, luxury-sector workers get their base wage but no profit share. Closing the 80/20 gap is the practical target. Candidates: luxury prices, working-capital rules, or the fund taking a small share of revenue instead of profit.
- **Pop 125 breaks it,** even though needs are still met physically. Essential costs grow with population, but luxury income doesn't grow as fast. The cause isn't diagnosed yet: possibly luxury capacity, purchasing power per person, or habit. That's the next thing to investigate.
- **Designer clothing almost never sells** (~0.7% of clothing purchases), because agents rarely hold 14 C when the need comes up. Its price or wear rate needs a look.
- **The 80% and 50% fund status columns read INSOLVENT.** The classifier flags any arrears in the tail. "Coverage" and "arrears per day" give the size of the gap.

## Caveats

All prices, recipes, satiation levels, half-lives and choice weights are synthetic and documented above, so they can be calibrated or swept. Labor is still pooled. Construction labor isn't a separate draw. Runs shorter than the burn window (60 days by default) include the startup transient in their summaries. These are model results, not real-world forecasts.

## Next

1. Diagnose the pop 125 shortfall.
2. Find the lowest fund share that balances when luxury firms keep a workers' profit share.
3. Stage 2: competing firms within each luxury good (quality, price, product choice), to test whether profit sharing pushes businesses toward what people value.
