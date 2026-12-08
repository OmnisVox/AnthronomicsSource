#!/usr/bin/env python3
"""EconSim V8.8 Economy Comparison Lab.

Runs several economic systems in the SAME physical economy (population, needs,
production recipes, inputs, ecology, governors) so they can be compared fairly:

  pure_market        essentials sold for money by privately owned firms; owners keep
                     all profit; no taxes, no safety net.
  market_safety_net  as pure_market, plus a flat income tax that funds a
                     means-tested cash top-up to a daily floor.
  hybrid             food and health care are guaranteed through needs credits
                     (paid for by a public fund); other essentials are market goods;
                     owners keep 70% of profit, 30% goes to the fund, plus a 10% tax.
  community_65       the community-capital design: all essentials via needs credits,
                     business profit split 65% community fund / 35% workers,
                     social-tip dividend, paid community work.
  community_80       same with an 80/20 split.

Shared by every system:
  * Starting money supply is equal (fund + business cash + household cash).
  * Employment is a hiring queue (most productive first), so automation creates
    real unemployment instead of spreading reduced hours evenly.
  * Optional automation transition: labor per unit falls by up to `automation_max`
    between two days; each displaced labor hour adds machine energy use.
  * Community work: people with spare hours contribute some of them to ecological
    restoration with the SAME propensity in every system; systems differ only in
    whether that work is paid.
  * Money is audited daily (total money conserved to roundoff).

All prices, rates and propensities are synthetic and documented in the config
dataclasses; nothing here is calibrated to a real economy.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

import econsim_v8_5_finance_harness as v85
import econsim_v8_6_real_economy_harness as v86
import econsim_v8_7_community_capital as v87

MODEL_VERSION = "8.8-economy-comparison"
ESSENTIALS = ["FOOD", "CLOTHES", "TRANSIT", "FUN", "CLINIC"]


@dataclass
class RegimeConfig:
    name: str = "community_65"
    market_sectors: list = field(default_factory=list)   # essentials sold for money; the rest use needs credits
    profit_fund_share: float = 0.65                      # share of distributable profit to the public/community fund
    profit_remainder_to: str = "workers"                 # workers | owners
    owner_fraction: float = 0.10                         # share of agents who own all private businesses
    income_tax_rate: float = 0.0                         # flat tax on wage and profit income, paid to the fund
    benefit_floor: float = 0.0                           # means-tested top-up: cash raised to this level daily (0 = none)
    utility_owner: str = "fund"                          # who receives payments for upstream inputs: fund | owners
    essential_markup: float = 0.30                       # market essentials priced at unit cost x (1 + markup)
    tips_funded: bool = True                             # social-tip dividend paid by the fund
    owner_income_tax_rate: float = -1.0                  # tax on owner (profit) income; -1 = same as income_tax_rate
    consumer_credit: bool = False                        # owners lend idle cash to households short of money (no money creation)
    credit_limit: float = 30.0                           # max household debt (C)
    credit_interest_per_day: float = 0.0005              # ~20%/year, paid to the lender
    credit_repay_share: float = 0.20                     # share of cash above buffer repaid each day
    lender_buffer: float = 20.0                          # owner cash kept back before lending
    community_work_wage: float = 0.5                     # C per community-work hour paid by the fund (0 = unpaid)


@dataclass
class TransitionConfig:
    automation_max: float = 0.0       # 0 = no automation; 0.7 = 70% of labor per unit replaced
    start_day: int = 90
    end_day: int = 270
    energy_per_automated_hour: float = 0.10


@dataclass
class SocialConfig:
    employment_mode: str = "queue"            # queue (realistic unemployment) | pooled (V8.7)
    community_work_propensity: float = 0.30   # share of spare hours volunteered, times the agent's social trait
    community_work_eco_per_hour: float = 0.002
    community_work_eco_cap_per_day: float = 0.40
    labor_supply_scale: float = 0.60          # scales offered hours so baseline employment is ~85% (V8.6 supply was ~2x demand)
    working_capital_days: float = 2.0         # each business keeps this many days of its own costs before distributing profit
    working_capital_floor: float = 10.0
    # Upstream inputs (energy, feedstock, materials, medical supplies) are not modeled with their own
    # labor. Their payments are routed the SAME way in every system:
    #   upstream_workers: paid out as wages (as if upstream labor produced them)  [default]
    #   public_utility:   paid to the public/community fund
    upstream_payments: str = "upstream_workers"
    walking_when_no_transit: bool = True
    # Anyone holding cash above this spends part of the excess each day on services/investment,
    # paid out as wages (closes the savings = investment loop; same rule in every system).
    high_wealth_threshold: float = 30.0
    high_wealth_spend_rate: float = 0.05
    # A public fund holding more than this many days of its obligations pays the excess
    # out as an equal dividend (so the fund itself cannot hoard; same rule in every system).
    fund_reserve_days: float = 5.0
    fund_surplus_payout_rate: float = 0.10
    # Strict solvency test: credit-sector (needs-credit) production is limited to what the fund can
    # actually pay in wages, exactly as a private business is limited by its cash. False = unpaid
    # wages accrue as fund arrears while production continues (V8.7 behaviour).
    gate_credit_production_by_fund: bool = True
    # Fund payment priority: essentials first. Low-priority payments (social tips, community-work
    # stipends) may only use fund cash above this many days of essential-wage obligations.
    priority_reserve_days: float = 2.0


def regime_preset(name: str) -> RegimeConfig:
    if name == "pure_market":
        return RegimeConfig(name=name, market_sectors=list(ESSENTIALS), profit_fund_share=0.0, profit_remainder_to="owners",
                            income_tax_rate=0.0, benefit_floor=0.0, utility_owner="owners", tips_funded=False, community_work_wage=0.0,
                            consumer_credit=True)
    if name == "pure_market_no_credit":
        return RegimeConfig(name=name, market_sectors=list(ESSENTIALS), profit_fund_share=0.0, profit_remainder_to="owners",
                            income_tax_rate=0.0, benefit_floor=0.0, utility_owner="owners", tips_funded=False, community_work_wage=0.0,
                            consumer_credit=False)
    if name == "market_safety_net":
        return RegimeConfig(name=name, market_sectors=list(ESSENTIALS), profit_fund_share=0.0, profit_remainder_to="owners",
                            income_tax_rate=0.20, owner_income_tax_rate=0.40, benefit_floor=6.0, utility_owner="owners",
                            tips_funded=False, community_work_wage=0.0, consumer_credit=True)
    if name == "market_safety_net_high":
        return RegimeConfig(name=name, market_sectors=list(ESSENTIALS), profit_fund_share=0.0, profit_remainder_to="owners",
                            income_tax_rate=0.35, owner_income_tax_rate=0.70, benefit_floor=6.0, utility_owner="owners",
                            tips_funded=False, community_work_wage=0.0, consumer_credit=True)
    if name == "hybrid":
        return RegimeConfig(name=name, market_sectors=["CLOTHES", "TRANSIT", "FUN"], profit_fund_share=0.30, profit_remainder_to="owners",
                            income_tax_rate=0.10, benefit_floor=0.0, utility_owner="fund", tips_funded=False, community_work_wage=0.0,
                            consumer_credit=True)
    if name == "community_65":
        return RegimeConfig(name=name, market_sectors=[], profit_fund_share=0.65, profit_remainder_to="workers",
                            utility_owner="fund", tips_funded=True, community_work_wage=0.5)
    if name == "community_80":
        return RegimeConfig(name=name, market_sectors=[], profit_fund_share=0.80, profit_remainder_to="workers",
                            utility_owner="fund", tips_funded=True, community_work_wage=0.5)
    raise ValueError(f"unknown regime {name}")


REGIMES = ["pure_market_no_credit", "pure_market", "market_safety_net", "market_safety_net_high", "hybrid", "community_65", "community_80"]


@dataclass
class ExtraDay:
    tax_in: float = 0.0
    benefit_due: float = 0.0
    benefit_paid: float = 0.0
    stipend_due: float = 0.0
    stipend_paid: float = 0.0
    owner_income: float = 0.0
    unaffordable: float = 0.0
    community_work_hours: float = 0.0
    community_work_eco: float = 0.0
    firm_arrears: float = 0.0
    essential_revenue: float = 0.0
    upstream_wages: float = 0.0
    credit_issued: float = 0.0
    credit_repaid: float = 0.0
    credit_interest: float = 0.0
    opening_repaid: float = 0.0
    fund_dividend: float = 0.0
    credit_blocked_units: float = 0.0
    high_wealth_spending: float = 0.0


class ComparisonSim(v87.CommunityCapitalSim):
    def __init__(self, *args, regime: RegimeConfig, transition: TransitionConfig, social: SocialConfig, **kwargs):
        self.regime = regime
        self.transition = transition
        self.social = social
        self.market = set(regime.market_sectors)
        super().__init__(*args, **kwargs)
        for a in self.ag:
            a.labor_hours_day *= social.labor_supply_scale
        self._labor_weights = super()._compute_labor_weights()
        # Private firms for market-sector essentials; equal starting money supply across regimes.
        for k in self.market:
            self.biz_money[k] = v87.Business(k, cash=self.cc.business_initial_cash)
        self.fund -= self.cc.business_initial_cash * len(self.market)
        # Opening stock counts as owned equally by all households: its cost is repaid to them out of
        # the business's first distributable profit, before any profit split (same rule in every system).
        for k, bm in self.biz_money.items():
            b = self.biz[k]
            r = v86.RECIPES[k]
            unit = r.labor * self.cc.luxury_base_wage + self._input_cost(r, 1.0)
            bm.opening_debt = b.inv * unit      # owed to all households equally
            bm.undistributed_profit = 0.0
        # Owners (used by regimes whose profit goes to owners).
        n_owners = max(1, int(round(regime.owner_fraction * len(self.ag))))
        ranked = sorted(range(len(self.ag)), key=lambda i: self.process_r.random())
        self.owners = set(ranked[:n_owners])
        for i, a in enumerate(self.ag):
            a.is_owner = i in self.owners
            a.income_benefit = 0.0
            a.income_stipend = 0.0
            a.income_owner = 0.0
            a.tax_paid = 0.0
            a.unmet_hours = getattr(a, "unmet_hours", 0.0)
            a.sat_sum = 0.0
            a.employed_total = 0.0
            a.avail_total = 0.0
            a.employed_day = 0.0
            a.avail_day = 0.0
            a.community_work_total = 0.0
            a.unaffordable = False
            a.credit_debt = 0.0
            a.credit_lent = 0.0
            a.income_endowment = 0.0
            a.income_dividend = 0.0
            a.spent_services = 0.0
        # Hiring queue: most productive first, ties broken by a seeded shuffle.
        tiebreak = {i: self.process_r.random() for i in range(len(self.ag))}
        self.hire_order = sorted(range(len(self.ag)), key=lambda i: (-self.ag[i].labor_productivity, tiebreak[i]))
        # A system with no public spending has no use for a fund: its starting money
        # goes to households instead, so the money in circulation stays equal.
        no_public_role = (not self.regime.tips_funded and self.regime.benefit_floor <= 0
                          and self.regime.community_work_wage <= 0 and set(ESSENTIALS) <= self.market
                          and self.social.upstream_payments != "public_utility" and self.regime.profit_fund_share <= 0
                          and self.regime.income_tax_rate <= 0)
        if no_public_role and self.fund > 0:
            per = self.fund / len(self.ag)
            for a in self.ag:
                a.wealth += per
            self.fund = 0.0
        self.xd = ExtraDay()
        self.snapshots: dict[str, list[dict[str, float]]] = {}
        self.money_initial = self._money_total()
        self.firm_arrears_total = 0.0

    # ------------------------------------------------------------------ automation
    def automation_level(self) -> float:
        t = self.transition
        if t.automation_max <= 0:
            return 0.0
        if self.day <= t.start_day:
            return 0.0
        if self.day >= t.end_day:
            return t.automation_max
        return t.automation_max * (self.day - t.start_day) / max(1, t.end_day - t.start_day)

    def _recipe(self, b):
        r = v86.RECIPES[b.id]
        A = self.automation_level() if getattr(self, "_cc_ready", False) else 0.0
        if A <= 0:
            return r
        displaced = r.labor * A
        return replace(r, labor=r.labor - displaced, energy=r.energy + displaced * self.transition.energy_per_automated_hour)

    # ------------------------------------------------------------------ market essentials
    def _essential_price(self, b) -> float:
        r = self._recipe(b)
        unit = r.labor * self.cc.luxury_base_wage + self._input_cost(r, 1.0)
        return unit * (1.0 + self.regime.essential_markup)

    def _essential_affordable(self, a, b, transit_ephemeral):
        if not getattr(self, "_cc_ready", False) or b.id not in self.market:
            return True
        if a.wealth >= self._essential_price(b):
            return True
        self.dayc.unmet += 1
        a.unmet_hours += 1.0
        a.morale = max(0.0, a.morale - 1.5)
        self.xd.unaffordable += 1
        if not transit_ephemeral:
            a.unaffordable = True
        return False

    def _essential_pay(self, a, b):
        if not getattr(self, "_cc_ready", False) or b.id not in self.market:
            return False
        price = self._essential_price(b)
        a.wealth -= price
        bm = self.biz_money[b.id]
        bm.cash += price
        bm.revenue_day += price; bm.revenue_total += price
        bm.units_sold_day += 1
        self.xd.essential_revenue += price
        return True

    def _production_money_limit(self, b, recipe, qty):
        if getattr(self, "_cc_ready", False) and b.id in self.market and qty > 0:
            bm = self.biz_money[b.id]
            unit_cost = recipe.labor * self.cc.luxury_base_wage + self._input_cost(recipe, 1.0)
            if unit_cost > 0:
                affordable = max(0.0, bm.cash) / unit_cost
                if affordable < qty:
                    bm.money_blocked_units_total += qty - affordable
                    self.md.luxury_money_blocked_units += qty - affordable
                    return affordable
            return qty
        if (getattr(self, "_cc_ready", False) and self.social.gate_credit_production_by_fund and b.essential
                and b.id not in self.market and qty > 0):
            unit = recipe.labor * self.cc.essential_wage
            if unit > 0:
                affordable = self._fund_available() / unit
                if affordable < qty:
                    self.md.luxury_money_blocked_units += qty - affordable
                    self.xd.credit_blocked_units += qty - affordable
                    return affordable
            return qty
        return super()._production_money_limit(b, recipe, qty)

    def _on_production(self, b, recipe, qty):
        if not getattr(self, "_cc_ready", False) or qty <= 0:
            return
        if b.essential and b.id not in self.market:
            return super()._on_production(b, recipe, qty)      # fund pays credit-sector wages
        bm = self.biz_money[b.id]
        hours = recipe.labor * qty
        wages = hours * self.cc.luxury_base_wage
        inputs = self._input_cost(recipe, qty)
        bm.cash -= wages + inputs
        bm.cost_day += wages + inputs; bm.cost_total += wages + inputs
        bm.wages_day += wages; bm.inputs_day += inputs
        bm.labor_hours_day += hours; bm.units_made_day += qty
        self.md.luxury_wages_paid += wages
        self._pay_workers(wages, hours, "wage")
        self._route_upstream(inputs)

    def _route_upstream(self, inputs: float) -> None:
        if inputs <= 0:
            return
        if self.social.upstream_payments == "public_utility":
            self.fund += inputs
            self.md.utility_in += inputs
        else:
            self.xd.upstream_wages += inputs
            self._pay_workers(inputs, 0.0, "wage")

    def _walk_when_no_transit(self, a):
        return getattr(self, "_cc_ready", False) and self.social.walking_when_no_transit

    # ------------------------------------------------------------------ income routing
    def _pay_workers(self, amount, hours, kind):
        if amount <= 0:
            return
        t = self.regime.income_tax_rate if getattr(self, "_cc_ready", False) else 0.0
        if t > 0 and kind in ("wage", "profit"):
            tax = amount * t
            self.fund += tax
            self.xd.tax_in += tax
            amount -= tax
        super()._pay_workers(amount, hours, kind)

    def _pay_owners(self, amount: float) -> None:
        if amount <= 0:
            return
        t = self.regime.owner_income_tax_rate if self.regime.owner_income_tax_rate >= 0 else self.regime.income_tax_rate
        tax = amount * t
        if tax > 0:
            self.fund += tax
            self.xd.tax_in += tax
        net = amount - tax
        owners = [self.ag[i] for i in sorted(self.owners)]
        share = net / len(owners)
        for a in owners:
            a.wealth += share
            a.income_day += share
            a.income_owner += share
            a.income_profit += share
        self.xd.owner_income += net

    def _fund_available(self) -> float:
        base = super()._fund_available()
        if getattr(self, "_low_priority", False):
            base = max(0.0, base - self.social.priority_reserve_days * getattr(self, "ess_wage_ema", 0.0))
        return base

    def _wc_target(self, bm) -> float:
        return max(self.social.working_capital_floor, self.social.working_capital_days * getattr(bm, "cost_ema", 0.0))

    def _expansion_money_limit(self, b=None):
        if getattr(self, "_cc_ready", False) and b is not None and b.id in self.biz_money:
            price = self.cc.infrastructure_price
            if price <= 0:
                return math.inf
            bm = self.biz_money[b.id]
            return max(0.0, bm.cash - self._wc_target(bm)) / price
        return super()._expansion_money_limit(b)

    def _compute_labor_weights(self):
        if not hasattr(self, "social") or self.social.employment_mode != "queue" or not hasattr(self, "hire_order"):
            return super()._compute_labor_weights()
        return [a.employed_day for a in self.ag]

    def _update_employment(self) -> None:
        used = self.realc.labor_used
        avail = super()._compute_labor_weights()      # productive hours each agent offered today
        for a, h in zip(self.ag, avail):
            a.avail_day = h
            a.employed_day = 0.0
        if self.social.employment_mode == "queue":
            remaining = used
            for i in self.hire_order:
                if remaining <= 0:
                    break
                a = self.ag[i]
                take = min(a.avail_day, remaining)
                a.employed_day = take
                remaining -= take
        else:
            tot = sum(avail)
            for a, h in zip(self.ag, avail):
                a.employed_day = used * h / tot if tot > 0 else 0.0
        for a in self.ag:
            a.employed_total += a.employed_day
            a.avail_total += a.avail_day

    # ------------------------------------------------------------------ maintenance: firms pay their own share
    def _material_cycle(self, primary_mult, recycling_eff):
        before_loss = self.dayc.material_loss
        before_short = self.dayc.maintenance_shortfall
        v86.RealEconomySim._material_cycle(self, primary_mult, recycling_eff)
        if not getattr(self, "_cc_ready", False):
            return
        maintained = max(0.0, (self.dayc.material_loss - before_loss) - (self.dayc.maintenance_shortfall - before_short))
        due_total = maintained * self.cc.infrastructure_price
        if due_total <= 0:
            return
        weights = {b.id: b.base * b.installed for b in self.biz.values() if b.id != "PARK" and b.base > 0}
        W = sum(weights.values())
        public_due = 0.0
        for k, w in weights.items():
            due = due_total * w / W
            if k in self.biz_money:
                bm = self.biz_money[k]
                paid = min(max(0.0, bm.cash), due)
                bm.cash -= paid
                if due - paid > 1e-12:
                    self.firm_arrears_total += due - paid
                    self.xd.firm_arrears += due - paid
                self._pay_workers(paid, 0.0, "wage")
            else:
                public_due += due
        if public_due > 0:
            paid = self._fund_pay(public_due)
            self.md.infrastructure_due += public_due
            self.md.infrastructure_paid += paid
            if public_due - paid > 1e-12:
                self.arrears += public_due - paid
                self.md.arrears_added += public_due - paid
            self._pay_workers(paid, 0.0, "wage")

    def _social_allocation(self, ineq_p):
        if getattr(self, "_cc_ready", False):
            self.cc.tip_funding = "fund" if self.regime.tips_funded else "none"
        self._low_priority = True
        try:
            return super()._social_allocation(ineq_p)
        finally:
            self._low_priority = False

    # ------------------------------------------------------------------ day end
    def _on_day_end(self):
        if not self._cc_ready:
            return
        # Business profit: fund share, remainder to workers or owners.
        for bm in self.biz_money.values():
            day_profit = bm.revenue_day - bm.cost_day
            bm.undistributed_profit += day_profit
            bm.cost_ema = 0.9 * getattr(bm, "cost_ema", bm.cost_day) + 0.1 * bm.cost_day
            distributable = max(0.0, min(bm.undistributed_profit - bm.reinvest_reserve,
                                         bm.cash - self._wc_target(bm) - bm.reinvest_reserve))
            if distributable <= 0:
                continue
            if getattr(bm, "opening_debt", 0.0) > 0:
                rep_amt = min(bm.opening_debt, distributable)
                bm.opening_debt -= rep_amt
                bm.cash -= rep_amt
                bm.undistributed_profit -= rep_amt
                distributable -= rep_amt
                per = rep_amt / len(self.ag)
                for a in self.ag:
                    a.wealth += per
                    a.income_day += per
                    a.income_endowment += per
                self.xd.opening_repaid += rep_amt
                if distributable <= 0:
                    continue
            to_fund, rest = self._split_profit(bm, distributable)
            bm.cash -= distributable
            bm.undistributed_profit -= distributable
            self.fund += to_fund
            self.md.levy_in += to_fund
            bm.profit_to_fund_total += to_fund
            bm.profit_to_workers_total += rest
            if self.regime.profit_remainder_to == "owners":
                self._pay_owners(rest)
            else:
                self.md.profit_to_workers += rest
                self._pay_workers(rest, 0.0, "profit")
        self.ess_wage_ema = 0.8 * getattr(self, "ess_wage_ema", self.md.essential_wages_due) + 0.2 * self.md.essential_wages_due
        self._update_employment()
        self._low_priority = True
        try:
            self._community_work_day()
        finally:
            self._low_priority = False
        self._benefit_day()
        self._credit_day()
        self._high_wealth_spending_day()
        self._fund_surplus_day()
        self._savings_day()
        for a in self.ag:
            a.sat_sum += statistics.mean(a.sat.values()) if self.cc.luxury_goods_enabled else 0.0
        self._record_money_day()
        t = self.transition
        if self.day in (t.start_day, t.end_day):
            self.snapshots[str(self.day)] = self._agent_totals()
        self._labor_weights = self._compute_labor_weights()
        self.xd = ExtraDay()

    def _split_profit(self, bm, distributable: float) -> tuple[float, float]:
        to_fund = distributable * v86.clamp(self.regime.profit_fund_share, 0.0, 1.0)
        return to_fund, distributable - to_fund

    def _community_work_day(self) -> None:
        s = self.social
        hours = []
        for a in self.ag:
            slack = max(0.0, a.avail_day - a.employed_day)
            h = slack * v86.clamp(s.community_work_propensity * a.traits.social, 0.0, 1.0)
            hours.append(h)
        total = sum(hours)
        eco = min(s.community_work_eco_cap_per_day, total * s.community_work_eco_per_hour)
        self.ecology = min(100.0, self.ecology + eco)
        self.xd.community_work_hours += total
        self.xd.community_work_eco += eco
        wage = self.regime.community_work_wage
        due = total * wage
        paid = self._fund_pay(due) if due > 0 else 0.0
        self.xd.stipend_due += due
        self.xd.stipend_paid += paid
        frac = paid / due if due > 0 else 0.0
        for a, h in zip(self.ag, hours):
            a.community_work_total += h
            if h > 0 and paid > 0:
                x = h * wage * frac
                a.wealth += x
                a.income_day += x
                a.income_stipend += x

    def _fund_surplus_day(self) -> None:
        md = self.md
        today = (md.essential_wages_due + md.infrastructure_due + md.tips_due + md.bond_interest_due
                 + self.xd.benefit_due + self.xd.stipend_due)
        self.obligation_ema = 0.9 * getattr(self, "obligation_ema", today) + 0.1 * today
        reserve = self.social.fund_reserve_days * self.obligation_ema
        excess = self.fund - reserve
        if excess <= 0 or self.day < 5:
            return
        x = excess * self.social.fund_surplus_payout_rate
        self.fund -= x
        per = x / len(self.ag)
        for a in self.ag:
            a.wealth += per
            a.income_day += per
            a.income_dividend += per
        self.xd.fund_dividend += x

    def _high_wealth_spending_day(self) -> None:
        s = self.social
        total = 0.0
        for a in self.ag:
            excess = a.wealth - s.high_wealth_threshold
            if excess > 0:
                x = excess * s.high_wealth_spend_rate
                a.wealth -= x
                a.spent_services += x
                total += x
        if total > 0:
            self.xd.high_wealth_spending += total
            self._pay_workers(total, 0.0, "wage")

    def _credit_day(self) -> None:
        r = self.regime
        if not r.consumer_credit:
            return
        lenders = [self.ag[i] for i in sorted(self.owners)]
        # Interest: borrower -> lenders (pro rata to what each lent). Unpaid interest is added to the debt.
        for a in self.ag:
            if a.credit_debt <= 0:
                continue
            due = a.credit_debt * r.credit_interest_per_day
            paid = min(max(0.0, a.wealth), due)
            a.wealth -= paid
            a.credit_debt += due - paid
            self._credit_to_lenders(paid, lenders)
            self.xd.credit_interest += paid
        # Repayment from cash above a small buffer.
        buf = self._avg_luxury_price()
        for a in self.ag:
            if a.credit_debt > 0 and a.wealth > buf:
                pay = min(a.credit_debt, (a.wealth - buf) * r.credit_repay_share)
                a.wealth -= pay
                a.credit_debt -= pay
                self._credit_to_lenders(pay, lenders)
                self.xd.credit_repaid += pay
        # New loans to households below the cost of a day's essentials.
        need_floor = 6.0
        pool = sum(max(0.0, l.wealth - r.lender_buffer) for l in lenders)
        asks = [(a, min(need_floor - a.wealth, r.credit_limit - a.credit_debt)) for a in self.ag
                if not a.is_owner and a.wealth < need_floor and a.credit_debt < r.credit_limit]
        total_ask = sum(max(0.0, x) for _, x in asks)
        if pool <= 0 or total_ask <= 0:
            return
        lend = min(pool, total_ask)
        frac_from = lend / pool
        for l in lenders:
            give = max(0.0, l.wealth - r.lender_buffer) * frac_from
            l.wealth -= give
            l.credit_lent += give
        scale = lend / total_ask
        for a, x in asks:
            if x > 0:
                amt = x * scale
                a.wealth += amt
                a.credit_debt += amt
                self.xd.credit_issued += amt

    def _credit_to_lenders(self, amount: float, lenders) -> None:
        if amount <= 0:
            return
        tot = sum(l.credit_lent for l in lenders)
        for l in lenders:
            share = amount * (l.credit_lent / tot if tot > 0 else 1.0 / len(lenders))
            l.wealth += share
            l.income_day += share
            l.income_owner += share
            l.income_profit += share
        # principal repayments reduce the outstanding loan book
        if tot > 0:
            pass

    def _benefit_day(self) -> None:
        floor = self.regime.benefit_floor
        if floor <= 0:
            return
        gaps = [max(0.0, floor - a.wealth) for a in self.ag]
        due = sum(gaps)
        if due <= 0:
            return
        paid = self._fund_pay(due)
        self.xd.benefit_due += due
        self.xd.benefit_paid += paid
        frac = paid / due
        for a, g in zip(self.ag, gaps):
            if g > 0:
                x = g * frac
                a.wealth += x
                a.income_day += x
                a.income_benefit += x

    def _agent_totals(self) -> list[dict[str, float]]:
        return [{"unmet": a.unmet_hours, "income": self._income_total(a), "sat": a.sat_sum,
                 "employed": a.employed_total, "avail": a.avail_total, "cw": a.community_work_total} for a in self.ag]

    @staticmethod
    def _income_total(a) -> float:
        return (a.income_wages + a.income_profit + a.income_tips + a.income_interest + a.income_benefit
                + a.income_stipend + getattr(a, "income_endowment", 0.0) + getattr(a, "income_dividend", 0.0))

    def _record_money_day(self) -> None:
        xd = self.xd
        super()._record_money_day()
        row = self.money_hist[-1]
        working = [a for a in self.ag if a.avail_day > 0]
        unemployed = sum(1 for a in working if a.employed_day < 0.1 * a.avail_day)
        row.update({
            "automation_level": self.automation_level(),
            "unemployment_rate": unemployed / max(1, len(working)),
            "employment_hours": sum(a.employed_day for a in self.ag),
            "tax_in": xd.tax_in,
            "benefit_due": xd.benefit_due,
            "benefit_paid": xd.benefit_paid,
            "stipend_paid": xd.stipend_paid,
            "owner_income": xd.owner_income,
            "unaffordable_attempts": xd.unaffordable,
            "community_work_hours": xd.community_work_hours,
            "community_work_eco": xd.community_work_eco,
            "firm_arrears_added": xd.firm_arrears,
            "essential_revenue": xd.essential_revenue,
            "upstream_wages": xd.upstream_wages,
            "credit_issued": xd.credit_issued,
            "credit_repaid": xd.credit_repaid,
            "credit_interest": xd.credit_interest,
            "household_credit_debt": sum(a.credit_debt for a in self.ag),
            "opening_stock_repaid": xd.opening_repaid,
            "fund_dividend": xd.fund_dividend,
            "credit_blocked_units": xd.credit_blocked_units,
            "high_wealth_spending": xd.high_wealth_spending,
            "food_price": self._essential_price(self.biz["FOOD"]) if "FOOD" in self.market else 0.0,
            "owner_wealth_share": sum(a.wealth for a in self.ag if a.is_owner) / max(1e-9, sum(max(0.0, a.wealth) for a in self.ag)),
        })
        # obligations include benefits and stipends for coverage accounting
        row["fund_outflow_paid"] += xd.benefit_paid + xd.stipend_paid
        row["fund_inflow"] += xd.tax_in
        row["benefit_or_stipend_due"] = xd.benefit_due + xd.stipend_due
        row["money_total"] = self._money_total()
        row["money_conservation_residual"] = row["money_total"] - (self.money_initial - self.external_out_total)


# ---------------------------------------------------------------------- scorecard
def _phase_rows(hist, a, b):
    return [x for x in hist if a <= int(x["day"]) < b]


def _bottom(values_by_agent: list[float], key_vals: list[float], frac=0.10):
    n = max(1, int(round(len(values_by_agent) * frac)))
    idx = sorted(range(len(key_vals)), key=lambda i: key_vals[i])[:n]
    return idx


def summarize(sim: ComparisonSim, burn_days: int, tail_days: int) -> dict[str, Any]:
    row = v87.summarize(sim, burn_days, tail_days)
    mh = sim.money_hist
    # Coverage including benefits and stipends.
    post = mh[burn_days:] if len(mh) > burn_days else mh
    s = lambda k, h=post: sum(float(x.get(k, 0.0)) for x in h)
    due = s("essential_wages_due") + s("infrastructure_due") + s("tips_due") + s("bond_interest_due") + s("benefit_or_stipend_due")
    inflow = s("fund_inflow")
    row["fund_coverage_ratio"] = inflow / due if due > 0 else math.nan
    row["fund_obligations_per_day"] = due / max(1, len(post))
    row["fund_inflow_per_day"] = inflow / max(1, len(post))
    row["regime"] = sim.regime.name
    row["automation_max"] = sim.transition.automation_max
    t = sim.transition
    phases = {"pre": (burn_days, t.start_day), "during": (t.start_day, t.end_day), "post": (t.end_day, 10 ** 9)} \
        if t.automation_max > 0 else {"all": (burn_days, 10 ** 9)}
    pop = len(sim.ag)
    for ph, (a, b) in phases.items():
        H = _phase_rows(mh, a, b)
        D = [x for x in sim.hist if a <= int(x["day"]) < b]
        if not H:
            continue
        row[f"{ph}_unmet_pc_day"] = sum(float(x["unmet"]) for x in D) / (pop * max(1, len(D)))
        row[f"{ph}_unemployment"] = statistics.mean(float(x["unemployment_rate"]) for x in H)
        row[f"{ph}_wealth_gini_end"] = float(H[-1]["wealth_gini"])
        row[f"{ph}_top10_share_end"] = float(H[-1]["wealth_top10_share"])
        row[f"{ph}_satiation"] = statistics.mean(float(x.get("satiation_index", 0.0)) for x in H)
        row[f"{ph}_unaffordable_per_day"] = statistics.mean(float(x["unaffordable_attempts"]) for x in H)
        row[f"{ph}_community_work_hours_pc"] = statistics.mean(float(x["community_work_hours"]) for x in H) / pop
    # Bottom 10% by income over the window that matters most.
    start_key = str(t.end_day) if t.automation_max > 0 and str(t.end_day) in sim.snapshots else None
    base = sim.snapshots.get(start_key) if start_key else None
    burn_snap = None
    totals = sim._agent_totals()
    if base is None:
        base = [{"unmet": 0.0, "income": 0.0, "sat": 0.0, "employed": 0.0, "avail": 0.0, "cw": 0.0} for _ in sim.ag]
        days = len(mh)
        window = "whole_run"
    else:
        days = len(mh) - t.end_day
        window = "post_transition"
    days = max(1, days)
    inc = [x["income"] - y["income"] for x, y in zip(totals, base)]
    unmet = [x["unmet"] - y["unmet"] for x, y in zip(totals, base)]
    sat = [(x["sat"] - y["sat"]) / days for x, y in zip(totals, base)]
    emp = [(x["employed"] - y["employed"]) / max(1e-9, x["avail"] - y["avail"]) if (x["avail"] - y["avail"]) > 0 else math.nan
           for x, y in zip(totals, base)]
    bot = _bottom(inc, inc, 0.10)
    row["bottom_window"] = window
    row["bottom10_income_per_day"] = statistics.mean(inc[i] for i in bot) / days
    row["bottom10_unmet_per_day"] = statistics.mean(unmet[i] for i in bot) / days
    row["bottom10_satiation"] = statistics.mean(sat[i] for i in bot)
    row["all_unmet_per_day"] = statistics.mean(unmet) / days
    row["all_income_per_day"] = statistics.mean(inc) / days
    row["share_agents_with_unmet_over_1h_day"] = sum(1 for u in unmet if u / days > 1.0) / len(unmet)
    row["income_gini_window"] = v87.gini(inc)
    W = [a.wealth for a in sim.ag]
    row["owner_wealth_share_end"] = sum(a.wealth for a in sim.ag if a.is_owner) / max(1e-9, sum(max(0.0, w) for w in W))
    row["owner_income_share"] = sum(a.income_owner for a in sim.ag) / max(1e-9, sum(sim._income_total(a) for a in sim.ag))
    row["firm_arrears_total"] = sim.firm_arrears_total
    row["community_work_hours_pc_day"] = s("community_work_hours") / (pop * max(1, len(post)))
    row["community_work_eco_per_day"] = s("community_work_eco") / max(1, len(post))
    row["benefit_paid_per_day"] = s("benefit_paid") / max(1, len(post))
    row["tax_per_day"] = s("tax_in") / max(1, len(post))
    row["household_credit_debt_end"] = sum(a.credit_debt for a in sim.ag)
    row["share_households_in_debt_end"] = sum(1 for a in sim.ag if a.credit_debt > 1.0) / len(sim.ag)
    row["credit_interest_per_day"] = s("credit_interest") / max(1, len(post))
    row["high_wealth_spending_per_day"] = s("high_wealth_spending") / max(1, len(post))
    row["fund_dividend_per_day"] = s("fund_dividend") / max(1, len(post))
    return row


# ---------------------------------------------------------------------- manifests and runs
def default_manifest(regime: str = "community_65", automation_max: float = 0.0) -> dict[str, Any]:
    m = v87.default_manifest()
    m["model_version"] = MODEL_VERSION
    m["experiment"]["name"] = f"{regime}-auto{automation_max}"
    m["regime"] = asdict(regime_preset(regime))
    m["transition"] = asdict(TransitionConfig(automation_max=automation_max))
    m["social"] = asdict(SocialConfig())
    # Savings channel off: it was inactive in V8.7.3 community runs, and in market systems the
    # fund has no spending role, so bond deposits would simply remove money from circulation.
    m["community_capital"]["savings_enabled"] = False
    m["notes"] = "V8.8 compares economic systems in the same physical economy; see module docstring."
    return m


def make_sim_from_manifest(manifest: dict[str, Any], seed: int) -> ComparisonSim:
    cc = v86.dataclass_from_dict(v87.CommunityCapitalConfig, manifest.get("community_capital", {}))
    real = v86.dataclass_from_dict(v86.RealEconomyConfig, manifest.get("real_economy", {}))
    rg_cfg = manifest.get("regime", {})
    regime = RegimeConfig(**{k: v for k, v in rg_cfg.items() if k in RegimeConfig.__dataclass_fields__})
    tr = v86.dataclass_from_dict(TransitionConfig, manifest.get("transition", {}))
    so = v86.dataclass_from_dict(SocialConfig, manifest.get("social", {}))
    cfg = v85.dataclass_from_dict(v85.ModelConfig, manifest.get("config", {}))
    gov = manifest.get("governors", {})
    return ComparisonSim(cfg, seed=seed, scenarios=[v85.scenario_from_dict(x) for x in manifest.get("scenarios", [])],
                         production_governor=v85.dataclass_from_dict(v85.ProductionGovernor, gov.get("production", {})),
                         ecology_governor=v85.dataclass_from_dict(v85.EcologyGovernor, gov.get("ecology", {})),
                         resource_governor=v85.dataclass_from_dict(v85.ResourceGovernor, gov.get("resource", {})),
                         welfare_governor=v85.dataclass_from_dict(v85.WelfareGovernor, gov.get("welfare", {})),
                         finance_config=v85.dataclass_from_dict(v85.FinanceConfig, manifest.get("finance", {})),
                         real_config=real, community_config=cc, regime=regime, transition=tr, social=so)


def run_manifest(manifest: dict[str, Any]):
    exp = manifest.get("experiment", {})
    days = int(exp.get("days", 360)); burn = int(exp.get("burn_days", 60)); tail = int(exp.get("tail_days", 60))
    seeds = [int(s) for s in exp.get("seeds", [1, 2, 3])]
    name = exp.get("name", "manifest-run")
    raw, daily, money, agents = [], [], [], []
    for seed in seeds:
        sim = make_sim_from_manifest(manifest, seed).run(days)
        r = summarize(sim, burn, tail); r["experiment"] = name; r["seed"] = seed
        raw.append(r)
        daily += [{"experiment": name, "seed": seed, **d} for d in sim.hist]
        money += [{"experiment": name, "seed": seed, **d} for d in sim.money_hist]
        agents += [{"experiment": name, "seed": seed, **d} for d in sim.agent_hist]
    agg = v86.mean_numeric(raw); agg["seeds"] = len(seeds); agg["experiment"] = name
    return raw, [agg], daily, money, agents


def manifest_for(regime: str, pop: int, automation_max: float, days: int = 360, seeds=(1, 2, 3)) -> dict[str, Any]:
    m = default_manifest(regime, automation_max)
    m["experiment"].update({"name": f"{regime}|pop{pop}|auto{automation_max}", "days": days, "burn_days": 60, "tail_days": 60, "seeds": list(seeds)})
    m["config"]["population"] = pop
    return m


def main() -> None:
    ap = argparse.ArgumentParser(description="EconSim V8.8 Economy Comparison Lab")
    ap.add_argument("--manifest")
    ap.add_argument("--write-default-manifest")
    ap.add_argument("--regime", default="community_65", choices=REGIMES)
    ap.add_argument("--automation", type=float, default=0.0)
    ap.add_argument("--out", default="./EconSimV8_8_aggregate.csv")
    ap.add_argument("--raw-out", default="./EconSimV8_8_raw.csv")
    ap.add_argument("--daily-out", default="./EconSimV8_8_daily.csv")
    ap.add_argument("--money-out", default="./EconSimV8_8_money_daily.csv")
    ap.add_argument("--agent-out", default="./EconSimV8_8_agent_daily.csv")
    ap.add_argument("--manifest-copy", default="./EconSimV8_8_manifest_used.json")
    args = ap.parse_args()
    if args.write_default_manifest:
        Path(args.write_default_manifest).write_text(json.dumps(default_manifest(args.regime, args.automation), indent=2), encoding="utf-8")
        print(args.write_default_manifest); return
    m = v86.load_manifest(args.manifest) if args.manifest else default_manifest(args.regime, args.automation)
    raw, agg, daily, money, agents = run_manifest(m)
    v86.write_csv(args.raw_out, raw); v86.write_csv(args.out, agg)
    if daily: v86.write_csv(args.daily_out, daily)
    if money: v86.write_csv(args.money_out, money)
    if agents: v86.write_csv(args.agent_out, agents)
    Path(args.manifest_copy).write_text(json.dumps(m, indent=2, sort_keys=True), encoding="utf-8")
    print(f"model={MODEL_VERSION} regime={m['regime']['name']} automation={m['transition']['automation_max']}")
    for k in ["unmet_pc_day", "bottom10_unmet_per_day", "bottom10_income_per_day", "fund_coverage_ratio", "wealth_gini_end",
              "owner_income_share", "community_work_hours_pc_day", "money_conservation_max_abs_residual"]:
        print(f"  {k}: {agg[0].get(k)}")


if __name__ == "__main__":
    main()
