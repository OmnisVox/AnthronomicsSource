#!/usr/bin/env python3
"""EconSim V8.10 Base Dividend + Capped Community Investment.

Builds on V8.9 (contribution choice, needs-first profit split).

1. Base dividend.  Everyone receives `base_dividend_per_capita` per day, whether or
   not they can contribute.  It is paid before the contribution dividend (both are
   lower priority than essential wages, so a short fund cuts dividends, never needs).

2. Capped community investment ("community shares").
   * Saving: anyone holding cash above a buffer may deposit part of the excess into
     community shares, up to a per-person holding cap.
   * Productive use: the share pool buys automation for community luxury businesses
     (one step at a time, for the business where it saves the most labor cost per C).
     Purchases are paid out as construction wages, so invested money keeps circulating.
     Automation lowers each business's labor per unit and adds machine energy use.
   * Return: each business pays investors a capped daily return on the capital
     invested in it, out of distributable profit AFTER the fund's needs-first claim and
     BEFORE the workers' bonus.  If profit is short, the return is short; nothing is
     guaranteed and nothing is created.
   * No control, no hoarding: shares carry no governance rights, cannot be sold or
     transferred, are capped per person, and can be redeemed at par from the pool's
     cash reserve when a holder's cash runs low.

Money is audited: share-pool cash is counted as money; shares are claims, not money.
All parameters are synthetic.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
from dataclasses import asdict, dataclass, replace
from typing import Any

import econsim_v8_6_real_economy_harness as v86
import econsim_v8_7_community_capital as v87
import econsim_v8_8_economy_comparison as v88
import econsim_v8_9_contribution as v89

MODEL_VERSION = "8.10-base-dividend-community-investment"
LUX_FIRMS = list(v87.LUXURY_GOODS.keys()) + ["MAKER"]


@dataclass
class InvestConfig:
    base_dividend_per_capita: float = 0.5
    invest_enabled: bool = True
    cash_buffer_purchases: float = 1.5       # cash kept on hand, in average luxury purchases (~12 C)
    invest_rate: float = 0.20                # share of cash above the buffer deposited per day
    holding_cap: float = 80.0                # max community shares per person (C)
    redeem_below_purchases: float = 1.0      # redeem when cash falls below this many purchases
    liquidity_reserve: float = 0.25          # share of outstanding shares the pool keeps as cash
    automation_cost_per_base: float = 400.0  # C to fully automate a business, per unit of its base rate x installed scale
    automation_step: float = 0.02
    automation_max: float = 0.85
    max_steps_per_day: int = 3
    return_rate_per_day: float = 0.0003      # ~11%/year cap on investor return
    return_priority: str = "before_workers"  # before_workers | after_workers


class InvestSim(v89.ContributionSim):
    def __init__(self, *args, invest: InvestConfig, **kwargs):
        self.inv = invest
        super().__init__(*args, **kwargs)
        self.firm_auto = {k: 0.0 for k in LUX_FIRMS if k in self.biz_money}
        self.firm_capital = {k: 0.0 for k in self.firm_auto}
        self.firm_labor_ema = {k: 0.0 for k in self.firm_auto}
        self.pool_cash = 0.0
        self.shares_total = 0.0
        for a in self.ag:
            a.shares = 0.0
            a.income_investment = 0.0
            a.income_base_dividend = 0.0
        self.ix = self._ix0()
        self._return_due = {}
        # Fix (V8.10): the essentials-first reserve is sized from a running average of essential
        # wages. Starting that average near zero let dividends drain the fund in the first days and
        # block essential production. Start it at a realistic estimate and let it adapt.
        self.ess_wage_ema = 150.0
        self.money_initial = self._money_total()

    @staticmethod
    def _ix0():
        return {"base_div_due_last": 0.0, "deposits": 0.0, "redemptions": 0.0, "redeem_unmet": 0.0, "invested": 0.0, "returns_due": 0.0,
                "returns_paid": 0.0, "base_div_due": 0.0, "base_div_paid": 0.0, "steps": 0}

    def _money_total(self) -> float:
        return super()._money_total() + getattr(self, "pool_cash", 0.0)

    # ---- per-business automation on top of the economy-wide transition
    def _recipe(self, b):
        r = super()._recipe(b)
        A = getattr(self, "firm_auto", {}).get(b.id, 0.0)
        if A <= 0:
            return r
        displaced = r.labor * A
        return replace(r, labor=r.labor - displaced, energy=r.energy + displaced * self.transition.energy_per_automated_hour)

    def _on_production(self, b, recipe, qty):
        super()._on_production(b, recipe, qty)
        if getattr(self, "_cc_ready", False) and b.id in getattr(self, "firm_labor_ema", {}):
            self._firm_labor_today = getattr(self, "_firm_labor_today", {})
            self._firm_labor_today[b.id] = self._firm_labor_today.get(b.id, 0.0) + recipe.labor * qty

    # ---- profit split: needs first -> investor return -> workers' bonus -> fund
    def _split_profit(self, bm, distributable):
        if self.regime.name != "community_dynamic":
            return super()._split_profit(bm, distributable)
        take_f = min(distributable, self._fund_first_remaining)
        self._fund_first_remaining -= take_f
        rem = distributable - take_f
        inv_paid = 0.0
        due = self._return_due.get(bm.id, 0.0)
        if self.inv.return_priority == "before_workers" and due > 0:
            inv_paid = min(rem, due)
            rem -= inv_paid
        rest = min(rem, self._worker_pool, distributable * self.contrib.max_worker_share)
        self._worker_pool -= rest
        rem -= rest
        if self.inv.return_priority == "after_workers" and due > 0:
            inv_paid = min(rem, due)
            rem -= inv_paid
        if inv_paid > 0:
            self._return_due[bm.id] = due - inv_paid
            self.ix["returns_paid"] += inv_paid
            self._pay_shareholders(inv_paid)
        # what is not rest (workers) goes to the fund minus investor payment, which left via _pay_shareholders
        return distributable - rest - inv_paid, rest

    def _pay_shareholders(self, amount: float) -> None:
        if amount <= 0:
            return
        if self.shares_total <= 0:
            self.fund += amount
            return
        for a in self.ag:
            if a.shares > 0:
                x = amount * a.shares / self.shares_total
                a.wealth += x; a.income_day += x; a.income_investment += x

    def _on_day_end(self):
        if not self._cc_ready:
            return
        # "Needs first" claim covers only the floor: essential wages, upkeep and the base dividend.
        # Contribution rewards (contribution dividend, community-work stipends) come out of what is left.
        core_today = self.md.essential_wages_due + self.md.infrastructure_due + self.ix["base_div_due_last"]
        self.core_ema = 0.8 * getattr(self, "core_ema", 200.0) + 0.2 * core_today
        # investor return due today, per business
        self._return_due = {k: self.inv.return_rate_per_day * cap for k, cap in self.firm_capital.items()} if self.inv.invest_enabled else {}
        self.ix["returns_due"] += sum(self._return_due.values())
        lt = getattr(self, "_firm_labor_today", {})
        for k in self.firm_labor_ema:
            self.firm_labor_ema[k] = 0.8 * self.firm_labor_ema[k] + 0.2 * lt.get(k, 0.0)
        self._firm_labor_today = {}
        super()._on_day_end()

    def _fund_first_basis(self) -> float:
        return getattr(self, "core_ema", 200.0)

    def _benefit_day(self) -> None:
        v88.ComparisonSim._benefit_day(self)
        self._base_dividend_day()
        self._contribution_dividend_day()
        self._investment_day()

    def _base_dividend_day(self) -> None:
        if self.regime.name != "community_dynamic":
            return
        due = self.inv.base_dividend_per_capita * len(self.ag)
        if due <= 0:
            return
        self._low_priority = True
        try:
            paid = self._fund_pay(due)
        finally:
            self._low_priority = False
        self.md.tips_due += due
        self.md.tips_paid += paid
        self.ix["base_div_due"] += due
        self.ix["base_div_paid"] += paid
        per = paid / len(self.ag)
        for a in self.ag:
            a.wealth += per; a.income_day += per; a.income_tips += per; a.income_base_dividend += per

    def _investment_day(self) -> None:
        c = self.inv
        if not c.invest_enabled or self.regime.name != "community_dynamic":
            return
        unit = self._avg_luxury_price()
        buffer = c.cash_buffer_purchases * unit
        low = c.redeem_below_purchases * unit
        # redemptions first
        for a in self.ag:
            if a.shares > 0 and a.wealth < low:
                want = min(a.shares, buffer - a.wealth)
                got = min(want, self.pool_cash)
                if got > 0:
                    self.pool_cash -= got; a.shares -= got; self.shares_total -= got; a.wealth += got
                    self.ix["redemptions"] += got
                if want - got > 1e-12:
                    self.ix["redeem_unmet"] += want - got
        # deposits
        for a in self.ag:
            excess = a.wealth - buffer
            room = c.holding_cap - a.shares
            if excess > 0 and room > 0:
                dep = min(room, excess * c.invest_rate)
                a.wealth -= dep; a.shares += dep; self.shares_total += dep; self.pool_cash += dep
                self.ix["deposits"] += dep
        # buy automation where it saves the most labor cost per C
        steps = 0
        while steps < c.max_steps_per_day:
            available = self.pool_cash - c.liquidity_reserve * self.shares_total
            best, best_val, best_cost = None, 0.0, 0.0
            for k, A in self.firm_auto.items():
                if A >= c.automation_max:
                    continue
                b = self.biz[k]
                cost = c.automation_cost_per_base * b.base * max(1.0, b.installed) * c.automation_step
                labor = self.firm_labor_ema[k]
                saved = labor * c.automation_step / max(1e-9, 1.0 - A) * self.cc.luxury_base_wage
                val = saved / cost if cost > 0 else 0.0
                if val > best_val and cost <= available:
                    best, best_val, best_cost = k, val, cost
            if best is None:
                break
            self.pool_cash -= best_cost
            self.firm_auto[best] = min(c.automation_max, self.firm_auto[best] + c.automation_step)
            self.firm_capital[best] += best_cost
            self.ix["invested"] += best_cost
            self.ix["steps"] += 1
            self._pay_workers(best_cost, 0.0, "wage")   # construction/installation labor
            steps += 1

    def _record_money_day(self) -> None:
        super()._record_money_day()
        row = self.money_hist[-1]
        holders = [a.shares for a in self.ag]
        row.update({
            "shares_total": self.shares_total,
            "pool_cash": self.pool_cash,
            "capital_invested": sum(self.firm_capital.values()),
            "mean_firm_automation": statistics.mean(self.firm_auto.values()) if self.firm_auto else 0.0,
            "share_holders": sum(1 for s in holders if s > 0.5) / len(holders),
            "shares_gini": v87.gini(holders),
            "shares_top10": v87.top_share(holders, 0.10),
            "investor_returns_due": self.ix["returns_due"],
            "investor_returns_paid": self.ix["returns_paid"],
            "share_deposits": self.ix["deposits"],
            "share_redemptions": self.ix["redemptions"],
            "share_redemptions_unmet": self.ix["redeem_unmet"],
            "automation_invested": self.ix["invested"],
            "base_dividend_paid": self.ix["base_div_paid"],
            "base_dividend_due": self.ix["base_div_due"],
        })
        row["money_total"] = self._money_total()
        row["money_conservation_residual"] = row["money_total"] - (self.money_initial - self.external_out_total)
        last_base = self.ix["base_div_due"]
        self.ix = self._ix0()
        self.ix["base_div_due_last"] = last_base


def summarize(sim: InvestSim, burn: int, tail: int) -> dict[str, Any]:
    row = v89.summarize(sim, burn, tail)
    mh = sim.money_hist[burn:] if len(sim.money_hist) > burn else sim.money_hist
    mean = lambda k: statistics.mean(float(x[k]) for x in mh) if mh else math.nan
    days = max(1, len(sim.money_hist))
    cant = [a for a in sim.ag if a.capacity_hours <= 0]
    row.update({
        "shares_total_end": sim.shares_total,
        "shares_per_capita_end": sim.shares_total / len(sim.ag),
        "share_holders_end": sum(1 for a in sim.ag if a.shares > 0.5) / len(sim.ag),
        "shares_gini_end": v87.gini([a.shares for a in sim.ag]),
        "shares_top10_end": v87.top_share([a.shares for a in sim.ag], 0.10),
        "capital_invested_end": sum(sim.firm_capital.values()),
        "mean_firm_automation_end": statistics.mean(sim.firm_auto.values()) if sim.firm_auto else 0.0,
        "investor_returns_paid_per_day": mean("investor_returns_paid"),
        "investor_returns_due_per_day": mean("investor_returns_due"),
        "investor_return_realized_annual": (mean("investor_returns_paid") / max(1e-9, mean("shares_total"))) * 365 if mean("shares_total") > 0 else math.nan,
        "share_redemptions_unmet_total": sum(float(x["share_redemptions_unmet"]) for x in sim.money_hist),
        "base_dividend_paid_per_day": mean("base_dividend_paid"),
        "base_dividend_coverage": mean("base_dividend_paid") / max(1e-9, mean("base_dividend_due")) if mean("base_dividend_due") > 0 else math.nan,
        "cant_contribute_n": len(cant),
        "cant_contribute_cash_income_per_day": statistics.mean(sim._income_total(a) + a.income_investment for a in cant) / days if cant else math.nan,
        "luxury_labor_hours_per_day": statistics.mean(sum(sim.firm_labor_ema.values()) for _ in [0]),
    })
    return row


def default_manifest(regime="community_dynamic", automation=0.0, invest=True) -> dict[str, Any]:
    m = v89.default_manifest(regime, automation)
    m["model_version"] = MODEL_VERSION
    m["invest"] = asdict(InvestConfig(invest_enabled=invest))
    return m


def make_sim_from_manifest(manifest: dict[str, Any], seed: int) -> InvestSim:
    v85 = v88.v85
    cc = v86.dataclass_from_dict(v87.CommunityCapitalConfig, manifest.get("community_capital", {}))
    real = v86.dataclass_from_dict(v86.RealEconomyConfig, manifest.get("real_economy", {}))
    rg = manifest.get("regime", {})
    regime = v88.RegimeConfig(**{k: v for k, v in rg.items() if k in v88.RegimeConfig.__dataclass_fields__})
    tr = v86.dataclass_from_dict(v88.TransitionConfig, manifest.get("transition", {}))
    so = v86.dataclass_from_dict(v88.SocialConfig, manifest.get("social", {}))
    co = v86.dataclass_from_dict(v89.ContributionConfig, manifest.get("contribution", {}))
    iv = v86.dataclass_from_dict(InvestConfig, manifest.get("invest", {}))
    cfg = v85.dataclass_from_dict(v85.ModelConfig, manifest.get("config", {}))
    gov = manifest.get("governors", {})
    return InvestSim(cfg, seed=seed, scenarios=[v85.scenario_from_dict(x) for x in manifest.get("scenarios", [])],
                     production_governor=v85.dataclass_from_dict(v85.ProductionGovernor, gov.get("production", {})),
                     ecology_governor=v85.dataclass_from_dict(v85.EcologyGovernor, gov.get("ecology", {})),
                     resource_governor=v85.dataclass_from_dict(v85.ResourceGovernor, gov.get("resource", {})),
                     welfare_governor=v85.dataclass_from_dict(v85.WelfareGovernor, gov.get("welfare", {})),
                     finance_config=v85.dataclass_from_dict(v85.FinanceConfig, manifest.get("finance", {})),
                     real_config=real, community_config=cc, regime=regime, transition=tr, social=so,
                     contribution=co, invest=iv)


def run_manifest(manifest: dict[str, Any]):
    exp = manifest.get("experiment", {})
    days = int(exp.get("days", 360)); burn = int(exp.get("burn_days", 60)); tail = int(exp.get("tail_days", 60))
    seeds = [int(s) for s in exp.get("seeds", [1, 2])]
    name = exp.get("name", "run")
    raw, money = [], []
    for seed in seeds:
        sim = make_sim_from_manifest(manifest, seed).run(days)
        r = summarize(sim, burn, tail); r["experiment"] = name; r["seed"] = seed
        r.pop("by_archetype", None); r.pop("firms", None)
        raw.append(r)
        money += [{"experiment": name, "seed": seed, **d} for d in sim.money_hist]
    agg = v86.mean_numeric(raw); agg["seeds"] = len(seeds); agg["experiment"] = name
    return raw, [agg], money


def manifest_for(regime="community_dynamic", pop=100, automation=0.0, invest=True, days=360, seeds=(1, 2), **inv_kw):
    m = default_manifest(regime, automation, invest)
    m["experiment"].update({"name": f"{regime}|pop{pop}|auto{automation}|invest{invest}", "days": days,
                            "burn_days": 60, "tail_days": 60, "seeds": list(seeds)})
    m["config"]["population"] = pop
    m["invest"].update(inv_kw)
    return m


def main() -> None:
    ap = argparse.ArgumentParser(description="EconSim V8.10 base dividend + capped community investment")
    ap.add_argument("--automation", type=float, default=0.0)
    ap.add_argument("--no-invest", action="store_true")
    ap.add_argument("--out", default="./EconSimV8_10_aggregate.csv")
    ap.add_argument("--raw-out", default="./EconSimV8_10_raw.csv")
    ap.add_argument("--money-out", default="./EconSimV8_10_money_daily.csv")
    args = ap.parse_args()
    m = default_manifest("community_dynamic", args.automation, not args.no_invest)
    raw, agg, money = run_manifest(m)
    v86.write_csv(args.raw_out, raw); v86.write_csv(args.out, agg); v86.write_csv(args.money_out, money)
    a = agg[0]
    print(f"model={MODEL_VERSION} automation={args.automation} invest={not args.no_invest}")
    for k in ["unmet_pc_day", "fund_coverage_ratio", "shares_per_capita_end", "share_holders_end", "shares_gini_end",
              "mean_firm_automation_end", "investor_return_realized_annual", "cant_contribute_cash_income_per_day",
              "money_conservation_max_abs_residual"]:
        print(f"  {k}: {a.get(k)}")


if __name__ == "__main__":
    main()
