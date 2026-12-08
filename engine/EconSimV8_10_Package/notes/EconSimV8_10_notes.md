# EconSim V8.10 — Base dividend and capped community investment

**Model version:** `8.10-base-dividend-community-investment` (`econsim_v8_10_invest.py`, on top of V8.9).
V8.9 gained one no-op hook (`_fund_first_basis`). V8.6.1 still matches original V8.6 with 0 differences in any shared field.
**Money audit:** conserved to ≤1e-10 in every run. Share-pool cash counts as money; shares are claims.
**Raw data:** `EconSimV8_10_raw.csv` (pop 100, `community_dynamic`, 360 days; 3 seeds in the main comparison, 2 in the dividend sweep).
All parameters are synthetic.

## What's new

**1. Base dividend for everyone** (0.5 C/person/day by default). It's paid before the contributor dividend. Both are lower priority than essential wages, so a short fund cuts dividends, never needs. People who can't contribute (dependents, and seniors with no capacity) now receive cash.

**2. Capped community investment ("community shares")**
- **Saving.** Anyone holding cash above a buffer (1.5 average luxury purchases, ~12 C) deposits 20% of the excess per day, up to 80 C of shares per person.
- **Productive use.** The share pool buys automation for community luxury businesses, one 2% step at a time, wherever it saves the most labor cost per C. Purchases are paid as installation wages, so the money keeps circulating.
- **Capped return.** Each business pays investors up to ~11%/year on the capital invested in it. That comes out of profit after the needs claim and before the workers' bonus. Nothing is guaranteed; if profit is short, so is the return.
- **No control, no hoarding.** Shares carry no governance rights, can't be sold or transferred, are capped per person, and can be redeemed at par from the pool's cash reserve (25% of shares outstanding).

## Two fixes during the round

1. **Startup reserve.** The "essentials first" reserve was sized from a running average of essential wages that started near zero (38 C vs a real ~150 C). In the first days the new dividends drained the fund, essential production was blocked, and unmet need appeared (2.1 h/person/day). The estimate now starts at 150 C and adapts. The fix is in V8.10 only, so earlier versions stay reproducible.
2. **"Needs first" now means the floor only.** The fund's first claim on profit had counted every obligation, including the contributor dividend and community-work stipends. Adding the base dividend made it swallow all profit, leaving nothing for workers' bonuses or investor returns. The claim now covers essential wages, upkeep and the base dividend. Contributor rewards come out of what's left.

## Results

### Base dividend and investment across automation levels

| Automation | Investment | Unmet | Cash for people who can't contribute, C/day | Base-dividend coverage | Fund coverage | Workers' profit C/day | Contributor dividend C/day | Hours offered | Wealth Gini |
|---|---|---|---|---|---|---|---|---|---|
| 0% | off | 0.00 | 0.14 | 0.26 | 0.60 | 4.3 | 0.0 | 0.71 | 0.30 |
| 0% | on | 0.00 | 0.14 | 0.25 | 0.60 | 4.4 | 0.0 | 0.71 | 0.31 |
| 70% | off | 0.00 | 0.36 | 0.78 | 0.79 | 32.1 | 34.3 | 0.58 | 0.26 |
| 70% | on | 0.00 | 0.35 | 0.77 | 0.78 | 31.6 | 32.4 | 0.58 | 0.26 |
| 100% | off | 0.00 | 0.38 | 0.83 | 0.83 | 18.5 | 44.2 | 0.38 | 0.25 |
| 100% | on | 0.00 | 0.38 | 0.82 | 0.83 | 18.5 | 43.4 | 0.38 | 0.25 |

Contribution still pays in every row: the correlation between contribution and income is 0.97–0.98, and the top fifth of contributors earns 3–4× the bottom fifth.

### Base dividend size (70% automation, investment on)

| Base dividend C/day | Cash for people who can't contribute | Bottom-10% cash | Workers' profit | Contributor dividend | Fund coverage | Hours offered | Gini |
|---|---|---|---|---|---|---|---|
| 0.0 | 0.01 | 0.00 | 41.9 | 43.3 | 0.83 | 0.58 | 0.29 |
| 0.5 | 0.35 | 0.50 | 31.6 | 32.4 | 0.78 | 0.58 | 0.26 |
| 1.0 | 0.64 | 0.99 | 23.0 | 15.7 | 0.70 | 0.60 | 0.24 |

### Investment detail (investment on)

| Automation | Shares per person | Share of people holding shares | Shares Gini / top-10% share | Capital invested | Luxury automation added | Realized annual return | Redemptions the pool couldn't meet (C, whole run) |
|---|---|---|---|---|---|---|---|
| 0% | 0.45 | 15% | 0.91 / 88% | 39 | 11% | 1.5% | 1,713 |
| 70% | 2.01 | 21% | 0.91 / 88% | 161 | 38% | 3.4% | 708 |
| 100% | 1.16 | 22% | 0.89 / 81% | 115 | 34% | 3.2% | 4,322 |

## What the results say

**1. The base dividend does its job.** People who can't contribute get cash: 0.35–0.38 C/day with automation and 0.14 C without, up from about zero. Needs stay fully met, hours offered don't change, and inequality falls (Gini 0.29 → 0.24 as the dividend rises from 0 to 1 C).

**2. The base dividend competes with contributor rewards.** Every C/day of base dividend comes mostly out of the workers' bonus and the contributor dividend. At 1 C/day the contributor dividend falls by almost two-thirds (43 → 16 C/day), and fund coverage drops from 0.83 to 0.70. Hours offered didn't fall in these runs, but the drive stress test in V8.9 showed labor can bind when motivation is low. **The dividend size is a real policy dial between dignity for non-contributors and reward for contributors.** 0.5 C/day looks like a reasonable middle.

**3. The investment mechanism works as designed, but makes little difference yet.**
- No hoarding and no control: holdings stayed far below the 80 C cap (average 0.5–2 C), shares can't be traded, and they carry no control.
- Shares *are* concentrated among the people with spare cash, the active contributors (top 10% hold 81–88% of shares), but the amounts are small and capped.
- It added 11–38% automation to luxury businesses, without measurably raising luxury profit, fund coverage or incomes.

Why so small:
- **Cash savings are small in this economy.** Most people hold less than ~12 C, so there's little to invest.
- **Luxury businesses use a small share of total labor,** so automating them saves little.
- **After the needs claim, little profit is left for returns:** a realized 1.5–3.4%/year against an 11% cap.

**4. A real flaw: savers can't always get their money back.** The pool spends most of its cash on automation, and the 25% liquidity reserve wasn't enough. Over a year, 700–4,300 C of redemption requests went unmet. A real version needs a stronger guarantee: a bigger reserve, a fund backstop, or gradual redemption backed by the capital itself. Without that, the shares aren't a trustworthy place to save.

## Caveats

- Automation in this round can only be bought for luxury businesses. Essential-sector automation still follows the economy-wide schedule.
- No households, so "can't contribute" is defined by individual capacity (dependents, seniors).
- Parameters (buffer, deposit rate, return cap, automation cost) are synthetic and untested beyond these runs.
- 2–3 seeds per cell.

## Next

1. **Fix redemption liquidity** (reserve sizing or a fund backstop) so savings are always retrievable.
2. **Let investment fund essential-sector automation too.** That's where most labor cost sits, so it's where savings would matter most for the fund.
3. **Tune the base-dividend vs contributor-reward balance under the low-drive scenario,** where labor can bind.
4. **Households**, then competing luxury businesses (the incentive hypothesis).
