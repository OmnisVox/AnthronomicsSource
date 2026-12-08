#!/usr/bin/env python3
"""EconSim V8.5 reproducible finance research harness.

This keeps the V8.4 reproducible material-cycle / multi-governor architecture while adding:
- explicit experiment manifests and reproducible seed sets,
- configurable agent heterogeneity,
- bounded no-interest baseline-debt repayment,
- separate bank-blocked vs governor-deferred construction metrics,
- material/debt/ecology tail slopes and reserve-drawing classification,
- richer time-bounded shocks,
- raw per-seed and aggregate CSV outputs,
- a stylized financial-market layer with retained, recycling, and conversion modes.

The model remains a toy / hypothesis test bed, not a calibrated real economy.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import statistics
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Iterable

MODEL_VERSION = "8.5-finance-lab"
TPD = 24


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


class XorShift32:
    """Same small PRNG used by the JSX lab so seed semantics are portable."""
    def __init__(self, seed: int):
        state = int(seed) & 0xFFFFFFFF
        self.state = state or 0x6D2B79F5

    def random(self) -> float:
        x = self.state & 0xFFFFFFFF
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= (x >> 17) & 0xFFFFFFFF
        x ^= (x << 5) & 0xFFFFFFFF
        self.state = (x & 0xFFFFFFFF) or 0x6D2B79F5
        return self.state / 4294967296.0

    def randrange(self, start: int, stop: int | None = None) -> int:
        if stop is None:
            stop, start = start, 0
        if stop <= start:
            raise ValueError("empty randrange")
        return start + int((stop - start) * self.random())

    def uniform(self, a: float, b: float) -> float:
        return a + (b - a) * self.random()


@dataclass
class ProductionGovernor:
    enabled: bool = True
    target_stock: float = 0.55
    reserve: float = 1.20
    alpha: float = 0.12
    unmet_alpha: float = 0.20
    exp_step: float = 0.12
    con_step: float = 0.04
    min_scale: float = 0.65
    max_scale: float = 3.0
    warmup: int = 48
    interval: int = 6
    deadband: float = 0.08


@dataclass
class EcologyGovernor:
    enabled: bool = True
    target: float = 70.0
    soft_floor: float = 50.0
    hard_floor: float = 35.0
    restoration_gain: float = 0.90
    reserve_cut_max: float = 0.45
    discretionary_cut_max: float = 0.75
    park_trigger_normal: float = 70.0
    park_trigger_stress: float = 45.0


@dataclass
class ResourceGovernor:
    enabled: bool = True
    soft_floor: float = 170.0
    hard_floor: float = 70.0
    build_budget_healthy: float = 28.0
    build_budget_stressed: float = 10.0
    reserve_cut_max: float = 0.35


@dataclass
class WelfareGovernor:
    # Off by default after V8.1 ablation; if enabled it responds to blocked essentials,
    # not morale. Morale remains an outcome metric.
    enabled: bool = False
    unmet_target: float = 0.03
    discretionary_cut_max: float = 0.75
    inequality_target: float = 0.30


@dataclass
class FinanceConfig:
    """Stylized financialization / recycling layer.

    This is deliberately not a calibrated stock-market model. It is a transfer-and-
    revaluation module used to test whether diverting discretionary wealth into
    financial claims changes inequality, liquid demand, or resilience, and whether
    transparent recycling/conversion rules alter those outcomes.
    """
    mode: str = "off"  # off | retained | recycling | conversion
    participation_rate: float = 0.55
    contribution_rate: float = 0.025
    liquid_wealth_floor: float = 4.0
    base_return_daily: float = 0.0004
    volatility_daily: float = 0.010
    asset_fee_daily: float = 0.00025
    recycle_fraction: float = 0.75
    conversion_rate_daily: float = 0.002
    conversion_inflow_multiplier: float = 0.10
    redistribution_progressivity: float = 0.75


@dataclass
class ModelConfig:
    population: int = 100
    grid: int = 15
    ticks_per_day: int = TPD
    miles_step: float = 10.0
    miles_token: float = 300.0
    ambient_probability: float = 0.08
    ambient_radius: int = 3

    baseline_daily: float = 6.0
    baseline_debt_repayment_per_day: float = 1.0
    initial_wealth: float = 5.0
    social_tips_per_day: int = 5
    max_tips_received_per_day: int = 2
    social_mode: str = "approx"  # approx | pairwise

    heterogeneity: float = 0.0  # 0 = behaviorally homogeneous; 1 = full configured spread
    heterogeneity_span: float = 0.35

    natural_eco_regen: float = 0.025
    park_restore: float = 0.45
    park_debt_reduce: float = 55.0
    commons_restore_cap: float = 1.0
    restoration_capability: float = 1.0

    resource_max: float = 600.0
    resource_start: float = 400.0
    primary_resource_inflow: float = 0.08
    primary_availability: float = 1.0
    recycling_efficiency: float = 0.80
    material_wear_per_rate_tick: float = 0.002
    expansion_resource_cost_per_rate: float = 35.0
    expansion_eco_per_resource: float = 0.006
    maintenance_eco_per_rate: float = 0.00025
    decommission_step: float = 0.025
    decommission_gap: float = 0.22
    decommission_intervals: int = 8

    control_mode: str = "governors"  # fixed | production | governors

    # Analytical classifier conventions, intentionally explicit and editable.
    classifier_unmet_failure: float = 0.10
    classifier_eco_sustainable: float = 55.0
    classifier_eco_collapse: float = 20.0
    classifier_material_slope_tol: float = -0.05
    classifier_debt_slope_tol: float = 0.05


BLUEPRINTS: dict[str, tuple[int, int, float, float, float, bool]] = {
    "FOOD": (2, 2, 100, 2.2, 0.003, True),
    "CLOTHES": (12, 2, 60, 0.50, 0.010, True),
    "TRANSIT": (7, 7, 160, 3.6, 0.0015, True),
    "FUN": (2, 12, 80, 1.5, 0.0015, True),
    "CLINIC": (12, 12, 40, 0.35, 0.008, True),
    "MAKER": (12, 7, 80, 1.4, 0.008, False),
    "PARK": (7, 12, 999, 0.0, 0.0, False),
}
FOOT = {"FOOD": 0.55, "CLOTHES": 1.6, "TRANSIT": 0.25, "FUN": 0.10, "CLINIC": 0.30, "MAKER": 1.0}


@dataclass
class Business:
    id: str
    x: int
    y: int
    max_inv: float
    base: float
    eco: float
    essential: bool
    inv: float = 0.0
    scale: float = 1.0
    installed: float = 1.0
    ema: float = 0.0
    unmet_ema: float = 0.0
    demand_tick: int = 0
    unmet_tick: int = 0
    desired: float = 1.0
    spent: float = 0.0
    underuse_intervals: int = 0


@dataclass
class AgentTraits:
    hunger: float = 1.0
    boredom: float = 1.0
    wear: float = 1.0
    mobility: float = 1.0
    care_risk: float = 1.0
    social: float = 1.0
    discretionary: float = 1.0


@dataclass
class Agent:
    x: int
    y: int
    daily: float
    wealth: float
    miles: float
    financial_assets: float = 0.0
    debt: float = 0.0
    hunger: float = 0.0
    wear: float = 0.0
    boredom: float = 0.0
    eco_debt: float = 0.0
    morale: float = 100.0
    state: str = "WANDERING"
    target: tuple[int, int] | None = None
    maker_cooldown: int = 0
    tips: int = 5
    received_tips_today: int = 0
    tipped_today: set[int] = field(default_factory=set)
    traits: AgentTraits = field(default_factory=AgentTraits)


@dataclass
class Scenario:
    kind: str
    start_day: int
    duration_days: int
    severity: float
    service: str | None = None
    label: str = ""

    def active(self, day: int) -> bool:
        return self.start_day <= day < self.start_day + self.duration_days


@dataclass
class DayCounters:
    unmet: float = 0.0
    buffer: float = 0.0
    stockouts: int = 0
    produced: float = 0.0
    idle: float = 0.0
    expansion: float = 0.0
    changes: int = 0
    eco_below50: int = 0
    eco_below35: int = 0
    prod_interventions: int = 0
    eco_interventions: int = 0
    resource_interventions: int = 0
    welfare_interventions: int = 0
    recycled: float = 0.0
    material_loss: float = 0.0
    maintenance_shortfall: float = 0.0
    salvaged: float = 0.0
    bank_blocked_expansion: float = 0.0
    governor_deferred_expansion: float = 0.0
    debt_issued: float = 0.0
    debt_repaid: float = 0.0
    maker_transactions: int = 0
    maker_spending: float = 0.0
    finance_contributions: float = 0.0
    finance_fees: float = 0.0
    finance_recycled: float = 0.0
    finance_converted: float = 0.0
    finance_book_return: float = 0.0


class Sim:
    def __init__(
        self,
        config: ModelConfig,
        seed: int = 1,
        scenarios: Iterable[Scenario] | None = None,
        production_governor: ProductionGovernor | None = None,
        ecology_governor: EcologyGovernor | None = None,
        resource_governor: ResourceGovernor | None = None,
        welfare_governor: WelfareGovernor | None = None,
        finance_config: FinanceConfig | None = None,
    ):
        self.cfg = config
        self.seed = int(seed)
        self.r = XorShift32(self.seed)
        # Independent finance PRNG preserves common-random-number comparisons:
        # turning finance on does not consume the behavioral RNG stream.
        self.finance_r = XorShift32(self.seed ^ 0xA5A5A5A5)
        self.scenarios = list(scenarios or [])
        self.day = 1
        self.hour = 0
        self.age = 0
        self.ecology = 100.0
        self.prev_ecology = 100.0
        self.resources = config.resource_start
        self.spent = 0.0
        self.material_recycled_total = 0.0
        self.material_loss_total = 0.0
        self.maintenance_shortfall_total = 0.0
        self.salvaged_total = 0.0
        self.bank_blocked_total = 0.0
        self.governor_deferred_total = 0.0
        self.debt_issued_total = 0.0
        self.debt_repaid_total = 0.0
        self.finance = finance_config or FinanceConfig()
        if self.finance.mode not in {"off", "retained", "recycling", "conversion"}:
            raise ValueError(f"Unknown finance mode: {self.finance.mode}")
        self.finance_pool = 0.0
        self.finance_market_index = 100.0
        self.finance_contributions_total = 0.0
        self.finance_fees_total = 0.0
        self.finance_recycled_total = 0.0
        self.finance_converted_total = 0.0
        self.finance_book_return_total = 0.0
        self.finance_conservation_residual_total = 0.0
        self.pg = production_governor or ProductionGovernor()
        self.pg.enabled = config.control_mode != "fixed"
        self.eg = ecology_governor or EcologyGovernor(enabled=config.control_mode == "governors")
        self.rg = resource_governor or ResourceGovernor(enabled=config.control_mode == "governors")
        self.wg = welfare_governor or WelfareGovernor(enabled=False)
        if config.control_mode != "governors":
            self.eg.enabled = False
            self.rg.enabled = False
            self.wg.enabled = False
        self.biz = {k: Business(k, *v, inv=v[2]) for k, v in BLUEPRINTS.items()}
        self.ag = [self._new_agent() for _ in range(config.population)]
        self.dayc = DayCounters()
        self.essential_unmet_ema = 0.0
        self.gini_ema = 0.0
        self.hist: list[dict[str, Any]] = []
        self.build_budget_remaining = 0.0

    def _trait(self) -> float:
        spread = self.cfg.heterogeneity_span * clamp(self.cfg.heterogeneity, 0.0, 1.0)
        return clamp(1.0 + self.r.uniform(-spread, spread), 0.45, 1.65)

    def _new_agent(self) -> Agent:
        # Draw order mirrors the JSX initializer: position, initial needs, traits, cooldown.
        x = self.r.randrange(self.cfg.grid)
        y = self.r.randrange(self.cfg.grid)
        hunger = self.r.random() * 20
        wear = self.r.random() * 20
        boredom = self.r.random() * 20
        eco_debt = self.r.random() * 10
        traits = AgentTraits(
            hunger=self._trait(), boredom=self._trait(), wear=self._trait(),
            mobility=self._trait(), care_risk=self._trait(), social=self._trait(),
            discretionary=self._trait(),
        )
        cooldown = self.r.randrange(12)
        return Agent(
            x=x, y=y, daily=self.cfg.baseline_daily, wealth=self.cfg.initial_wealth,
            miles=self.cfg.miles_token, hunger=hunger, wear=wear, boredom=boredom,
            eco_debt=eco_debt, maker_cooldown=cooldown, tips=self.cfg.social_tips_per_day,
            traits=traits,
        )

    @staticmethod
    def gini(vals: list[float]) -> float:
        vals = sorted(max(0.0, v) for v in vals)
        n = len(vals)
        total = sum(vals)
        if not n or total <= 0:
            return 0.0
        weighted = sum((i + 1) * v for i, v in enumerate(vals))
        return 2 * weighted / (n * total) - (n + 1) / n

    def _scenario_state(self) -> tuple[float, float, float, float, dict[str, float]]:
        production = 1.0
        primary = self.cfg.primary_availability
        recycle = self.cfg.recycling_efficiency
        restoration = self.cfg.restoration_capability
        service_output: dict[str, float] = {}
        for s in self.scenarios:
            if not s.active(self.day):
                continue
            if s.kind == "production_capacity":
                production *= s.severity
            elif s.kind == "primary_material":
                primary *= s.severity
            elif s.kind == "recycling_efficiency":
                recycle *= s.severity
            elif s.kind == "restoration_capability":
                restoration *= s.severity
            elif s.kind == "service_output" and s.service:
                service_output[s.service] = service_output.get(s.service, 1.0) * s.severity
        return production, primary, clamp(recycle, 0.0, 1.0), max(0.0, restoration), service_output

    def _trans(self, a: Agent, key: str) -> bool:
        b = self.biz[key]
        if key == "PARK":
            return True
        if not b.essential and a.wealth < 4:
            return False
        if b.inv < 1:
            b.unmet_tick += 1
            self.dayc.stockouts += 1
            if b.essential:
                self.dayc.unmet += 1
                a.morale = max(0.0, a.morale - 1.5)
            return False
        b.inv -= 1
        b.demand_tick += 1
        if b.essential:
            price = 1.0
            from_daily = min(a.daily, price)
            a.daily -= from_daily
            short = price - from_daily
            if short > 0:
                a.debt += short
                self.dayc.buffer += short
                self.dayc.debt_issued += short
                self.debt_issued_total += short
        else:
            a.wealth -= 4
            if key == "MAKER":
                self.dayc.maker_transactions += 1
                self.dayc.maker_spending += 4
        fp = FOOT.get(key, 0.0)
        a.eco_debt += fp
        self.ecology = max(0.0, self.ecology - fp * 0.008)
        return True

    def _pressures(self) -> tuple[float, float, float, float]:
        g = self.gini([a.wealth for a in self.ag])
        self.gini_ema = 0.9 * self.gini_ema + 0.1 * g
        service_unmet = sum(b.unmet_ema for b in self.biz.values() if b.essential and b.id != "PARK")
        self.essential_unmet_ema = 0.88 * self.essential_unmet_ema + 0.12 * service_unmet

        eco_pressure = 0.0
        if self.eg.enabled:
            gap = max(0.0, self.eg.target - self.ecology) / max(1.0, self.eg.target - self.eg.hard_floor)
            trend = max(0.0, -(self.ecology - self.prev_ecology)) / 1.2
            eco_pressure = clamp(max(gap, trend), 0.0, 1.0)

        res_pressure = 0.0
        if self.rg.enabled and self.resources < self.rg.soft_floor:
            res_pressure = clamp(
                (self.rg.soft_floor - self.resources) / max(1.0, self.rg.soft_floor - self.rg.hard_floor),
                0.0, 1.0,
            )

        welfare_pressure = 0.0
        inequality_pressure = 0.0
        if self.wg.enabled:
            welfare_pressure = clamp(self.essential_unmet_ema / max(0.001, self.wg.unmet_target), 0.0, 1.0)
            inequality_pressure = clamp(max(0.0, self.gini_ema - self.wg.inequality_target) / 0.35, 0.0, 1.0)
        return eco_pressure, res_pressure, welfare_pressure, inequality_pressure

    def _material_cycle(self, primary_mult: float, recycling_eff: float) -> None:
        self.resources = min(
            self.cfg.resource_max,
            self.resources + self.cfg.primary_resource_inflow * primary_mult,
        )
        wear_by_service: dict[str, float] = {}
        gross_wear = 0.0
        for b in self.biz.values():
            if b.id == "PARK" or b.base <= 0:
                continue
            wear = b.base * b.installed * self.cfg.material_wear_per_rate_tick
            wear_by_service[b.id] = wear
            gross_wear += wear

        recycled = gross_wear * recycling_eff
        replacement = max(0.0, gross_wear - recycled)
        paid = min(self.resources, replacement)
        shortfall = max(0.0, replacement - paid)
        self.resources -= paid

        self.dayc.recycled += recycled
        self.dayc.material_loss += replacement
        self.dayc.maintenance_shortfall += shortfall
        self.material_recycled_total += recycled
        self.material_loss_total += replacement
        self.maintenance_shortfall_total += shortfall

        if shortfall > 1e-12 and gross_wear > 0:
            for b in self.biz.values():
                wear = wear_by_service.get(b.id)
                if not wear:
                    continue
                lost = shortfall * wear / gross_wear
                scale_loss = lost / max(1e-12, b.base * self.cfg.expansion_resource_cost_per_rate)
                b.installed = max(self.pg.min_scale, b.installed - scale_loss)
                b.scale = min(b.scale, b.installed)

    def _finance_weights(self) -> list[float]:
        p = max(0.0, self.finance.redistribution_progressivity)
        if p <= 1e-12:
            return [1.0 for _ in self.ag]
        weights = []
        for a in self.ag:
            total = max(0.0, a.wealth + a.financial_assets)
            weights.append(1.0 / ((1.0 + total) ** p))
        return weights

    def _distribute_finance_pool(self, amount: float) -> float:
        amount = min(max(0.0, amount), self.finance_pool)
        if amount <= 0 or not self.ag:
            return 0.0
        weights = self._finance_weights()
        den = sum(weights)
        if den <= 0:
            return 0.0
        self.finance_pool -= amount
        for a, w in zip(self.ag, weights):
            a.wealth += amount * w / den
        return amount

    def _finance_day(self) -> None:
        """End-of-day financialization transfer/revaluation step.

        Accounting convention: liquid wealth + financial assets + finance_pool is
        conserved by transfers. Only market revaluation changes nominal total wealth.
        The conservation residual metric should therefore stay near numerical zero.
        """
        f = self.finance
        if f.mode == "off":
            return

        before = sum(a.wealth + a.financial_assets for a in self.ag) + self.finance_pool
        book_return = 0.0

        # One-time haircut scenarios are applied at the start day only.
        for sc in self.scenarios:
            if sc.kind == "finance_market_haircut" and sc.start_day == self.day:
                keep = clamp(sc.severity, 0.0, 2.0)
                for a in self.ag:
                    old = a.financial_assets
                    a.financial_assets *= keep
                    book_return += a.financial_assets - old
                self.finance_market_index *= keep

        return_mult = 1.0
        for sc in self.scenarios:
            if sc.kind == "finance_return_multiplier" and sc.active(self.day):
                return_mult *= sc.severity
        daily_return = (f.base_return_daily + f.volatility_daily * (2 * self.finance_r.random() - 1)) * return_mult
        daily_return = max(-0.95, daily_return)
        self.finance_market_index = max(0.01, self.finance_market_index * (1 + daily_return))

        for a in self.ag:
            old = a.financial_assets
            a.financial_assets = max(0.0, a.financial_assets * (1 + daily_return))
            book_return += a.financial_assets - old

        # Asset servicing / intermediation fee: transferred to the finance pool.
        fees = 0.0
        for a in self.ag:
            fee = min(a.financial_assets, max(0.0, a.financial_assets * f.asset_fee_daily))
            a.financial_assets -= fee
            self.finance_pool += fee
            fees += fee

        # New discretionary wealth can be financialized. Conversion mode intentionally
        # throttles new inflow while retiring existing claims.
        inflow_mult = f.conversion_inflow_multiplier if f.mode == "conversion" else 1.0
        contributions = 0.0
        for a in self.ag:
            excess = max(0.0, a.wealth - f.liquid_wealth_floor)
            participation = clamp(f.participation_rate * a.traits.discretionary, 0.0, 1.0)
            contribution = min(excess, excess * f.contribution_rate * participation * inflow_mult)
            a.wealth -= contribution
            a.financial_assets += contribution
            contributions += contribution

        converted = 0.0
        if f.mode == "conversion":
            for a in self.ag:
                levy = min(a.financial_assets, max(0.0, a.financial_assets * f.conversion_rate_daily))
                a.financial_assets -= levy
                self.finance_pool += levy
                converted += levy

        recycled = 0.0
        if f.mode in {"recycling", "conversion"}:
            recycled = self._distribute_finance_pool(self.finance_pool * clamp(f.recycle_fraction, 0.0, 1.0))

        after = sum(a.wealth + a.financial_assets for a in self.ag) + self.finance_pool
        residual = (after - before) - book_return

        self.dayc.finance_contributions += contributions
        self.dayc.finance_fees += fees
        self.dayc.finance_recycled += recycled
        self.dayc.finance_converted += converted
        self.dayc.finance_book_return += book_return
        self.finance_contributions_total += contributions
        self.finance_fees_total += fees
        self.finance_recycled_total += recycled
        self.finance_converted_total += converted
        self.finance_book_return_total += book_return
        self.finance_conservation_residual_total += residual

    def _record_day(self, pressures: tuple[float, float, float, float], primary: float, recycle: float, restoration: float) -> None:
        eco_p, res_p, welfare_p, ineq_p = pressures
        automated = [b for b in self.biz.values() if b.id != "PARK"]
        self.hist.append({
            "day": self.day,
            "unmet": self.dayc.unmet,
            "buffer": self.dayc.buffer,
            "ecology": self.ecology,
            "morale": statistics.mean(a.morale for a in self.ag),
            "gini": self.gini([a.wealth for a in self.ag]),
            "total_wealth_gini": self.gini([a.wealth + a.financial_assets for a in self.ag]),
            "wealth": statistics.mean(a.wealth for a in self.ag),
            "financial_assets": statistics.mean(a.financial_assets for a in self.ag),
            "total_household_wealth": statistics.mean(a.wealth + a.financial_assets for a in self.ag),
            "finance_pool": self.finance_pool,
            "finance_market_index": self.finance_market_index,
            "total_debt": sum(a.debt for a in self.ag),
            "avg_scale": statistics.mean(b.scale for b in automated),
            "avg_installed": statistics.mean(b.installed for b in automated),
            "resources": self.resources,
            "expansion": self.dayc.expansion,
            "idle": self.dayc.idle,
            "produced": self.dayc.produced,
            "eco_below50": self.dayc.eco_below50,
            "eco_below35": self.dayc.eco_below35,
            "prod_interventions": self.dayc.prod_interventions,
            "eco_interventions": self.dayc.eco_interventions,
            "resource_interventions": self.dayc.resource_interventions,
            "welfare_interventions": self.dayc.welfare_interventions,
            "recycled": self.dayc.recycled,
            "material_loss": self.dayc.material_loss,
            "maintenance_shortfall": self.dayc.maintenance_shortfall,
            "salvaged": self.dayc.salvaged,
            "bank_blocked_expansion": self.dayc.bank_blocked_expansion,
            "governor_deferred_expansion": self.dayc.governor_deferred_expansion,
            "debt_issued": self.dayc.debt_issued,
            "debt_repaid": self.dayc.debt_repaid,
            "maker_transactions": self.dayc.maker_transactions,
            "maker_spending": self.dayc.maker_spending,
            "finance_contributions": self.dayc.finance_contributions,
            "finance_fees": self.dayc.finance_fees,
            "finance_recycled": self.dayc.finance_recycled,
            "finance_converted": self.dayc.finance_converted,
            "finance_book_return": self.dayc.finance_book_return,
            "eco_pressure": eco_p,
            "resource_pressure": res_p,
            "welfare_pressure": welfare_p,
            "inequality_pressure": ineq_p,
            "primary_availability": primary,
            "recycling_efficiency": recycle,
            "restoration_capability": restoration,
        })

    def _day_rollover(self, pressures: tuple[float, float, float, float], primary: float, recycle: float, restoration: float) -> None:
        self._finance_day()
        self._record_day(pressures, primary, recycle, restoration)
        self.day += 1
        self.hour = 0
        self.dayc = DayCounters()
        for a in self.ag:
            new_daily = self.cfg.baseline_daily
            repay = min(self.cfg.baseline_debt_repayment_per_day, new_daily, a.debt)
            new_daily -= repay
            a.debt -= repay
            self.dayc.debt_repaid += repay
            self.debt_repaid_total += repay
            a.daily = new_daily
            a.tips = self.cfg.social_tips_per_day
            a.received_tips_today = 0
            a.tipped_today.clear()

    def _social_allocation(self, ineq_p: float) -> None:
        if self.cfg.social_mode == "pairwise":
            n = len(self.ag)
            for i in range(n):
                for j in range(i + 1, n):
                    a1, a2 = self.ag[i], self.ag[j]
                    if abs(a1.x - a2.x) > 2 or abs(a1.y - a2.y) > 2:
                        continue
                    propensity = 0.20 * (a1.traits.social + a2.traits.social) / 2
                    if self.r.random() >= min(0.95, propensity):
                        continue
                    if self.wg.enabled and ineq_p > 0.05 and self.r.random() < 0.5 + 0.4 * ineq_p:
                        receiver_idx = i if a1.wealth <= a2.wealth else j
                        sender_idx = j if receiver_idx == i else i
                    else:
                        sender_idx, receiver_idx = (i, j) if self.r.random() > 0.5 else (j, i)
                    sender, receiver = self.ag[sender_idx], self.ag[receiver_idx]
                    if sender.tips <= 0 or receiver_idx in sender.tipped_today or receiver.received_tips_today >= self.cfg.max_tips_received_per_day:
                        continue
                    sender.tips -= 1
                    receiver.wealth += 1
                    receiver.received_tips_today += 1
                    sender.tipped_today.add(receiver_idx)
                    receiver.morale = min(100.0, receiver.morale + 20)
                    sender.morale = min(100.0, sender.morale + 5)
        else:
            wealths = [a.wealth for a in self.ag]
            med = statistics.median(wealths)
            for a in self.ag:
                p = 0.03 * a.traits.social
                if self.wg.enabled and ineq_p > 0:
                    p *= 1 + (0.9 * ineq_p if a.wealth <= med else -0.55 * ineq_p)
                if self.r.random() < clamp(p, 0.003, 0.30):
                    a.wealth += 1

    def tick(self) -> None:
        self.hour += 1
        self.age += 1
        self.prev_ecology = self.ecology
        for b in self.biz.values():
            b.demand_tick = 0
            b.unmet_tick = 0

        production_mult, primary_mult, recycling_eff, restoration_cap, service_output = self._scenario_state()
        self._material_cycle(primary_mult, recycling_eff)

        pressures_pre = self._pressures()
        if self.hour >= self.cfg.ticks_per_day:
            self._day_rollover(pressures_pre, primary_mult, recycling_eff, restoration_cap)

        eco_p, res_p, welfare_p, ineq_p = self._pressures()
        if self.cfg.control_mode == "governors":
            if eco_p > 0.05:
                self.dayc.eco_interventions += 1
            if res_p > 0.05:
                self.dayc.resource_interventions += 1
            if welfare_p > 0.05 or ineq_p > 0.05:
                self.dayc.welfare_interventions += 1

        self.ecology = min(100.0, self.ecology + self.cfg.natural_eco_regen * restoration_cap)
        discretionary_throttle = 1.0
        if self.cfg.control_mode == "governors":
            discretionary_throttle = clamp(
                1 - self.eg.discretionary_cut_max * eco_p - self.wg.discretionary_cut_max * welfare_p,
                0.15, 1.0,
            )

        for b in self.biz.values():
            if b.id == "PARK":
                continue
            active = b.base * b.scale
            if not b.essential:
                active *= discretionary_throttle
            effective = active * production_mult * service_output.get(b.id, 1.0)
            avail = max(0.0, b.max_inv - b.inv)
            prod = min(avail, effective)
            idle = max(0.0, effective - prod)
            b.inv += prod
            self.dayc.produced += prod
            self.dayc.idle += idle
            self.ecology = max(0.0, self.ecology - prod * b.eco - active * self.cfg.maintenance_eco_per_rate)

        if self.ecology < 50:
            self.dayc.eco_below50 += 1
        if self.ecology < 35:
            self.dayc.eco_below35 += 1

        park_trigger = self.eg.park_trigger_normal
        restore = self.cfg.park_restore * restoration_cap
        if self.cfg.control_mode == "governors" and self.eg.enabled:
            park_trigger = self.eg.park_trigger_normal - (self.eg.park_trigger_normal - self.eg.park_trigger_stress) * eco_p
            restore *= 1 + self.eg.restoration_gain * eco_p

        commons_restore_remaining = self.cfg.commons_restore_cap * restoration_cap
        for a in self.ag:
            a.hunger += 4 * a.traits.hunger
            a.boredom += 3 * a.traits.boredom
            a.wear += 1 * a.traits.wear
            a.maker_cooldown = max(0, a.maker_cooldown - 1)
            if a.hunger > 70 or a.boredom > 80 or a.wear > 90 or a.eco_debt > park_trigger:
                a.morale = max(0.0, a.morale - 2)
            else:
                a.morale = min(100.0, a.morale + 0.5)

            if a.state != "SEEK_CLINIC" and self.r.random() < 0.005 * a.traits.care_risk:
                a.state = "SEEK_CLINIC"
                b = self.biz["CLINIC"]
                a.target = (b.x, b.y)
                a.morale = max(0.0, a.morale - 10)

            if a.state != "SEEK_CLINIC":
                key: str | None = None
                if a.eco_debt > park_trigger:
                    key, a.state = "PARK", "SEEK_PARK"
                elif a.hunger > 70:
                    key, a.state = "FOOD", "SEEK_FOOD"
                elif a.boredom > 80:
                    key, a.state = "FUN", "SEEK_FUN"
                elif a.wear > 90:
                    key, a.state = "CLOTHES", "SEEK_CLOTHES"
                elif (
                    a.state == "WANDERING" and a.maker_cooldown <= 0 and a.wealth >= 4
                    and self.r.random() < 0.05 * a.traits.discretionary and discretionary_throttle > 0.30
                ):
                    key, a.state = "MAKER", "SEEK_MAKER"
                if key:
                    b = self.biz[key]
                    a.target = (b.x, b.y)
                elif a.state == "WANDERING" and (a.target is None or (a.x, a.y) == a.target):
                    a.target = None
                    if self.r.random() < self.cfg.ambient_probability * a.traits.mobility:
                        dx = self.r.randrange(-self.cfg.ambient_radius, self.cfg.ambient_radius + 1)
                        dy = self.r.randrange(-self.cfg.ambient_radius, self.cfg.ambient_radius + 1)
                        a.target = (
                            int(clamp(a.x + dx, 0, self.cfg.grid - 1)),
                            int(clamp(a.y + dy, 0, self.cfg.grid - 1)),
                        )

            moves = 2
            while moves > 0 and a.target and (a.x, a.y) != a.target:
                penalty = 2 if self.ecology < 40 else 1
                cost = self.cfg.miles_step * penalty
                if a.miles < cost:
                    if not self._trans(a, "TRANSIT"):
                        break
                    a.miles += self.cfg.miles_token
                a.miles -= cost
                a.eco_debt += cost * 0.008
                self.ecology = max(0.0, self.ecology - cost * 0.00008)
                tx, ty = a.target
                if a.x < tx:
                    a.x += 1
                elif a.x > tx:
                    a.x -= 1
                elif a.y < ty:
                    a.y += 1
                elif a.y > ty:
                    a.y -= 1
                moves -= 1

        for a in self.ag:
            if not a.target or (a.x, a.y) != a.target:
                continue
            if a.state == "SEEK_FOOD":
                if self._trans(a, "FOOD"):
                    a.hunger = 0; a.state = "WANDERING"; a.target = None; a.morale = min(100.0, a.morale + 10)
            elif a.state == "SEEK_FUN":
                if self._trans(a, "FUN"):
                    a.boredom = 0; a.state = "WANDERING"; a.target = None; a.morale = min(100.0, a.morale + 15)
            elif a.state == "SEEK_CLOTHES":
                if self._trans(a, "CLOTHES"):
                    a.wear = 0; a.state = "WANDERING"; a.target = None; a.morale = min(100.0, a.morale + 10)
            elif a.state == "SEEK_CLINIC":
                if self._trans(a, "CLINIC"):
                    a.state = "WANDERING"; a.target = None; a.morale = min(100.0, a.morale + 15)
            elif a.state == "SEEK_PARK":
                a.eco_debt = max(0.0, a.eco_debt - self.cfg.park_debt_reduce)
                actual = min(restore, commons_restore_remaining)
                commons_restore_remaining = max(0.0, commons_restore_remaining - actual)
                self.ecology = min(100.0, self.ecology + actual)
                a.state = "WANDERING"; a.target = None; a.morale = min(100.0, a.morale + 10)
            elif a.state == "SEEK_MAKER":
                if a.wealth < 4:
                    a.state = "WANDERING"; a.target = None; a.maker_cooldown = 12
                elif self._trans(a, "MAKER"):
                    a.state = "WANDERING"; a.target = None; a.maker_cooldown = 18; a.morale = min(100.0, a.morale + 5)

        self._social_allocation(ineq_p)

        for b in self.biz.values():
            if b.id == "PARK" or b.base <= 0:
                continue
            obs = b.demand_tick + b.unmet_tick
            b.ema = (1 - self.pg.alpha) * b.ema + self.pg.alpha * obs
            b.unmet_ema = (1 - self.pg.unmet_alpha) * b.unmet_ema + self.pg.unmet_alpha * b.unmet_tick

        if not self.pg.enabled or self.age % self.pg.interval != 0:
            return

        eco_p, res_p, welfare_p, ineq_p = self._pressures()
        if self.cfg.control_mode == "governors" and self.rg.enabled:
            self.build_budget_remaining = max(
                self.rg.build_budget_stressed,
                self.rg.build_budget_healthy - (self.rg.build_budget_healthy - self.rg.build_budget_stressed) * res_p,
            )
        else:
            self.build_budget_remaining = self.resources

        order = sorted([b for b in self.biz.values() if b.id != "PARK"], key=lambda b: (not b.essential, -b.unmet_ema))
        for b in order:
            stock_ratio = b.inv / b.max_inv
            demand_scale = b.ema * self.pg.reserve / b.base
            stock_pressure = max(0.0, self.pg.target_stock - stock_ratio) * 0.8
            shortage_pressure = min(1.5, b.unmet_ema * 0.35)
            desired = clamp(demand_scale + stock_pressure + shortage_pressure, self.pg.min_scale, self.pg.max_scale)
            if b.unmet_ema > 0.02:
                desired = max(desired, b.scale + 0.12)
            if self.age < self.pg.warmup and desired < b.scale:
                desired = b.scale

            if self.cfg.control_mode == "governors":
                reserve_cut = clamp(1 - self.eg.reserve_cut_max * eco_p - self.rg.reserve_cut_max * res_p, 0.45, 1.0)
                if b.essential:
                    if b.unmet_ema <= 0.02:
                        desired = max(self.pg.min_scale, desired * reserve_cut)
                    else:
                        desired = max(desired, b.scale + 0.12)
                else:
                    discretionary_modifier = clamp(
                        reserve_cut * (1 - self.wg.discretionary_cut_max * welfare_p) * (1 - self.eg.discretionary_cut_max * eco_p),
                        0.2, 1.0,
                    )
                    desired = max(self.pg.min_scale, desired * discretionary_modifier)
                self.dayc.prod_interventions += 1

            desired = clamp(desired, self.pg.min_scale, self.pg.max_scale)
            b.desired = desired
            delta = 0.0
            needs = desired > b.scale + self.pg.deadband and (stock_ratio < 0.65 or b.unmet_ema > 0.02 or demand_scale > b.scale * 0.85)
            contract = self.age >= self.pg.warmup and stock_ratio > 0.85 and b.unmet_ema < 0.01 and desired < b.scale - self.pg.deadband
            if needs:
                delta = min(self.pg.exp_step, desired - b.scale)
            elif contract:
                delta = -min(self.pg.con_step, b.scale - desired)
            if self.cfg.control_mode == "production" and self.ecology < 35 and delta > 0 and b.unmet_ema <= 0.02:
                delta *= 0.25
            if self.cfg.control_mode == "governors" and delta > 0 and eco_p > 0.65 and b.unmet_ema <= 0.02:
                delta *= max(0.15, 1 - eco_p)

            if delta > 0:
                proposed = clamp(b.scale + delta, self.pg.min_scale, self.pg.max_scale)
                build = max(0.0, proposed - b.installed)
                req = b.base * build * self.cfg.expansion_resource_cost_per_rate
                bank_available = self.resources
                policy_available = self.build_budget_remaining
                physically_affordable = min(req, bank_available)
                allowed = min(physically_affordable, policy_available)
                bank_blocked = max(0.0, req - bank_available)
                governor_deferred = max(0.0, physically_affordable - policy_available)
                if bank_blocked > 0:
                    self.dayc.bank_blocked_expansion += bank_blocked
                    self.bank_blocked_total += bank_blocked
                if governor_deferred > 0:
                    self.dayc.governor_deferred_expansion += governor_deferred
                    self.governor_deferred_total += governor_deferred
                if req > allowed and build > 0:
                    affordable = allowed / (b.base * self.cfg.expansion_resource_cost_per_rate)
                    proposed = min(proposed, b.installed + affordable)
                delta = proposed - b.scale
                actual_build = max(0.0, proposed - b.installed)
                cost = b.base * actual_build * self.cfg.expansion_resource_cost_per_rate
                if cost > 0:
                    self.resources = max(0.0, self.resources - cost)
                    self.build_budget_remaining = max(0.0, self.build_budget_remaining - cost)
                    self.spent += cost
                    b.spent += cost
                    self.dayc.expansion += cost
                    self.ecology = max(0.0, self.ecology - cost * self.cfg.expansion_eco_per_resource)
                    b.installed = max(b.installed, proposed)

            if abs(delta) > 1e-12:
                b.scale = clamp(b.scale + delta, self.pg.min_scale, min(self.pg.max_scale, b.installed))
                self.dayc.changes += 1

            excess = b.installed - max(b.scale, b.desired)
            if self.age >= self.pg.warmup and excess > self.cfg.decommission_gap and b.unmet_ema < 0.01 and stock_ratio > 0.88:
                b.underuse_intervals += 1
            else:
                b.underuse_intervals = max(0, b.underuse_intervals - 1)
            if b.underuse_intervals >= self.cfg.decommission_intervals:
                retire = min(self.cfg.decommission_step, excess)
                if retire > 0:
                    gross = b.base * retire * self.cfg.expansion_resource_cost_per_rate
                    recovered = gross * recycling_eff
                    self.resources = min(self.cfg.resource_max, self.resources + recovered)
                    self.dayc.salvaged += recovered
                    self.salvaged_total += recovered
                    b.installed = max(self.pg.min_scale, b.installed - retire)
                    b.scale = min(b.scale, b.installed)
                b.underuse_intervals = 0

    def run(self, days: int) -> "Sim":
        for _ in range(days * self.cfg.ticks_per_day):
            self.tick()
        # Record the final partial/current day only if it has not already been recorded.
        production_mult, primary, recycle, restoration, _ = self._scenario_state()
        _ = production_mult
        if self.hour > 0 and (not self.hist or self.hist[-1]["day"] != self.day):
            self._record_day(self._pressures(), primary, recycle, restoration)
        return self


def linear_slope(rows: list[dict[str, Any]], key: str) -> float:
    if len(rows) < 2:
        return 0.0
    xs = [float(i) for i in range(len(rows))]
    ys = [float(r[key]) for r in rows]
    xm, ym = statistics.mean(xs), statistics.mean(ys)
    den = sum((x - xm) ** 2 for x in xs)
    if den <= 0:
        return 0.0
    return sum((x - xm) * (y - ym) for x, y in zip(xs, ys)) / den


def summarize(sim: Sim, burn_days: int = 15, tail_days: int = 60) -> dict[str, Any]:
    hist = sim.hist[burn_days:] if len(sim.hist) > burn_days else sim.hist
    if not hist:
        raise ValueError("No simulation history available")
    tail = hist[-min(tail_days, len(hist)):]
    days = max(1, len(hist))
    pop = sim.cfg.population
    unmet_pc_day = sum(float(x["unmet"]) for x in hist) / (pop * days)
    eco_end = float(hist[-1]["ecology"])
    resource_end = float(hist[-1]["resources"])
    debt_end = float(hist[-1]["total_debt"])
    resource_slope = linear_slope(tail, "resources")
    ecology_slope = linear_slope(tail, "ecology")
    debt_slope = linear_slope(tail, "total_debt")
    maintenance_shortfall = sum(float(x["maintenance_shortfall"]) for x in tail)
    eco_sd = statistics.pstdev(float(x["ecology"]) for x in tail) if len(tail) > 1 else 0.0
    scale_sd = statistics.pstdev(float(x["avg_scale"]) for x in tail) if len(tail) > 1 else 0.0

    cfg = sim.cfg
    if unmet_pc_day >= cfg.classifier_unmet_failure:
        regime = "ACCESS_FAILURE"
    elif maintenance_shortfall > 0.01 and resource_end <= max(5.0, cfg.resource_max * 0.02):
        regime = "RESOURCE_EXHAUSTION"
    elif eco_end < cfg.classifier_eco_collapse:
        regime = "ECOLOGICAL_COLLAPSE"
    elif resource_slope < cfg.classifier_material_slope_tol:
        regime = "RESERVE_DRAWING"
    elif debt_slope > cfg.classifier_debt_slope_tol:
        regime = "DEBT_ACCUMULATING"
    elif eco_end < cfg.classifier_eco_sustainable:
        regime = "DEGRADED_STABLE"
    elif eco_sd > 8.0 and scale_sd > 0.10:
        regime = "OSCILLATION"
    else:
        regime = "SUSTAINABLE"

    return {
        "seed": sim.seed,
        "population": pop,
        "control_mode": cfg.control_mode,
        "heterogeneity": cfg.heterogeneity,
        "social_mode": cfg.social_mode,
        "days_recorded": len(sim.hist),
        "unmet_pc_day": unmet_pc_day,
        "morale": statistics.mean(float(x["morale"]) for x in hist),
        "eco_end": eco_end,
        "eco_min": min(float(x["ecology"]) for x in sim.hist),
        "eco_slope_tail": ecology_slope,
        "eco_sd_tail": eco_sd,
        "gini": statistics.mean(float(x["gini"]) for x in hist),
        "total_wealth_gini": statistics.mean(float(x["total_wealth_gini"]) for x in hist),
        "avg_wealth": statistics.mean(float(x["wealth"]) for x in hist),
        "avg_financial_assets": statistics.mean(float(x["financial_assets"]) for x in hist),
        "avg_total_household_wealth": statistics.mean(float(x["total_household_wealth"]) for x in hist),
        "finance_mode": sim.finance.mode,
        "finance_pool_end": float(hist[-1]["finance_pool"]),
        "finance_market_index_end": float(hist[-1]["finance_market_index"]),
        "financialization_ratio_end": (sum(a.financial_assets for a in sim.ag) + sim.finance_pool) / max(1e-12, sum(a.wealth + a.financial_assets for a in sim.ag) + sim.finance_pool),
        "finance_contributions_total": sim.finance_contributions_total,
        "finance_fees_total": sim.finance_fees_total,
        "finance_recycled_total": sim.finance_recycled_total,
        "finance_converted_total": sim.finance_converted_total,
        "finance_book_return_total": sim.finance_book_return_total,
        "finance_conservation_residual": sim.finance_conservation_residual_total,
        "maker_spending_per_day": sum(float(x["maker_spending"]) for x in hist) / days,
        "maker_transactions_per_day": sum(float(x["maker_transactions"]) for x in hist) / days,
        "debt_end": debt_end,
        "debt_slope_tail": debt_slope,
        "avg_scale": statistics.mean(float(x["avg_scale"]) for x in hist),
        "avg_installed": statistics.mean(float(x["avg_installed"]) for x in hist),
        "scale_sd_tail": scale_sd,
        "resources_end": resource_end,
        "material_slope_tail": resource_slope,
        "expansion_spent": sim.spent,
        "maintenance_shortfall_tail": maintenance_shortfall,
        "material_recycled_total": sim.material_recycled_total,
        "material_loss_total": sim.material_loss_total,
        "salvaged_total": sim.salvaged_total,
        "bank_blocked_total": sim.bank_blocked_total,
        "governor_deferred_total": sim.governor_deferred_total,
        "debt_issued_total": sim.debt_issued_total,
        "debt_repaid_total": sim.debt_repaid_total,
        "regime": regime,
    }


def dataclass_from_dict(cls, data: dict[str, Any]):
    allowed = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in data.items() if k in allowed})


def scenario_from_dict(d: dict[str, Any]) -> Scenario:
    return dataclass_from_dict(Scenario, d)


def default_manifest() -> dict[str, Any]:
    return {
        "model_version": MODEL_VERSION,
        "experiment": {
            "name": "baseline-validation",
            "days": 180,
            "burn_days": 60,
            "tail_days": 60,
            "seeds": [1, 2, 3, 4, 5],
        },
        "config": asdict(ModelConfig()),
        "governors": {
            "production": asdict(ProductionGovernor()),
            "ecology": asdict(EcologyGovernor()),
            "resource": asdict(ResourceGovernor()),
            "welfare": asdict(WelfareGovernor()),
        },
        "finance": asdict(FinanceConfig()),
        "scenarios": [],
        "notes": "Toy-model experiment manifest. Keep all assumptions explicit and versioned.",
    }


def load_manifest(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def make_sim_from_manifest(manifest: dict[str, Any], seed: int) -> Sim:
    cfg = dataclass_from_dict(ModelConfig, manifest.get("config", {}))
    gov = manifest.get("governors", {})
    pg = dataclass_from_dict(ProductionGovernor, gov.get("production", {}))
    eg = dataclass_from_dict(EcologyGovernor, gov.get("ecology", {}))
    rg = dataclass_from_dict(ResourceGovernor, gov.get("resource", {}))
    wg = dataclass_from_dict(WelfareGovernor, gov.get("welfare", {}))
    finance = dataclass_from_dict(FinanceConfig, manifest.get("finance", {}))
    scenarios = [scenario_from_dict(x) for x in manifest.get("scenarios", [])]
    return Sim(cfg, seed=seed, scenarios=scenarios, production_governor=pg, ecology_governor=eg, resource_governor=rg, welfare_governor=wg, finance_config=finance)


def mean_numeric(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in rows[0]:
        vals = [r[key] for r in rows]
        if key == "seed":
            out[key] = "aggregate"
        elif all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
            out[key] = statistics.mean(float(v) for v in vals)
        elif key == "regime":
            counts: dict[str, int] = {}
            for v in vals:
                counts[str(v)] = counts.get(str(v), 0) + 1
            out[key] = max(counts, key=counts.get)
            out["regime_counts"] = json.dumps(counts, sort_keys=True)
        else:
            out[key] = vals[0]
    return out


def run_manifest(manifest: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    exp = manifest.get("experiment", {})
    days = int(exp.get("days", 180))
    burn = int(exp.get("burn_days", 60))
    tail = int(exp.get("tail_days", 60))
    seeds = [int(s) for s in exp.get("seeds", [1, 2, 3])]
    raw: list[dict[str, Any]] = []
    daily: list[dict[str, Any]] = []
    for seed in seeds:
        sim = make_sim_from_manifest(manifest, seed).run(days)
        row = summarize(sim, burn_days=burn, tail_days=tail)
        row["experiment"] = exp.get("name", "manifest-run")
        raw.append(row)
        for d in sim.hist:
            daily.append({"experiment": exp.get("name", "manifest-run"), "seed": seed, **d})
    agg = mean_numeric(raw)
    agg["seeds"] = len(seeds)
    agg["experiment"] = exp.get("name", "manifest-run")
    return raw, [agg], daily


def manifest_for_case(name: str, cfg_updates: dict[str, Any], scenarios: list[dict[str, Any]] | None = None, *, finance_updates: dict[str, Any] | None = None, days=120, seeds=(1, 2, 3)) -> dict[str, Any]:
    m = default_manifest()
    m["experiment"].update({"name": name, "days": days, "burn_days": max(15, days // 3), "tail_days": min(60, max(20, days // 3)), "seeds": list(seeds)})
    m["config"].update(cfg_updates)
    if finance_updates:
        m["finance"].update(finance_updates)
    m["scenarios"] = scenarios or []
    return m


def run_suite(kind: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    quick = kind == "quick"
    seeds = (1,) if quick else (1, 2, 3, 4, 5)
    days = 60 if quick else 180
    cases: list[dict[str, Any]] = []

    populations = [60, 100, 150] if quick else [60, 100, 125, 150]
    for pop in populations:
        for mode in ["fixed", "production", "governors"]:
            cases.append(manifest_for_case(f"population-{pop}-{mode}", {"population": pop, "control_mode": mode}, days=days, seeds=seeds))

    heterogeneity_levels = [0.0, 0.50] if quick else [0.0, 0.35, 0.70]
    for hetero in heterogeneity_levels:
        cases.append(manifest_for_case(f"heterogeneity-{hetero:.2f}", {"population": 100, "control_mode": "governors", "heterogeneity": hetero}, days=days, seeds=seeds))

    if quick:
        material_pairs = [(0.0, 0.80), (1.0, 0.80), (1.0, 0.95), (2.0, 0.25)]
    else:
        material_pairs = [(p, r) for p in [0.0, 0.5, 1.0, 2.0] for r in [0.25, 0.80, 0.95]]
    for primary, recycling in material_pairs:
        cases.append(manifest_for_case(
            f"materials-p{primary:.1f}-r{recycling:.2f}",
            {"population": 125, "control_mode": "governors", "restoration_capability": 1.1, "primary_availability": primary, "recycling_efficiency": recycling},
            days=days, seeds=seeds,
        ))

    for finance_mode in ["off", "retained", "recycling", "conversion"]:
        cases.append(manifest_for_case(
            f"finance-{finance_mode}",
            {"population": 100, "control_mode": "governors", "heterogeneity": 0.35},
            finance_updates={"mode": finance_mode},
            days=days, seeds=seeds,
        ))

    if not quick:
        cases.append(manifest_for_case(
            "finance-conversion-crash",
            {"population": 100, "control_mode": "governors", "heterogeneity": 0.35},
            [{"kind": "finance_market_haircut", "start_day": 60, "duration_days": 1, "severity": 0.70, "label": "30% financial asset haircut"}],
            finance_updates={"mode": "conversion"},
            days=days, seeds=seeds,
        ))

    cases.extend([
        manifest_for_case(
            "shock-production-50pct",
            {"population": 100, "control_mode": "governors"},
            [{"kind": "production_capacity", "start_day": 20 if quick else 30, "duration_days": 7, "severity": 0.50, "label": "50% production"}],
            days=days, seeds=seeds,
        ),
        manifest_for_case(
            "shock-primary-cutoff",
            {"population": 125, "control_mode": "governors", "restoration_capability": 1.1},
            [{"kind": "primary_material", "start_day": 20 if quick else 30, "duration_days": 20 if quick else 30, "severity": 0.0, "label": "material import cutoff"}],
            days=days, seeds=seeds,
        ),
    ])
    if not quick:
        cases.extend([
            manifest_for_case(
                "shock-recycling-failure",
                {"population": 125, "control_mode": "governors", "restoration_capability": 1.1},
                [{"kind": "recycling_efficiency", "start_day": 30, "duration_days": 30, "severity": 0.20, "label": "80% recycling capacity loss"}],
                days=days, seeds=seeds,
            ),
            manifest_for_case(
                "shock-transit-50pct",
                {"population": 100, "control_mode": "governors"},
                [{"kind": "service_output", "service": "TRANSIT", "start_day": 30, "duration_days": 14, "severity": 0.50, "label": "transit outage"}],
                days=days, seeds=seeds,
            ),
        ])

    all_raw: list[dict[str, Any]] = []
    all_agg: list[dict[str, Any]] = []
    all_daily: list[dict[str, Any]] = []
    for m in cases:
        raw, agg, daily = run_manifest(m)
        all_raw.extend(raw)
        all_agg.extend(agg)
        if not quick:
            all_daily.extend(daily)
    return all_raw, all_agg, all_daily


def write_csv(path: str | Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    keys: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key); keys.append(key)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description="EconSim V8.5 reproducible finance research harness")
    ap.add_argument("--manifest", help="Run a JSON experiment manifest")
    ap.add_argument("--write-default-manifest", help="Write an example manifest and exit")
    ap.add_argument("--suite", choices=["quick", "validation"], help="Run a built-in stress / sensitivity suite")
    ap.add_argument("--out", default="./EconSimV8_5_aggregate.csv", help="Aggregate results CSV")
    ap.add_argument("--raw-out", default="./EconSimV8_5_raw.csv", help="Per-seed results CSV")
    ap.add_argument("--daily-out", default="./EconSimV8_5_daily.csv", help="Daily history CSV")
    ap.add_argument("--manifest-copy", default="./EconSimV8_5_manifest_used.json", help="Write normalized manifest used")
    args = ap.parse_args()

    if args.write_default_manifest:
        Path(args.write_default_manifest).write_text(json.dumps(default_manifest(), indent=2), encoding="utf-8")
        print(args.write_default_manifest)
        return

    if args.manifest:
        manifest = load_manifest(args.manifest)
        raw, agg, daily = run_manifest(manifest)
        Path(args.manifest_copy).write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    else:
        raw, agg, daily = run_suite(args.suite or "quick")
        Path(args.manifest_copy).write_text(json.dumps({"model_version": MODEL_VERSION, "suite": args.suite or "quick"}, indent=2), encoding="utf-8")

    write_csv(args.raw_out, raw)
    write_csv(args.out, agg)
    if daily:
        write_csv(args.daily_out, daily)
    print(f"model={MODEL_VERSION} aggregate={args.out} raw={args.raw_out} daily_rows={len(daily)}")
    for row in agg[:8]:
        print(row)


if __name__ == "__main__":
    main()
