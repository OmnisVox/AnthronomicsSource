#!/usr/bin/env python3
"""EconSim V8.7 Community Capital Lab.

Adds a closed money loop on top of the V8.6.1 physical economy:

* Needs ledger (unchanged): every agent receives daily essential credits that
  expire.  They are not money and cannot be saved or traded.
* Money (discretionary wealth, "C"): earned as wages, profit shares and social
  tips; spent on luxury goods.
* Luxury business (MAKER sector): takes in the purchase price, pays its costs
  (manufacturing labor at a base wage + materials + energy), and splits the
  remaining profit between the COMMUNITY FUND and its WORKERS (by labor hours).
* Community fund: pays the real costs of daily needs (essential-sector wages,
  if enabled), infrastructure maintenance and expansion, and the social-tip
  dividend.  It cannot create money.  Unpaid obligations are recorded as
  arrears, not silently covered.
* Infrastructure upkeep/expansion payments are paid out as community wages.
  Construction labor is not yet a separate physical labor draw.
* Upstream inputs bought by the business are paid to the community utility
  (the fund) by default, or to an external sink.

Design rules:
* With community_capital.enabled = false the model is V8.6.1 unchanged.
* Money is audited every day: total money now == initial money + external
  inflow - external outflow, to floating-point roundoff.
* All prices and shares are synthetic model units, not calibrated values.

Known simplification: labor is pooled (V8.6), so a firm's "workers" are every
labor-providing agent, weighted by the hours they contribute.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import econsim_v8_5_finance_harness as v85
import econsim_v8_6_real_economy_harness as v86

MODEL_VERSION = "8.7.3-community-capital-savings"
INPUTS = ["energy", "food_feedstock", "bulk_material", "medical_supply"]


@dataclass(frozen=True)
class NeedGood:
    """How a purchase fills a need's satiation stock (synthetic, versioned)."""
    level: float              # satiation the purchase brings the stock up to (0..1)
    half_life_ticks: float    # how fast that satiation fades (durables last longer)


# Basic (needs-credit) goods: meet the need, little lasting satiation.
BASIC_SATIATION: dict[str, NeedGood] = {
    "FOOD": NeedGood(level=0.30, half_life_ticks=8),
    "FUN": NeedGood(level=0.30, half_life_ticks=8),
    "CLOTHES": NeedGood(level=0.40, half_life_ticks=72),     # basic clothing: ~3 days
    "CLINIC": NeedGood(level=0.30, half_life_ticks=48),
}

# Luxury variant of each need: (id, need, x/y borrowed from the basic service,
# max inventory, base rate, eco cost per unit, recipe, satiation profile).
LUXURY_GOODS: dict[str, dict[str, Any]] = {
    "FOOD_LUX": {"need": "FOOD", "label": "fine dining", "max_inv": 30, "base": 0.50, "eco": 0.006,
                 "recipe": v86.Recipe(labor=1.00, energy=0.08, food_feedstock=0.90, lead_ticks=2, spoilage_daily=0.04),
                 "sat": NeedGood(level=1.0, half_life_ticks=16), "foot": 0.9},
    "FUN_LUX": {"need": "FUN", "label": "premium entertainment", "max_inv": 25, "base": 0.40, "eco": 0.003,
                "recipe": v86.Recipe(labor=1.50, energy=0.10, lead_ticks=0),
                "sat": NeedGood(level=1.0, half_life_ticks=24), "foot": 0.2},
    "CLOTHES_LUX": {"need": "CLOTHES", "label": "designer clothing", "max_inv": 20, "base": 0.12, "eco": 0.020,
                    "recipe": v86.Recipe(labor=3.00, energy=0.12, bulk_material=1.00, lead_ticks=24),
                    "sat": NeedGood(level=1.0, half_life_ticks=240), "foot": 2.4},    # ~10 days
    "CLINIC_LUX": {"need": "CLINIC", "label": "premium / preventive care", "max_inv": 15, "base": 0.10, "eco": 0.010,
                   "recipe": v86.Recipe(labor=3.00, energy=0.12, medical_supply=0.60, lead_ticks=0),
                   "sat": NeedGood(level=1.0, half_life_ticks=120), "foot": 0.4},
}
LUX_FOR_NEED = {v["need"]: k for k, v in LUXURY_GOODS.items()}
NEEDS = ["FOOD", "FUN", "CLOTHES", "CLINIC"]
for _k, _v in LUXURY_GOODS.items():
    v86.RECIPES.setdefault(_k, _v["recipe"])
    v85.FOOT.setdefault(_k, _v["foot"])


@dataclass
class CommunityCapitalConfig:
    enabled: bool = True

    # Prices (money units C).
    luxury_price: float = 4.0
    energy_price: float = 1.0
    food_feedstock_price: float = 1.0
    bulk_material_price: float = 1.0
    medical_supply_price: float = 1.0
    infrastructure_price: float = 1.0      # C per material unit used in maintenance/expansion

    # Wages.
    luxury_base_wage: float = 1.0          # C per labor hour paid by the business as a cost
    essential_wage: float = 1.0            # C per labor hour paid by the fund; 0 = essentials treated as automated/volunteer

    # Profit split.
    profit_fund_share: float = 0.50        # share of distributable profit to the community fund; rest to workers
    ownership_mode: str = "workers"        # workers | community (all profit to fund)
    working_capital_target: float = 40.0   # cash a business keeps before distributing profit
    reinvest_share_when_short: float = 0.0 # share of distributable profit kept for expansion on days the business ran out of stock
    reinvest_stockout_threshold: float = 0.02  # stock-out signal (unmet EMA) that counts as "running short"

    # Fund.
    fund_initial: float = 500.0
    deficit_limit: float = 0.0             # how far below zero the fund may go (0 = must stay solvent)
    fund_gates_expansion: bool = True      # a fund that cannot pay cannot build new capacity
    business_initial_cash: float = 60.0

    # Social tips: paid by the fund as a social dividend, or non-monetary (morale only).
    tip_funding: str = "fund"              # fund | none
    tip_value: float = 1.0

    # Upstream inputs bought by businesses: paid to the community utility (fund) or leave the economy.
    inputs_paid_to: str = "fund"           # fund | external

    # Luxury demand responds to wealth (V8.6 used a fixed purchase probability).
    luxury_demand_elastic: bool = True
    luxury_reference_baskets: float = 3.0  # wealth (in purchases) at which demand equals the base rate
    luxury_demand_max_mult: float = 4.0

    # Luxury variants of each need (V8.7.1).
    luxury_goods_enabled: bool = True
    luxury_good_prices: dict = field(default_factory=lambda: {"FOOD_LUX": 6.0, "FUN_LUX": 6.0, "CLOTHES_LUX": 14.0, "CLINIC_LUX": 10.0})
    satiation_growth_strength: float = 0.6     # need growth is multiplied by (1 - strength * satiation)
    choice_satisfaction_weight: float = 4.0    # utility per unit of satiation gain above habit
    price_sensitivity: float = 1.0             # utility cost per C at zero wealth
    price_sensitivity_wealth_ref: float = 10.0 # price hurts half as much at this wealth
    habituation_half_life_days: float = 10.0   # how fast the habit reference tracks experienced satiation

    # Ecology brake on luxury production (V8.7.3).
    # "target": V8.6 behaviour - pressure measured from the ecology target (70), so it brakes almost always.
    # "floor":  no brake above the ecology soft floor; ramps to full brake at the hard floor.
    luxury_eco_throttle_mode: str = "floor"

    # Savings channel (V8.7.3): households lend idle money to the community fund as bonds.
    savings_enabled: bool = True
    savings_buffer_purchases: float = 3.0   # cash kept on hand, in average luxury purchases
    savings_rate: float = 0.25              # share of cash above the buffer deposited each day
    savings_redeem_below_purchases: float = 1.0  # redeem bonds when cash falls below this many purchases
    bond_interest_per_day: float = 0.0001   # ~3.7%/year, paid by the fund
    fund_reserve_for_redemptions: float = 0.0  # fund cash it will not spend on obligations (0 = spend bond money)

    # Diagnostics.
    distribution_log_agents: bool = False  # write per-agent daily snapshots


@dataclass
class Business:
    id: str
    cash: float = 0.0
    undistributed_profit: float = 0.0
    revenue_day: float = 0.0
    cost_day: float = 0.0
    wages_day: float = 0.0
    inputs_day: float = 0.0
    labor_hours_day: float = 0.0
    units_sold_day: float = 0.0
    units_made_day: float = 0.0
    # cumulative
    revenue_total: float = 0.0
    cost_total: float = 0.0
    profit_to_fund_total: float = 0.0
    profit_to_workers_total: float = 0.0
    money_blocked_units_total: float = 0.0
    investment_total: float = 0.0
    reinvest_reserve: float = 0.0


@dataclass
class MoneyDay:
    fund_start: float = 0.0
    levy_in: float = 0.0
    utility_in: float = 0.0
    essential_wages_due: float = 0.0
    essential_wages_paid: float = 0.0
    infrastructure_due: float = 0.0
    infrastructure_paid: float = 0.0
    tips_due: float = 0.0
    tips_paid: float = 0.0
    luxury_wages_paid: float = 0.0
    profit_to_workers: float = 0.0
    luxury_spending: float = 0.0
    luxury_money_blocked_units: float = 0.0
    expansion_blocked_by_fund: float = 0.0
    external_out: float = 0.0
    arrears_added: float = 0.0
    business_investment: float = 0.0
    reinvest_retained: float = 0.0
    bond_deposits: float = 0.0
    bond_redemptions: float = 0.0
    bond_redemptions_unmet: float = 0.0
    bond_interest_due: float = 0.0
    bond_interest_paid: float = 0.0


class CommunityCapitalSim(v86.RealEconomySim):
    def __init__(self, *args, community_config: CommunityCapitalConfig | None = None, **kwargs):
        self.cc = community_config or CommunityCapitalConfig()
        self._cc_ready = False
        super().__init__(*args, **kwargs)
        if self.finance.mode != "off":
            raise ValueError("V8.7 community capital requires finance.mode = 'off' (the two money layers are not yet integrated).")
        self.fund = self.cc.fund_initial
        self.arrears = 0.0
        self.biz_money = {"MAKER": Business("MAKER", cash=self.cc.business_initial_cash)}
        if self.cc.luxury_goods_enabled:
            for k in LUXURY_GOODS:
                self.biz_money[k] = Business(k, cash=self.cc.business_initial_cash)
        self.external_out_total = 0.0
        self.bonds_outstanding = 0.0
        self.money_initial = self._money_total()
        self.md = MoneyDay(fund_start=self.fund)
        self.money_hist: list[dict[str, Any]] = []
        self.agent_hist: list[dict[str, Any]] = []
        for a in self.ag:
            a.income_wages = 0.0
            a.income_profit = 0.0
            a.income_tips = 0.0
            a.spent_luxury = 0.0
            a.labor_hours_total = 0.0
            a.income_day = 0.0
            a.bonds = 0.0
            a.income_interest = 0.0
        self._labor_weights = self._compute_labor_weights()
        self._cc_ready = True

    # ------------------------------------------------------------------ money helpers
    def _money_total(self) -> float:
        return sum(a.wealth for a in self.ag) + self.fund + sum(b.cash for b in getattr(self, "biz_money", {}).values())

    def _fund_available(self) -> float:
        return max(0.0, self.fund + self.cc.deficit_limit - self.cc.fund_reserve_for_redemptions)

    def _fund_pay(self, amount: float) -> float:
        paid = min(max(0.0, amount), self._fund_available())
        self.fund -= paid
        return paid

    def _compute_labor_weights(self) -> list[float]:
        w = []
        for a in self.ag:
            mf = self.real.labor_morale_floor + (1.0 - self.real.labor_morale_floor) * v86.clamp(a.morale / 100.0, 0.0, 1.0)
            w.append(max(0.0, a.labor_hours_day * a.labor_productivity * mf))
        return w

    def _pay_workers(self, amount: float, hours: float, kind: str) -> None:
        """Distribute money to labor providers by hours contributed."""
        if amount <= 0:
            return
        den = sum(self._labor_weights)
        if den <= 0:
            # nobody can work: money stays with payer (caller has already moved it); return it to fund
            self.fund += amount
            return
        for a, w in zip(self.ag, self._labor_weights):
            if w <= 0:
                continue
            share = amount * w / den
            a.wealth += share
            a.income_day += share
            if kind == "wage":
                a.income_wages += share
            else:
                a.income_profit += share
            if hours > 0:
                a.labor_hours_total += hours * w / den if kind == "wage" else 0.0

    def _input_cost(self, recipe: v86.Recipe, qty: float) -> float:
        c = self.cc
        return qty * (recipe.energy * c.energy_price + recipe.food_feedstock * c.food_feedstock_price
                      + recipe.bulk_material * c.bulk_material_price + recipe.medical_supply * c.medical_supply_price)

    # ------------------------------------------------------------------ hooks
    def _production_money_limit(self, b, recipe, qty):
        if not self._cc_ready or qty <= 0:
            return qty
        if b.essential:
            return qty  # needs are produced physically; unpaid wages become fund arrears
        bm = self.biz_money.get(b.id)
        if bm is None:
            return qty
        unit_cost = recipe.labor * self.cc.luxury_base_wage + self._input_cost(recipe, 1.0)
        if unit_cost <= 0:
            return qty
        affordable = max(0.0, bm.cash) / unit_cost
        if affordable < qty:
            blocked = qty - affordable
            bm.money_blocked_units_total += blocked
            self.md.luxury_money_blocked_units += blocked
            return affordable
        return qty

    def _on_production(self, b, recipe, qty):
        if not self._cc_ready or qty <= 0:
            return
        hours = recipe.labor * qty
        if b.essential:
            due = hours * self.cc.essential_wage
            paid = self._fund_pay(due)
            self.md.essential_wages_due += due
            self.md.essential_wages_paid += paid
            if due - paid > 1e-12:
                self.arrears += due - paid
                self.md.arrears_added += due - paid
            self._pay_workers(paid, hours, "wage")
            return
        bm = self.biz_money[b.id]
        wages = hours * self.cc.luxury_base_wage
        inputs = self._input_cost(recipe, qty)
        bm.cash -= wages + inputs
        bm.cost_day += wages + inputs; bm.cost_total += wages + inputs
        bm.wages_day += wages; bm.inputs_day += inputs
        bm.labor_hours_day += hours; bm.units_made_day += qty
        self.md.luxury_wages_paid += wages
        self._pay_workers(wages, hours, "wage")
        if self.cc.inputs_paid_to == "fund":
            self.fund += inputs
            self.md.utility_in += inputs
        else:
            self.external_out_total += inputs
            self.md.external_out += inputs

    def _luxury_eco_pressure(self, eco_p):
        if not hasattr(self, "cc") or self.cc.luxury_eco_throttle_mode != "floor":
            return eco_p
        soft, hard = self.eg.soft_floor, self.eg.hard_floor
        return v86.clamp((soft - self.ecology) / max(1e-9, soft - hard), 0.0, 1.0)

    def _avg_luxury_price(self) -> float:
        prices = list(self.cc.luxury_good_prices.values()) if self.cc.luxury_goods_enabled else []
        prices.append(self.cc.luxury_price)
        return statistics.mean(prices)

    def _savings_day(self) -> None:
        c = self.cc
        if not c.savings_enabled:
            return
        unit = self._avg_luxury_price()
        buffer = c.savings_buffer_purchases * unit
        low = c.savings_redeem_below_purchases * unit
        # Interest on bonds (an obligation of the fund).
        for a in self.ag:
            if a.bonds <= 0:
                continue
            due = a.bonds * c.bond_interest_per_day
            paid = self._fund_pay(due)
            self.md.bond_interest_due += due
            self.md.bond_interest_paid += paid
            if due - paid > 1e-12:
                a.bonds += due - paid          # unpaid interest is added to the bond
                self.bonds_outstanding += due - paid
            a.wealth += paid
            a.income_day += paid
            a.income_interest += paid
        # Redemptions first (liquidity for agents who need cash), then deposits.
        for a in self.ag:
            if a.bonds > 0 and a.wealth < low:
                want = min(a.bonds, buffer - a.wealth)
                got = min(want, max(0.0, self.fund))   # redemptions cannot use the deficit limit
                if got > 0:
                    self.fund -= got
                    a.bonds -= got
                    self.bonds_outstanding -= got
                    a.wealth += got
                    self.md.bond_redemptions += got
                if want - got > 1e-12:
                    self.md.bond_redemptions_unmet += want - got
        for a in self.ag:
            excess = a.wealth - buffer
            if excess > 0:
                dep = excess * v86.clamp(c.savings_rate, 0.0, 1.0)
                a.wealth -= dep
                a.bonds += dep
                self.bonds_outstanding += dep
                self.fund += dep
                self.md.bond_deposits += dep

    def _luxury_price(self, b):
        if not getattr(self, "_cc_ready", False) and not hasattr(self, "cc"):
            return 4.0
        if b.id in LUXURY_GOODS:
            return float(self.cc.luxury_good_prices.get(b.id, 6.0))
        return self.cc.luxury_price

    # ------------------------------------------------------------------ luxury needs: build services
    def _init_real_economy(self):
        if self.cc.luxury_goods_enabled:
            for k, g in LUXURY_GOODS.items():
                basic = self.biz[g["need"]]
                self.biz[k] = v85.Business(k, basic.x, basic.y, g["max_inv"], g["base"], g["eco"], False,
                                           inv=g["max_inv"] * 0.5)
        super()._init_real_economy()
        self.lux_r = v85.XorShift32(self.seed ^ 0x5A71A7E5)
        for a in self.ag:
            a.sat = {n: 0.0 for n in NEEDS}
            a.sat_hl = {n: BASIC_SATIATION[n].half_life_ticks for n in NEEDS}
            a.habit = {n: 0.0 for n in NEEDS}
        self.need_counts_day = {n: {"basic": 0, "luxury": 0} for n in NEEDS}
        self.need_counts_total = {n: {"basic": 0, "luxury": 0} for n in NEEDS}

    # ------------------------------------------------------------------ luxury needs: choice
    def _choose_service(self, a, need, state):
        if not getattr(self, "_cc_ready", False) or not self.cc.luxury_goods_enabled:
            return need, state
        if a.deferred and need in a.deferred:
            return need, state            # retry of an open essential order
        lux = LUX_FOR_NEED.get(need)
        if lux is None or lux not in self.biz or not self._can_order(a, lux):
            return need, state
        price = self._luxury_price(self.biz[lux])
        if a.wealth < price:
            return need, state
        c = self.cc
        habit = a.habit[need]
        u_basic = c.choice_satisfaction_weight * max(0.0, BASIC_SATIATION[need].level - habit)
        u_lux = c.choice_satisfaction_weight * max(0.0, LUXURY_GOODS[lux]["sat"].level - habit)
        lam = c.price_sensitivity / (1.0 + max(0.0, a.wealth) / max(1e-9, c.price_sensitivity_wealth_ref))
        u_lux -= lam * price
        d = v86.clamp(u_lux - u_basic, -30.0, 30.0)
        p_lux = 1.0 / (1.0 + math.exp(-d))
        if self.lux_r.random() < p_lux:
            return lux, state
        return need, state

    def _arrival_key(self, a, need):
        if getattr(self, "_cc_ready", False) and a.pending_service == LUX_FOR_NEED.get(need):
            return a.pending_service
        return need

    def _on_need_satisfied(self, a, need, key):
        if not getattr(self, "_cc_ready", False):
            return
        good = LUXURY_GOODS[key]["sat"] if key in LUXURY_GOODS else BASIC_SATIATION[need]
        if good.level >= a.sat[need]:
            a.sat[need] = good.level
            a.sat_hl[need] = good.half_life_ticks
        kind = "luxury" if key in LUXURY_GOODS else "basic"
        self.need_counts_day[need][kind] += 1
        self.need_counts_total[need][kind] += 1

    def _need_growth_mult(self, a, need):
        if not getattr(self, "_cc_ready", False) or not self.cc.luxury_goods_enabled:
            return 1.0
        return max(0.0, 1.0 - self.cc.satiation_growth_strength * a.sat[need])

    def tick(self):
        super().tick()
        if not getattr(self, "_cc_ready", False) or not self.cc.luxury_goods_enabled:
            return
        hab = 1.0 - 0.5 ** (1.0 / max(1.0, self.cc.habituation_half_life_days * self.cfg.ticks_per_day))
        for a in self.ag:
            for n in NEEDS:
                a.sat[n] *= 0.5 ** (1.0 / max(1.0, a.sat_hl[n]))
                a.habit[n] += (a.sat[n] - a.habit[n]) * hab

    def _luxury_buy_prob(self, a):
        base = 0.05 * a.traits.discretionary
        if not self._cc_ready or not self.cc.luxury_demand_elastic:
            return base
        ref = max(1e-9, self.cc.luxury_price * self.cc.luxury_reference_baskets)
        return base * v86.clamp(a.wealth / ref, 0.25, self.cc.luxury_demand_max_mult)

    def _on_luxury_sale(self, a, b, price):
        if not self._cc_ready:
            return
        bm = self.biz_money.get(b.id)
        if bm is None:
            return
        bm.cash += price
        bm.revenue_day += price; bm.revenue_total += price
        bm.units_sold_day += 1
        a.spent_luxury += price
        self.md.luxury_spending += price

    def _expansion_money_limit(self, b=None):
        if not self._cc_ready:
            return math.inf
        price = self.cc.infrastructure_price
        if price <= 0:
            return math.inf
        if b is not None and b.id in self.biz_money:
            # A business pays for its own expansion out of its cash above working capital.
            return max(0.0, self.biz_money[b.id].cash - self.cc.working_capital_target) / price
        if not self.cc.fund_gates_expansion:
            return math.inf
        return self._fund_available() / price

    def _on_expansion(self, b, cost):
        if not self._cc_ready:
            return
        if b.id in self.biz_money:
            amt = cost * self.cc.infrastructure_price
            bm = self.biz_money[b.id]
            bm.cash -= amt
            bm.investment_total += amt
            used = min(bm.reinvest_reserve, amt)
            bm.reinvest_reserve -= used
            bm.undistributed_profit -= used
            self.md.business_investment += amt
            self._pay_workers(amt, 0.0, "wage")   # construction labor
            return
        due = cost * self.cc.infrastructure_price
        paid = self._fund_pay(due)
        self.md.infrastructure_due += due
        self.md.infrastructure_paid += paid
        if due - paid > 1e-12:
            self.arrears += due - paid
            self.md.arrears_added += due - paid
        # Upkeep and construction are paid as community wages (construction labor
        # itself is not yet modeled as a separate physical labor draw).
        self._pay_workers(paid, 0.0, "wage")

    def _material_cycle(self, primary_mult, recycling_eff):
        before_loss = self.dayc.material_loss
        before_short = self.dayc.maintenance_shortfall
        super()._material_cycle(primary_mult, recycling_eff)
        if not getattr(self, "_cc_ready", False):
            return
        maintained = (self.dayc.material_loss - before_loss) - (self.dayc.maintenance_shortfall - before_short)
        due = max(0.0, maintained) * self.cc.infrastructure_price
        if due <= 0:
            return
        paid = self._fund_pay(due)
        self.md.infrastructure_due += due
        self.md.infrastructure_paid += paid
        if due - paid > 1e-12:
            self.arrears += due - paid
            self.md.arrears_added += due - paid
        # Upkeep and construction are paid as community wages (construction labor
        # itself is not yet modeled as a separate physical labor draw).
        self._pay_workers(paid, 0.0, "wage")

    def _social_allocation(self, ineq_p):
        if not getattr(self, "_cc_ready", False):
            return super()._social_allocation(ineq_p)
        before = [a.wealth for a in self.ag]
        super()._social_allocation(ineq_p)
        gains = [max(0.0, a.wealth - w0) for a, w0 in zip(self.ag, before)]
        total = sum(gains)
        if total <= 0:
            return
        # Tips are created by the base engine; here they are either funded or reversed.
        due = total * self.cc.tip_value
        paid = self._fund_pay(due) if self.cc.tip_funding == "fund" else 0.0
        self.md.tips_due += due if self.cc.tip_funding == "fund" else 0.0
        self.md.tips_paid += paid
        keep = paid / due if due > 0 else 0.0
        for a, g in zip(self.ag, gains):
            if g <= 0:
                continue
            a.wealth -= g                    # undo the engine's unfunded +1
            credit = g * self.cc.tip_value * keep
            a.wealth += credit
            a.income_tips += credit
            a.income_day += credit

    def _on_day_end(self):
        if not self._cc_ready:
            return
        # Business profit split.
        for bm in self.biz_money.values():
            day_profit = bm.revenue_day - bm.cost_day
            bm.undistributed_profit += day_profit
            distributable = max(0.0, min(bm.undistributed_profit - bm.reinvest_reserve, bm.cash - self.cc.working_capital_target - bm.reinvest_reserve))
            phys = self.biz.get(bm.id)
            if distributable > 0 and phys is not None and self.cc.reinvest_share_when_short > 0 \
                    and phys.unmet_ema > self.cc.reinvest_stockout_threshold:
                keep = distributable * v86.clamp(self.cc.reinvest_share_when_short, 0.0, 1.0)
                bm.reinvest_reserve += keep
                distributable -= keep
                self.md.reinvest_retained += keep
            if distributable > 0:
                share = 1.0 if self.cc.ownership_mode == "community" else v86.clamp(self.cc.profit_fund_share, 0.0, 1.0)
                to_fund = distributable * share
                to_workers = distributable - to_fund
                bm.cash -= distributable
                bm.undistributed_profit -= distributable
                self.fund += to_fund
                self.md.levy_in += to_fund
                bm.profit_to_fund_total += to_fund
                bm.profit_to_workers_total += to_workers
                self.md.profit_to_workers += to_workers
                self._pay_workers(to_workers, 0.0, "profit")
        self._savings_day()
        self._record_money_day()
        self._labor_weights = self._compute_labor_weights()

    # ------------------------------------------------------------------ logging
    def _record_money_day(self) -> None:
        md = self.md
        firms = list(self.biz_money.values())
        rev = sum(b.revenue_day for b in firms); cost = sum(b.cost_day for b in firms)
        W = [a.wealth for a in self.ag]
        inc = [a.income_day for a in self.ag]
        money_now = self._money_total()
        residual = money_now - (self.money_initial - self.external_out_total)
        row = {
            "day": self.day,
            "fund": self.fund,
            "fund_change": self.fund - md.fund_start,
            "arrears_total": self.arrears,
            "arrears_added": md.arrears_added,
            "levy_in": md.levy_in,
            "utility_in": md.utility_in,
            "essential_wages_due": md.essential_wages_due,
            "essential_wages_paid": md.essential_wages_paid,
            "infrastructure_due": md.infrastructure_due,
            "infrastructure_paid": md.infrastructure_paid,
            "tips_due": md.tips_due,
            "tips_paid": md.tips_paid,
            "fund_outflow_paid": md.essential_wages_paid + md.infrastructure_paid + md.tips_paid + md.bond_interest_paid,
            "bond_interest_due": md.bond_interest_due,
            "fund_inflow": md.levy_in + md.utility_in,
            "luxury_spending": md.luxury_spending,
            "luxury_revenue": rev,
            "luxury_cost": cost,
            "luxury_profit": rev - cost,
            "luxury_units_sold": sum(b.units_sold_day for b in firms),
            "luxury_units_made": sum(b.units_made_day for b in firms),
            "luxury_money_blocked_units": md.luxury_money_blocked_units,
            "business_cash": sum(b.cash for b in firms),
            "business_investment": md.business_investment,
            "bonds_outstanding": self.bonds_outstanding,
            "fund_net_position": self.fund - self.bonds_outstanding,
            "bond_deposits": md.bond_deposits,
            "bond_redemptions": md.bond_redemptions,
            "bond_redemptions_unmet": md.bond_redemptions_unmet,
            "bond_interest_paid": md.bond_interest_paid,
            "reinvest_retained": md.reinvest_retained,
            "luxury_wages_paid": md.luxury_wages_paid,
            "profit_to_workers": md.profit_to_workers,
            "external_out": md.external_out,
            "household_money": sum(W),
            "money_total": money_now,
            "money_conservation_residual": residual,
            "wealth_gini": gini(W),
            "wealth_p10": pct(W, 0.10), "wealth_p50": pct(W, 0.50), "wealth_p90": pct(W, 0.90),
            "wealth_top10_share": top_share(W, 0.10),
            "income_gini_day": gini(inc),
            "agents_below_luxury_price": sum(1 for w in W if w < self.cc.luxury_price),
        }
        for b in firms:
            row[f"{b.id}_revenue"] = b.revenue_day
            row[f"{b.id}_profit"] = b.revenue_day - b.cost_day
            row[f"{b.id}_sold"] = b.units_sold_day
            row[f"{b.id}_cash"] = b.cash
        if self.cc.luxury_goods_enabled:
            for n in NEEDS:
                sats = [a.sat[n] for a in self.ag]
                felt = [max(0.0, a.sat[n] - a.habit[n]) for a in self.ag]
                c = self.need_counts_day[n]
                row[f"sat_{n}_mean"] = statistics.mean(sats)
                row[f"felt_{n}_mean"] = statistics.mean(felt)
                row[f"habit_{n}_mean"] = statistics.mean(a.habit[n] for a in self.ag)
                row[f"lux_share_{n}"] = c["luxury"] / max(1, c["luxury"] + c["basic"])
                row[f"purchases_{n}_basic"] = c["basic"]
                row[f"purchases_{n}_luxury"] = c["luxury"]
            row["satiation_index"] = statistics.mean(row[f"sat_{n}_mean"] for n in NEEDS)
            row["felt_satisfaction_index"] = statistics.mean(row[f"felt_{n}_mean"] for n in NEEDS)
            self.need_counts_day = {n: {"basic": 0, "luxury": 0} for n in NEEDS}
        self.money_hist.append(row)
        if self.cc.distribution_log_agents:
            for i, a in enumerate(self.ag):
                self.agent_hist.append({
                    "day": self.day, "agent": i, "archetype": a.archetype, "wealth": a.wealth,
                    "income_day": a.income_day, "income_wages_total": a.income_wages,
                    "income_profit_total": a.income_profit, "income_tips_total": a.income_tips,
                    "spent_luxury_total": a.spent_luxury, "labor_hours_total": a.labor_hours_total,
                    "debt": a.debt, "morale": a.morale, "bonds": a.bonds,
                    **({f"sat_{n}": a.sat[n] for n in NEEDS} if self.cc.luxury_goods_enabled else {}),
                    **({f"habit_{n}": a.habit[n] for n in NEEDS} if self.cc.luxury_goods_enabled else {}),
                })
        for a in self.ag:
            a.income_day = 0.0
        for b in self.biz_money.values():
            b.revenue_day = b.cost_day = b.wages_day = b.inputs_day = 0.0
            b.labor_hours_day = b.units_sold_day = b.units_made_day = 0.0
        self.md = MoneyDay(fund_start=self.fund)


# ---------------------------------------------------------------------- stats
def gini(v: list[float]) -> float:
    x = sorted(max(0.0, float(t)) for t in v)
    n, s = len(x), sum(x)
    if n == 0 or s <= 0:
        return 0.0
    return (2.0 * sum((i + 1) * t for i, t in enumerate(x)) / (n * s)) - (n + 1.0) / n


def pct(v: list[float], q: float) -> float:
    return v86._percentile([float(t) for t in v], q)


def top_share(v: list[float], frac: float) -> float:
    x = sorted((max(0.0, float(t)) for t in v), reverse=True)
    s = sum(x)
    if s <= 0:
        return 0.0
    k = max(1, int(round(len(x) * frac)))
    return sum(x[:k]) / s


# ---------------------------------------------------------------------- manifest / run
def default_manifest() -> dict[str, Any]:
    m = v86.default_manifest()
    m["model_version"] = MODEL_VERSION
    m["experiment"]["name"] = "community-capital-baseline"
    m["real_economy"]["queue_patience_ticks"] = 4
    m["community_capital"] = asdict(CommunityCapitalConfig())
    m["notes"] = ("V8.7 adds a closed money loop: luxury business revenue - costs = profit, split between the "
                  "community fund and workers; the fund pays needs, upkeep, infrastructure and social tips and cannot create money.")
    return m


def make_sim_from_manifest(manifest: dict[str, Any], seed: int):
    cc = v86.dataclass_from_dict(CommunityCapitalConfig, manifest.get("community_capital", {}))
    real = v86.dataclass_from_dict(v86.RealEconomyConfig, manifest.get("real_economy", {}))
    if not cc.enabled or not real.enabled:
        return v86.make_sim_from_manifest(manifest, seed)
    cfg = v85.dataclass_from_dict(v85.ModelConfig, manifest.get("config", {}))
    gov = manifest.get("governors", {})
    pg = v85.dataclass_from_dict(v85.ProductionGovernor, gov.get("production", {}))
    eg = v85.dataclass_from_dict(v85.EcologyGovernor, gov.get("ecology", {}))
    rg = v85.dataclass_from_dict(v85.ResourceGovernor, gov.get("resource", {}))
    wg = v85.dataclass_from_dict(v85.WelfareGovernor, gov.get("welfare", {}))
    finance = v85.dataclass_from_dict(v85.FinanceConfig, manifest.get("finance", {}))
    scenarios = [v85.scenario_from_dict(x) for x in manifest.get("scenarios", [])]
    return CommunityCapitalSim(cfg, seed=seed, scenarios=scenarios, production_governor=pg, ecology_governor=eg,
                               resource_governor=rg, welfare_governor=wg, finance_config=finance,
                               real_config=real, community_config=cc)


def summarize(sim, burn_days: int, tail_days: int) -> dict[str, Any]:
    row = v86.summarize(sim, burn_days=burn_days, tail_days=tail_days)
    if not isinstance(sim, CommunityCapitalSim):
        row["community_capital_enabled"] = False
        return row
    mh = sim.money_hist[burn_days:] if len(sim.money_hist) > burn_days else sim.money_hist
    tail = mh[-min(tail_days, len(mh)):]
    n = max(1, len(mh))
    s = lambda k, h=mh: sum(float(x[k]) for x in h)
    W = [a.wealth for a in sim.ag]
    fund_slope = v85.linear_slope(tail, "fund")
    inflow, outflow_paid = s("fund_inflow"), s("fund_outflow_paid")
    due = s("essential_wages_due") + s("infrastructure_due") + s("tips_due") + s("bond_interest_due")
    # Income by source and by archetype.
    by = {}
    for a in sim.ag:
        by.setdefault(a.archetype, []).append(a)
    arche = {}
    for k, L in sorted(by.items()):
        arche[k] = {
            "n": len(L),
            "mean_wealth": statistics.mean(a.wealth for a in L),
            "mean_wage_income": statistics.mean(a.income_wages for a in L),
            "mean_profit_income": statistics.mean(a.income_profit for a in L),
            "mean_tip_income": statistics.mean(a.income_tips for a in L),
            "mean_luxury_spent": statistics.mean(a.spent_luxury for a in L),
        }
    total_income = [a.income_wages + a.income_profit + a.income_tips for a in sim.ag]
    levy_share_of_inflow = s("levy_in") / inflow if inflow > 0 else math.nan
    fund_end = sim.fund
    if sim.arrears > 1e-9 and s("arrears_added", tail) > 1e-9:
        fund_regime = "FUND_INSOLVENT"
    elif fund_slope < -0.05 * max(1.0, abs(statistics.mean(float(x["fund"]) for x in tail) if tail else 1.0)) / max(1, len(tail)) and fund_end < sim.cc.fund_initial:
        fund_regime = "FUND_DRAWDOWN"
    else:
        fund_regime = "FUND_STABLE"
    # With the savings channel, a fund can look solvent while borrowing to cover a gap.
    net_slope = v85.linear_slope(tail, "fund_net_position") if tail and "fund_net_position" in tail[0] else 0.0
    obligations_day = due / n if n else 0.0
    if fund_regime != "FUND_INSOLVENT" and sim.cc.savings_enabled and net_slope < -0.02 * max(1.0, obligations_day):
        fund_regime = "FUND_BORROWING_TO_COVER_GAP"
    row.update({
        "community_capital_enabled": True,
        "fund_end": fund_end,
        "fund_min": min((float(x["fund"]) for x in mh), default=fund_end),
        "fund_slope_tail": fund_slope,
        "fund_regime": fund_regime,
        "arrears_end": sim.arrears,
        "arrears_added_tail": s("arrears_added", tail),
        "fund_inflow_per_day": inflow / n,
        "fund_levy_per_day": s("levy_in") / n,
        "fund_utility_per_day": s("utility_in") / n,
        "levy_share_of_fund_inflow": levy_share_of_inflow,
        "fund_obligations_per_day": due / n,
        "fund_paid_per_day": outflow_paid / n,
        "fund_coverage_ratio": inflow / due if due > 0 else math.nan,
        "essential_wages_paid_per_day": s("essential_wages_paid") / n,
        "infrastructure_paid_per_day": s("infrastructure_paid") / n,
        "tips_paid_per_day": s("tips_paid") / n,
        "luxury_revenue_per_day": s("luxury_revenue") / n,
        "luxury_profit_per_day": s("luxury_profit") / n,
        "luxury_units_sold_per_day": s("luxury_units_sold") / n,
        "luxury_money_blocked_units_per_day": s("luxury_money_blocked_units") / n,
        "business_cash_end": sum(b.cash for b in sim.biz_money.values()),
        "business_investment_per_day": s("business_investment") / n,
        "bonds_outstanding_end": sim.bonds_outstanding,
        "bonds_per_capita_end": sim.bonds_outstanding / max(1, len(sim.ag)),
        "bonds_slope_tail": v85.linear_slope(tail, "bonds_outstanding"),
        "fund_net_position_end": sim.fund - sim.bonds_outstanding,
        "fund_net_slope_tail": v85.linear_slope(tail, "fund_net_position"),
        "bond_deposits_per_day": s("bond_deposits") / n,
        "bond_redemptions_per_day": s("bond_redemptions") / n,
        "bond_redemptions_unmet_tail": s("bond_redemptions_unmet", tail),
        "bond_interest_paid_per_day": s("bond_interest_paid") / n,
        "firms": json.dumps({k: {"revenue_total": b.revenue_total, "profit_to_fund_total": b.profit_to_fund_total,
                                 "profit_to_workers_total": b.profit_to_workers_total, "investment_total": b.investment_total,
                                 "cash_end": b.cash, "money_blocked_units_total": b.money_blocked_units_total}
                             for k, b in sim.biz_money.items()}, sort_keys=True),
        "household_money_end": sum(W),
        "money_conservation_max_abs_residual": max((abs(float(x["money_conservation_residual"])) for x in sim.money_hist), default=0.0),
        "wealth_gini_end": gini(W),
        "income_gini_total": gini(total_income),
        "wealth_p10_end": pct(W, 0.10), "wealth_p50_end": pct(W, 0.50), "wealth_p90_end": pct(W, 0.90),
        "wealth_top10_share_end": top_share(W, 0.10),
        "agents_below_luxury_price_end": sum(1 for w in W if w < sim.cc.luxury_price),
        "income_wage_share": sum(a.income_wages for a in sim.ag) / max(1e-9, sum(total_income)),
        "income_profit_share": sum(a.income_profit for a in sim.ag) / max(1e-9, sum(total_income)),
        "income_tip_share": sum(a.income_tips for a in sim.ag) / max(1e-9, sum(total_income)),
        "by_archetype": json.dumps(arche, sort_keys=True),
    })
    if sim.cc.luxury_goods_enabled and mh:
        for nd in NEEDS:
            tot = sim.need_counts_total[nd]
            row[f"lux_share_{nd}"] = tot["luxury"] / max(1, tot["luxury"] + tot["basic"])
            row[f"sat_{nd}_mean"] = statistics.mean(float(x[f"sat_{nd}_mean"]) for x in mh)
            row[f"felt_{nd}_mean"] = statistics.mean(float(x[f"felt_{nd}_mean"]) for x in mh)
        row["satiation_index"] = statistics.mean(float(x["satiation_index"]) for x in mh)
        row["felt_satisfaction_index"] = statistics.mean(float(x["felt_satisfaction_index"]) for x in mh)
        sat_by = {}
        for k, L in sorted(by.items()):
            sat_by[k] = statistics.mean(statistics.mean(a.sat[nd] for nd in NEEDS) for a in L)
        row["satiation_by_archetype_end"] = json.dumps(sat_by, sort_keys=True)
    return row


def run_manifest(manifest: dict[str, Any]):
    exp = manifest.get("experiment", {})
    days = int(exp.get("days", 180))
    burn = int(exp.get("burn_days", 60))
    tail = int(exp.get("tail_days", 60))
    seeds = [int(s) for s in exp.get("seeds", [1, 2, 3])]
    name = exp.get("name", "manifest-run")
    raw, daily, sector, money, agents = [], [], [], [], []
    for seed in seeds:
        sim = make_sim_from_manifest(manifest, seed).run(days)
        row = summarize(sim, burn, tail)
        row["experiment"] = name
        raw.append(row)
        daily += [{"experiment": name, "seed": seed, **d} for d in sim.hist]
        sector += [{"experiment": name, "seed": seed, **d} for d in getattr(sim, "sector_daily", [])]
        money += [{"experiment": name, "seed": seed, **d} for d in getattr(sim, "money_hist", [])]
        agents += [{"experiment": name, "seed": seed, **d} for d in getattr(sim, "agent_hist", [])]
    agg = v86.mean_numeric(raw)
    agg["seeds"] = len(seeds)
    agg["experiment"] = name
    return raw, [agg], daily, sector, money, agents


def manifest_for_case(name, cfg=None, real=None, cc=None, scenarios=None, days=180, seeds=(1, 2, 3)):
    m = default_manifest()
    m["experiment"].update({"name": name, "days": days, "burn_days": max(15, days // 3),
                            "tail_days": min(60, max(20, days // 3)), "seeds": list(seeds)})
    if cfg: m["config"].update(cfg)
    if real: m["real_economy"].update(real)
    if cc: m["community_capital"].update(cc)
    m["scenarios"] = scenarios or []
    return m


def main() -> None:
    ap = argparse.ArgumentParser(description="EconSim V8.7 Community Capital Lab")
    ap.add_argument("--manifest", help="Run a JSON experiment manifest")
    ap.add_argument("--write-default-manifest", help="Write the default V8.7 manifest and exit")
    ap.add_argument("--out", default="./EconSimV8_7_aggregate.csv")
    ap.add_argument("--raw-out", default="./EconSimV8_7_raw.csv")
    ap.add_argument("--daily-out", default="./EconSimV8_7_daily.csv")
    ap.add_argument("--sector-out", default="./EconSimV8_7_sector_daily.csv")
    ap.add_argument("--money-out", default="./EconSimV8_7_money_daily.csv")
    ap.add_argument("--agent-out", default="./EconSimV8_7_agent_daily.csv")
    ap.add_argument("--manifest-copy", default="./EconSimV8_7_manifest_used.json")
    args = ap.parse_args()
    if args.write_default_manifest:
        Path(args.write_default_manifest).write_text(json.dumps(default_manifest(), indent=2), encoding="utf-8")
        print(args.write_default_manifest)
        return
    manifest = v86.load_manifest(args.manifest) if args.manifest else default_manifest()
    raw, agg, daily, sector, money, agents = run_manifest(manifest)
    v86.write_csv(args.raw_out, raw); v86.write_csv(args.out, agg)
    if daily: v86.write_csv(args.daily_out, daily)
    if sector: v86.write_csv(args.sector_out, sector)
    if money: v86.write_csv(args.money_out, money)
    if agents: v86.write_csv(args.agent_out, agents)
    Path(args.manifest_copy).write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    print(f"model={MODEL_VERSION} aggregate={args.out} money_rows={len(money)} agent_rows={len(agents)}")
    a = agg[0]
    for k in ["unmet_pc_day", "regime", "fund_regime", "fund_end", "fund_coverage_ratio", "levy_share_of_fund_inflow",
              "wealth_gini_end", "income_gini_total", "money_conservation_max_abs_residual"]:
        print(f"  {k}: {a.get(k)}")


if __name__ == "__main__":
    main()
