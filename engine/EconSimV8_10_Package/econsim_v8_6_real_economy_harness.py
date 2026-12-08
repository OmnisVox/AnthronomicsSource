#!/usr/bin/env python3
"""EconSim V8.6 Real Economy Lab.

V8.6 extends the V8.5 reproducible finance/material/governor lab with an
optional process-realistic physical economy.  When real_economy.enabled is
false, the V8.5 engine is used unchanged for backward-conformance tests.

The real-economy layer adds:
- explicit population structure modes (homogeneous, continuous, synthetic_mix),
- explicit demand orders and persistent backlogs,
- fixed-coefficient (Leontief-style) production recipes,
- finite labor, energy, food-feedstock, bulk-material, and medical-supply stocks,
- production lead times / work in process,
- food spoilage,
- explicit order fulfillment and waiting-time metrics,
- demand-driven production planning using orders + backlog rather than sales alone,
- new labor/input/supply-chain shocks,
- physical stock/flow accounting and per-sector diagnostics.

All coefficients remain synthetic model units.  The goal is to close physical
loops and expose failure modes, not to claim empirical calibration.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Iterable

import econsim_v8_5_finance_harness as v85

MODEL_VERSION = "8.6.1-real-economy-lab-queue-patience"
TPD = 24


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


@dataclass
class RealEconomyConfig:
    enabled: bool = True
    population_mode: str = "synthetic_mix"  # homogeneous | continuous | synthetic_mix

    # Synthetic population mix. These are experimental defaults, not census calibration.
    worker_fraction: float = 0.60
    caregiver_fraction: float = 0.15
    dependent_fraction: float = 0.15
    senior_fraction: float = 0.10
    worker_hours_per_day: float = 6.0
    caregiver_hours_per_day: float = 4.0
    dependent_hours_per_day: float = 0.0
    senior_hours_per_day: float = 0.5
    labor_morale_floor: float = 0.65

    # Upstream daily physical supply in synthetic units, calibrated to leave
    # headroom around the current 100-agent baseline rather than scaling magically
    # with population.
    energy_supply_per_day: float = 70.0
    food_feedstock_supply_per_day: float = 86.0
    bulk_material_supply_per_day: float = 40.0
    medical_supply_per_day: float = 8.0
    input_buffer_days_initial: float = 2.0
    input_buffer_days_max: float = 7.0

    # Production-control terms.
    target_inventory_fraction: float = 0.55
    backlog_capacity_weight: float = 0.10
    order_ema_alpha: float = 0.12
    production_priority_essential_bonus: float = 3.0

    # Upstream ecological pressure per physical input unit.
    energy_eco_cost: float = 0.0008
    food_feedstock_eco_cost: float = 0.0004
    bulk_material_eco_cost: float = 0.0012
    medical_supply_eco_cost: float = 0.0015

    # Diagnostics / analytical conventions.
    input_shortage_binding_threshold: float = 0.05
    backlog_failure_per_capita: float = 0.25

    # Queue behaviour (V8.6.1). 0 = legacy V8.6: an agent waits at an empty
    # service indefinitely and cannot act on any other need. >0 = after this many
    # ticks backordered the agent leaves the queue, keeps the order open (same
    # start time, no new order counted), and retries after defer_retry_ticks.
    # Deferred essential need still counts as unmet every tick.
    queue_patience_ticks: int = 0
    defer_retry_ticks: int = 6

    # Worst-stretch diagnostics (analytical conventions, not model behaviour).
    bad_day_unmet_pc: float = 0.5      # unmet essential hours per person-day that marks a "bad day"
    recovery_clear_days: int = 3        # consecutive good days required to call a shock recovered


@dataclass(frozen=True)
class Recipe:
    labor: float
    energy: float = 0.0
    food_feedstock: float = 0.0
    bulk_material: float = 0.0
    medical_supply: float = 0.0
    lead_ticks: int = 0
    spoilage_daily: float = 0.0


RECIPES: dict[str, Recipe] = {
    "FOOD": Recipe(labor=0.45, energy=0.05, food_feedstock=0.50, lead_ticks=2, spoilage_daily=0.020),
    "CLOTHES": Recipe(labor=1.50, energy=0.08, bulk_material=0.60, lead_ticks=12),
    "TRANSIT": Recipe(labor=0.25, energy=0.40, lead_ticks=0),
    "FUN": Recipe(labor=0.75, energy=0.04, lead_ticks=0),
    "CLINIC": Recipe(labor=2.50, energy=0.10, medical_supply=0.50, lead_ticks=0),
    "MAKER": Recipe(labor=1.20, energy=0.15, bulk_material=0.80, lead_ticks=8),
}


@dataclass
class RealDayCounters:
    orders_created: float = 0.0
    orders_fulfilled: float = 0.0
    essential_orders_created: float = 0.0
    essential_orders_fulfilled: float = 0.0
    completed_wait_hours: float = 0.0
    outstanding_wait_hours: float = 0.0
    production_started: float = 0.0
    production_completed: float = 0.0
    spoilage: float = 0.0
    labor_available: float = 0.0
    labor_used: float = 0.0
    energy_inflow: float = 0.0
    energy_used: float = 0.0
    food_feedstock_inflow: float = 0.0
    food_feedstock_used: float = 0.0
    bulk_material_inflow: float = 0.0
    bulk_material_used: float = 0.0
    medical_supply_inflow: float = 0.0
    medical_supply_used: float = 0.0
    capacity_limited_units: float = 0.0
    labor_limited_units: float = 0.0
    energy_limited_units: float = 0.0
    food_feedstock_limited_units: float = 0.0
    bulk_material_limited_units: float = 0.0
    medical_supply_limited_units: float = 0.0
    transit_requests: float = 0.0
    transit_fulfilled: float = 0.0
    order_deferrals: float = 0.0
    order_balks: float = 0.0
    peak_essential_waiting: float = 0.0
    deferred_need_hours: float = 0.0


ARCHETYPES: dict[str, dict[str, float]] = {
    "worker": {
        "hunger": 1.00, "boredom": 0.95, "wear": 1.00, "mobility": 1.05,
        "care_risk": 0.80, "social": 1.00, "discretionary": 1.10,
        "labor_productivity": 1.00,
    },
    "caregiver": {
        "hunger": 1.00, "boredom": 1.00, "wear": 1.00, "mobility": 0.90,
        "care_risk": 0.90, "social": 1.20, "discretionary": 0.95,
        "labor_productivity": 0.95,
    },
    "dependent": {
        "hunger": 0.90, "boredom": 1.20, "wear": 1.05, "mobility": 0.80,
        "care_risk": 0.90, "social": 1.10, "discretionary": 0.70,
        "labor_productivity": 0.00,
    },
    "senior": {
        "hunger": 0.85, "boredom": 0.95, "wear": 0.90, "mobility": 0.60,
        "care_risk": 1.60, "social": 1.00, "discretionary": 0.80,
        "labor_productivity": 0.75,
    },
}


class RealEconomySim(v85.Sim):
    def __init__(self, *args, real_config: RealEconomyConfig | None = None, **kwargs):
        self.real = real_config or RealEconomyConfig()
        super().__init__(*args, **kwargs)
        self.process_r = v85.XorShift32(self.seed ^ 0xC0FFEE11)
        self.realc = RealDayCounters()
        self.completed_wait_log: list[tuple[int, float]] = []
        self.input_stocks: dict[str, float] = {}
        self.input_inflow_total = {k: 0.0 for k in ["energy", "food_feedstock", "bulk_material", "medical_supply"]}
        self.input_used_total = {k: 0.0 for k in self.input_inflow_total}
        self.input_initial = {k: 0.0 for k in self.input_inflow_total}
        self.total_spoilage = 0.0
        self.total_orders_created = 0.0
        self.total_orders_fulfilled = 0.0
        self.total_completed_wait_hours = 0.0
        self.total_production_started = 0.0
        self.total_production_completed = 0.0
        self.sector_daily: list[dict[str, Any]] = []
        self._init_real_economy()

    def _init_real_economy(self) -> None:
        # Configure population structure with an independent RNG stream so changing
        # demographic assumptions does not perturb the behavioral random sequence.
        if self.real.population_mode not in {"homogeneous", "continuous", "synthetic_mix"}:
            raise ValueError(f"Unknown population_mode: {self.real.population_mode}")
        fractions = [
            ("worker", self.real.worker_fraction),
            ("caregiver", self.real.caregiver_fraction),
            ("dependent", self.real.dependent_fraction),
            ("senior", self.real.senior_fraction),
        ]
        total = sum(max(0.0, x[1]) for x in fractions) or 1.0
        cumulative: list[tuple[str, float]] = []
        acc = 0.0
        for name, f in fractions:
            acc += max(0.0, f) / total
            cumulative.append((name, acc))

        for a in self.ag:
            if self.real.population_mode == "homogeneous":
                archetype = "worker"
            elif self.real.population_mode == "continuous":
                archetype = "continuous"
            else:
                u = self.process_r.random()
                archetype = next((name for name, c in cumulative if u <= c), "worker")
            a.archetype = archetype
            a.pending_service = None
            a.order_started_age = None
            a.order_backordered = False
            a.backorder_ticks = 0
            a.deferred = {}
            a.balk_until = {}
            a.labor_hours_day = self._hours_for_archetype(archetype)
            a.labor_productivity = 1.0
            if archetype != "continuous":
                profile = ARCHETYPES[archetype]
                a.traits.hunger = profile["hunger"]
                a.traits.boredom = profile["boredom"]
                a.traits.wear = profile["wear"]
                a.traits.mobility = profile["mobility"]
                a.traits.care_risk = profile["care_risk"]
                a.traits.social = profile["social"]
                a.traits.discretionary = profile["discretionary"]
                a.labor_productivity = profile["labor_productivity"]
            elif self.real.population_mode == "continuous":
                # Existing V8.5 continuous traits are kept. Labor participation is
                # continuous as well instead of using archetype labels.
                a.labor_hours_day = self.real.worker_hours_per_day * clamp(a.traits.mobility, 0.4, 1.4)
                a.labor_productivity = clamp((a.traits.mobility + a.traits.discretionary) / 2, 0.6, 1.4)

        daily_supply = {
            "energy": self.real.energy_supply_per_day,
            "food_feedstock": self.real.food_feedstock_supply_per_day,
            "bulk_material": self.real.bulk_material_supply_per_day,
            "medical_supply": self.real.medical_supply_per_day,
        }
        for k, per_day in daily_supply.items():
            initial = max(0.0, per_day * self.real.input_buffer_days_initial)
            self.input_stocks[k] = initial
            self.input_initial[k] = initial

        for b in self.biz.values():
            if b.id == "PARK":
                continue
            b.backlog = 0.0  # all open orders, including customers in transit
            b.backorders = 0.0  # open orders that actually reached service and found no stock
            b.orders_tick = 0.0
            b.orders_ema = 0.0
            b.fulfilled_tick = 0.0
            b.wip = []  # list[(release_age, qty)]
            b.production_started_tick = 0.0
            b.production_completed_tick = 0.0
            b.input_limited_tick = 0.0
            b.capacity_limited_tick = 0.0
            b.spoilage_tick = 0.0
            b.output_initial = b.inv
            b.output_completed_total = 0.0
            b.output_fulfilled_total = 0.0
            b.output_spoiled_total = 0.0

    def _hours_for_archetype(self, archetype: str) -> float:
        return {
            "worker": self.real.worker_hours_per_day,
            "caregiver": self.real.caregiver_hours_per_day,
            "dependent": self.real.dependent_hours_per_day,
            "senior": self.real.senior_hours_per_day,
            "continuous": self.real.worker_hours_per_day,
        }.get(archetype, self.real.worker_hours_per_day)

    def _real_scenario_state(self) -> dict[str, float]:
        state = {
            "labor": 1.0,
            "energy": 1.0,
            "food_feedstock": 1.0,
            "bulk_material": 1.0,
            "medical_supply": 1.0,
        }
        for s in self.scenarios:
            if not s.active(self.day):
                continue
            mapping = {
                "labor_availability": "labor",
                "energy_supply": "energy",
                "food_feedstock": "food_feedstock",
                "bulk_material": "bulk_material",
                "medical_supply": "medical_supply",
            }
            if s.kind in mapping:
                state[mapping[s.kind]] *= s.severity
        return state

    def _release_wip_and_spoil(self) -> None:
        for b in self.biz.values():
            if b.id == "PARK":
                continue
            released = 0.0
            if b.wip:
                remain = []
                for release_age, qty in b.wip:
                    if release_age <= self.age:
                        room = max(0.0, b.max_inv - b.inv)
                        done = min(room, qty)
                        b.inv += done
                        released += done
                        leftover = qty - done
                        if leftover > 1e-12:
                            remain.append((self.age + 1, leftover))
                    else:
                        remain.append((release_age, qty))
                b.wip = remain
            b.production_completed_tick = released
            self.realc.production_completed += released
            self.total_production_completed += released
            b.output_completed_total += released

            recipe = RECIPES.get(b.id)
            if recipe and recipe.spoilage_daily > 0 and b.inv > 0:
                tick_rate = 1.0 - (1.0 - recipe.spoilage_daily) ** (1.0 / self.cfg.ticks_per_day)
                loss = min(b.inv, b.inv * tick_rate)
                b.inv -= loss
                b.spoilage_tick = loss
                self.realc.spoilage += loss
                self.total_spoilage += loss
                b.output_spoiled_total += loss
            else:
                b.spoilage_tick = 0.0

    def _replenish_inputs(self, supply_mult: dict[str, float]) -> None:
        daily = {
            "energy": self.real.energy_supply_per_day,
            "food_feedstock": self.real.food_feedstock_supply_per_day,
            "bulk_material": self.real.bulk_material_supply_per_day,
            "medical_supply": self.real.medical_supply_per_day,
        }
        mult_fields = {
            "energy": "energy",
            "food_feedstock": "food_feedstock",
            "bulk_material": "bulk_material",
            "medical_supply": "medical_supply",
        }
        eco_cost = {
            "energy": self.real.energy_eco_cost,
            "food_feedstock": self.real.food_feedstock_eco_cost,
            "bulk_material": self.real.bulk_material_eco_cost,
            "medical_supply": self.real.medical_supply_eco_cost,
        }
        for k, amount_day in daily.items():
            inflow = max(0.0, amount_day * supply_mult[mult_fields[k]] / self.cfg.ticks_per_day)
            cap = max(0.0, amount_day * self.real.input_buffer_days_max)
            actual = min(inflow, max(0.0, cap - self.input_stocks[k]))
            self.input_stocks[k] += actual
            self.input_inflow_total[k] += actual
            setattr(self.realc, f"{k}_inflow", getattr(self.realc, f"{k}_inflow") + actual)
            self.ecology = max(0.0, self.ecology - actual * eco_cost[k])

    def _labor_available_tick(self, labor_mult: float) -> float:
        total = 0.0
        for a in self.ag:
            morale_factor = self.real.labor_morale_floor + (1.0 - self.real.labor_morale_floor) * clamp(a.morale / 100.0, 0.0, 1.0)
            total += max(0.0, a.labor_hours_day * a.labor_productivity * morale_factor)
        return total * max(0.0, labor_mult) / self.cfg.ticks_per_day

    def _input_limit(self, recipe: Recipe, labor_available: float) -> tuple[float, str]:
        limits: list[tuple[float, str]] = []
        if recipe.labor > 0:
            limits.append((labor_available / recipe.labor, "labor"))
        for k in ["energy", "food_feedstock", "bulk_material", "medical_supply"]:
            coeff = getattr(recipe, k)
            if coeff > 0:
                limits.append((self.input_stocks[k] / coeff, k))
        if not limits:
            return math.inf, "none"
        return min(limits, key=lambda x: x[0])

    def _consume_inputs(self, recipe: Recipe, qty: float) -> None:
        for k in ["energy", "food_feedstock", "bulk_material", "medical_supply"]:
            coeff = getattr(recipe, k)
            used = max(0.0, coeff * qty)
            self.input_stocks[k] = max(0.0, self.input_stocks[k] - used)
            self.input_used_total[k] += used
            setattr(self.realc, f"{k}_used", getattr(self.realc, f"{k}_used") + used)
        labor_used = max(0.0, recipe.labor * qty)
        self.realc.labor_used += labor_used

    def _production_priority(self, b: Any) -> float:
        stock_ratio = b.inv / max(1e-9, b.max_inv)
        target_gap = max(0.0, self.real.target_inventory_fraction - stock_ratio)
        priority = 1.0 + 2.0 * target_gap + 0.50 * b.backorders
        if b.essential:
            priority += self.real.production_priority_essential_bonus
        return priority

    def _physical_production(self, production_mult: float, service_output: dict[str, float], labor_mult: float) -> None:
        self._release_wip_and_spoil()
        labor_remaining = self._labor_available_tick(labor_mult)
        self.realc.labor_available += labor_remaining

        discretionary_throttle = 1.0
        eco_p, _, welfare_p, _ = self._pressures()
        if self.cfg.control_mode == "governors":
            discretionary_throttle = clamp(
                1 - self.eg.discretionary_cut_max * self._luxury_eco_pressure(eco_p) - self.wg.discretionary_cut_max * welfare_p,
                0.15, 1.0,
            )

        businesses = [b for b in self.biz.values() if b.id != "PARK"]
        businesses.sort(key=lambda b: (-self._production_priority(b), b.id))
        for b in businesses:
            recipe = self._recipe(b)
            active_capacity = b.base * b.scale * production_mult * service_output.get(b.id, 1.0)
            if not b.essential:
                active_capacity *= discretionary_throttle

            wip_qty = sum(q for _, q in b.wip)
            room = max(0.0, b.max_inv - b.inv - wip_qty)
            target_inventory = b.max_inv * self.real.target_inventory_fraction
            target_gap = max(0.0, target_inventory - b.inv - wip_qty)
            demand_target = max(0.0, b.orders_ema + self.real.backlog_capacity_weight * b.backorders)
            demand_need = max(demand_target, b.backorders * 0.35)
            desired_unclipped = max(target_gap * 0.20, demand_need)
            desired_start = min(room, desired_unclipped, active_capacity)

            # Diagnostic constraint accounting only charges capacity/input limits
            # against current demand/backorders, not against optional safety-stock rebuilding.
            b.capacity_limited_tick = max(0.0, min(room, demand_need) - active_capacity)
            self.realc.capacity_limited_units += b.capacity_limited_tick

            input_limit, binding = self._input_limit(recipe, labor_remaining)
            qty = max(0.0, min(desired_start, input_limit))
            qty = self._production_money_limit(b, recipe, qty)
            demand_after_capacity = min(room, active_capacity, demand_need)
            shortage = max(0.0, demand_after_capacity - min(demand_after_capacity, input_limit))
            if shortage > 1e-12:
                b.input_limited_tick = shortage
                counter = {
                    "labor": "labor_limited_units",
                    "energy": "energy_limited_units",
                    "food_feedstock": "food_feedstock_limited_units",
                    "bulk_material": "bulk_material_limited_units",
                    "medical_supply": "medical_supply_limited_units",
                }.get(binding)
                if counter:
                    setattr(self.realc, counter, getattr(self.realc, counter) + shortage)
            else:
                b.input_limited_tick = 0.0

            if qty <= 0:
                b.production_started_tick = 0.0
                continue
            self._consume_inputs(recipe, qty)
            self._on_production(b, recipe, qty)
            labor_remaining = max(0.0, labor_remaining - recipe.labor * qty)
            b.production_started_tick = qty
            self.realc.production_started += qty
            self.total_production_started += qty
            if recipe.lead_ticks <= 0:
                done = min(max(0.0, b.max_inv - b.inv), qty)
                b.inv += done
                b.production_completed_tick += done
                self.realc.production_completed += done
                self.total_production_completed += done
                b.output_completed_total += done
            else:
                b.wip.append((self.age + recipe.lead_ticks, qty))
            self.dayc.produced += qty
            idle = max(0.0, active_capacity - qty)
            self.dayc.idle += idle
            self.ecology = max(0.0, self.ecology - qty * b.eco - active_capacity * self.cfg.maintenance_eco_per_rate)

    # ---- Extension hooks (no-ops in V8.6.x; overridden by the V8.7 community-capital layer) ----
    def _production_money_limit(self, b: Any, recipe: Recipe, qty: float) -> float:
        return qty

    def _on_production(self, b: Any, recipe: Recipe, qty: float) -> None:
        return None

    def _luxury_price(self, b: Any) -> float:
        return 4.0

    def _luxury_buy_prob(self, a: Any) -> float:
        return 0.05 * a.traits.discretionary

    def _on_luxury_sale(self, a: Any, b: Any, price: float) -> None:
        return None

    def _expansion_money_limit(self, b: Any = None) -> float:
        return math.inf

    def _on_expansion(self, b: Any, cost: float) -> None:
        return None

    def _on_day_end(self) -> None:
        return None

    def _walk_when_no_transit(self, a: Any) -> bool:
        return False

    def _recipe(self, b: Any) -> Recipe:
        return RECIPES[b.id]

    def _essential_affordable(self, a: Any, b: Any, transit_ephemeral: bool) -> bool:
        return True

    def _essential_pay(self, a: Any, b: Any) -> bool:
        """Return True if the purchase was paid in money (market sector); False = needs-credit path."""
        return False

    def _luxury_eco_pressure(self, eco_p: float) -> float:
        return eco_p

    def _choose_service(self, a: Any, need: str, state: str) -> tuple[str, str]:
        return need, state

    def _arrival_key(self, a: Any, need: str) -> str:
        return need

    def _need_growth_mult(self, a: Any, need: str) -> float:
        return 1.0

    def _on_need_satisfied(self, a: Any, need: str, key: str) -> None:
        return None

    def _can_order(self, a: Any, key: str) -> bool:
        bu = getattr(a, "balk_until", None)
        if bu and self.age < bu.get(key, -1):
            return False
        d = getattr(a, "deferred", None)
        return not d or key not in d or self.age >= d[key][0]

    def _place_order(self, a: Any, key: str, state: str) -> None:
        if getattr(a, "pending_service", None):
            return
        b = self.biz[key]
        d = getattr(a, "deferred", None)
        if d and key in d:
            # Retry of an order that is still open: same order, original start time.
            _, origin = d.pop(key)
            getattr(a, "defer_unaffordable", {}).pop(key, None)
            a.pending_service = key
            a.order_started_age = origin
            a.order_backordered = False
            a.backorder_ticks = 0
            a.state = state
            a.target = (b.x, b.y)
            return
        a.pending_service = key
        a.order_started_age = self.age
        a.order_backordered = False
        a.backorder_ticks = 0
        a.state = state
        a.target = (b.x, b.y)
        b.backlog += 1.0
        b.orders_tick += 1.0
        self.realc.orders_created += 1.0
        self.total_orders_created += 1.0
        if b.essential:
            self.realc.essential_orders_created += 1.0

    def _defer_order(self, a: Any) -> None:
        key = a.pending_service
        b = self.biz[key]
        if not b.essential:
            # Non-essential: the agent balks. The order is cancelled (backlog
            # reduced, nothing left for the planner to chase) and the agent will
            # not re-order this service until the retry delay passes.
            self._cancel_order(a)
            a.balk_until[key] = self.age + max(1, self.real.defer_retry_ticks)
            if key == "MAKER":
                a.maker_cooldown = max(a.maker_cooldown, 12)
            a.state = "WANDERING"
            a.target = None
            self.realc.order_balks += 1.0
            return
        if getattr(a, "order_backordered", False):
            b.backorders = max(0.0, b.backorders - 1.0)
        if getattr(a, "unaffordable", False):
            if not hasattr(a, "defer_unaffordable"):
                a.defer_unaffordable = {}
            a.defer_unaffordable[key] = True
            a.unaffordable = False
        # backlog is NOT reduced: the essential order is still open.
        a.deferred[key] = (self.age + max(1, self.real.defer_retry_ticks), a.order_started_age)
        a.pending_service = None
        a.order_started_age = None
        a.order_backordered = False
        a.backorder_ticks = 0
        a.state = "WANDERING"
        a.target = None
        self.realc.order_deferrals += 1.0

    def _cancel_order(self, a: Any) -> None:
        key = getattr(a, "pending_service", None)
        if key and key in self.biz:
            b = self.biz[key]
            b.backlog = max(0.0, b.backlog - 1.0)
            if getattr(a, "order_backordered", False):
                b.backorders = max(0.0, b.backorders - 1.0)
        a.pending_service = None
        a.order_started_age = None
        a.order_backordered = False

    def _fulfill_pending(self, a: Any, key: str) -> None:
        if getattr(a, "unaffordable", False):
            a.unaffordable = False
        if getattr(a, "pending_service", None) == key:
            b = self.biz[key]
            b.backlog = max(0.0, b.backlog - 1.0)
            if getattr(a, "order_backordered", False):
                b.backorders = max(0.0, b.backorders - 1.0)
            b.fulfilled_tick += 1.0
            self.realc.orders_fulfilled += 1.0
            self.total_orders_fulfilled += 1.0
            if b.essential:
                self.realc.essential_orders_fulfilled += 1.0
            if a.order_started_age is not None:
                wait = max(0.0, self.age - a.order_started_age)
                self.completed_wait_log.append((self.day, wait))
                self.realc.completed_wait_hours += wait
                self.total_completed_wait_hours += wait
            a.pending_service = None
            a.order_started_age = None
            a.order_backordered = False

    def _trans_real(self, a: Any, key: str, *, transit_ephemeral: bool = False) -> bool:
        b = self.biz[key]
        if key == "PARK":
            return True
        if transit_ephemeral:
            # Transit is consumed as a just-in-time mobility service while another
            # order may already be pending. Track it separately so repeated retries
            # during a transit stockout do not corrupt household-order fill rates.
            b.orders_tick += 1.0
            self.realc.transit_requests += 1.0
        if not b.essential and a.wealth < self._luxury_price(b):
            return False
        if b.essential and not self._essential_affordable(a, b, transit_ephemeral):
            return False
        if b.inv < 1:
            b.unmet_tick += 1
            self.dayc.stockouts += 1
            if not transit_ephemeral and getattr(a, "pending_service", None) == key and not getattr(a, "order_backordered", False):
                b.backorders += 1.0
                a.order_backordered = True
            if b.essential:
                self.dayc.unmet += 1
                a.unmet_hours = getattr(a, "unmet_hours", 0.0) + 1.0
                a.morale = max(0.0, a.morale - 1.5)
            return False
        b.inv -= 1
        b.demand_tick += 1
        b.output_fulfilled_total += 1.0
        if transit_ephemeral:
            b.fulfilled_tick += 1.0
            self.realc.transit_fulfilled += 1.0
        else:
            self._fulfill_pending(a, key)
        if b.essential and self._essential_pay(a, b):
            pass
        elif b.essential:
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
            price = self._luxury_price(b)
            a.wealth -= price
            self._on_luxury_sale(a, b, price)
            if key == "MAKER":
                self.dayc.maker_transactions += 1
                self.dayc.maker_spending += price
        fp = v85.FOOT.get(key, 0.0)
        a.eco_debt += fp
        self.ecology = max(0.0, self.ecology - fp * 0.008)
        return True

    def _update_order_signals(self) -> None:
        alpha = clamp(self.real.order_ema_alpha, 0.001, 1.0)
        for b in self.biz.values():
            if b.id == "PARK" or b.base <= 0:
                continue
            b.orders_ema = (1 - alpha) * b.orders_ema + alpha * b.orders_tick
            # Feed the V8 governor from physical orders plus backlog instead of
            # sales/stockout attempts. Keep b.ema as the common control signal.
            b.ema = b.orders_ema + self.real.backlog_capacity_weight * b.backorders
            b.unmet_ema = (1 - self.pg.unmet_alpha) * b.unmet_ema + self.pg.unmet_alpha * b.unmet_tick

    def _capacity_control_real(self) -> None:
        if not self.pg.enabled or self.age % self.pg.interval != 0:
            return
        eco_p, res_p, welfare_p, _ = self._pressures()
        if self.cfg.control_mode == "governors" and self.rg.enabled:
            self.build_budget_remaining = max(
                self.rg.build_budget_stressed,
                self.rg.build_budget_healthy - (self.rg.build_budget_healthy - self.rg.build_budget_stressed) * res_p,
            )
        else:
            self.build_budget_remaining = self.resources

        order = sorted([b for b in self.biz.values() if b.id != "PARK"], key=lambda b: (not b.essential, -b.backorders, -b.unmet_ema))
        for b in order:
            stock_ratio = b.inv / b.max_inv
            demand_scale = max(0.0, b.ema) * self.pg.reserve / max(1e-9, b.base)
            stock_pressure = max(0.0, self.pg.target_stock - stock_ratio) * 0.8
            backlog_pressure = min(1.5, b.backorders / max(1.0, b.base * self.cfg.ticks_per_day) * 2.0)
            shortage_pressure = min(1.5, b.unmet_ema * 0.35)
            desired = clamp(demand_scale + stock_pressure + backlog_pressure + shortage_pressure, self.pg.min_scale, self.pg.max_scale)
            if b.backorders > 0 or b.unmet_ema > 0.02:
                desired = max(desired, b.scale + 0.12)
            if self.age < self.pg.warmup and desired < b.scale:
                desired = b.scale

            if self.cfg.control_mode == "governors":
                reserve_cut = clamp(1 - self.eg.reserve_cut_max * eco_p - self.rg.reserve_cut_max * res_p, 0.45, 1.0)
                if b.essential:
                    if b.backorders <= 0 and b.unmet_ema <= 0.02:
                        desired = max(self.pg.min_scale, desired * reserve_cut)
                else:
                    desired = max(self.pg.min_scale, desired * reserve_cut * clamp(1 - self.eg.discretionary_cut_max * self._luxury_eco_pressure(eco_p) - self.wg.discretionary_cut_max * welfare_p, 0.2, 1.0))
                self.dayc.prod_interventions += 1

            desired = clamp(desired, self.pg.min_scale, self.pg.max_scale)
            b.desired = desired
            delta = 0.0
            needs = desired > b.scale + self.pg.deadband and (stock_ratio < 0.65 or b.backorders > 0 or b.unmet_ema > 0.02 or demand_scale > b.scale * 0.85)
            contract = self.age >= self.pg.warmup and stock_ratio > 0.85 and b.backorders <= 0 and b.unmet_ema < 0.01 and desired < b.scale - self.pg.deadband
            if needs:
                delta = min(self.pg.exp_step, desired - b.scale)
            elif contract:
                delta = -min(self.pg.con_step, b.scale - desired)
            if self.cfg.control_mode == "production" and self.ecology < 35 and delta > 0 and b.unmet_ema <= 0.02 and b.backorders <= 0:
                delta *= 0.25
            if self.cfg.control_mode == "governors" and delta > 0 and eco_p > 0.65 and b.unmet_ema <= 0.02 and b.backorders <= 0:
                delta *= max(0.15, 1 - eco_p)

            if delta > 0:
                proposed = clamp(b.scale + delta, self.pg.min_scale, self.pg.max_scale)
                build = max(0.0, proposed - b.installed)
                req = b.base * build * self.cfg.expansion_resource_cost_per_rate
                bank_available = self.resources
                policy_available = min(self.build_budget_remaining, self._expansion_money_limit(b))
                physically_affordable = min(req, bank_available)
                allowed = min(physically_affordable, policy_available)
                bank_blocked = max(0.0, req - bank_available)
                governor_deferred = max(0.0, physically_affordable - policy_available)
                if bank_blocked > 0:
                    self.dayc.bank_blocked_expansion += bank_blocked; self.bank_blocked_total += bank_blocked
                if governor_deferred > 0:
                    self.dayc.governor_deferred_expansion += governor_deferred; self.governor_deferred_total += governor_deferred
                if req > allowed and build > 0:
                    affordable = allowed / (b.base * self.cfg.expansion_resource_cost_per_rate)
                    proposed = min(proposed, b.installed + affordable)
                delta = proposed - b.scale
                actual_build = max(0.0, proposed - b.installed)
                cost = b.base * actual_build * self.cfg.expansion_resource_cost_per_rate
                if cost > 0:
                    self.resources = max(0.0, self.resources - cost)
                    self.build_budget_remaining = max(0.0, self.build_budget_remaining - cost)
                    self.spent += cost; b.spent += cost; self.dayc.expansion += cost
                    self._on_expansion(b, cost)
                    self.ecology = max(0.0, self.ecology - cost * self.cfg.expansion_eco_per_resource)
                    b.installed = max(b.installed, proposed)
            if abs(delta) > 1e-12:
                b.scale = clamp(min(b.installed, b.scale + delta), self.pg.min_scale, self.pg.max_scale)
                self.dayc.changes += 1

    def _record_sector_day(self) -> None:
        for b in self.biz.values():
            if b.id == "PARK":
                continue
            self.sector_daily.append({
                "day": self.day,
                "sector": b.id,
                "inventory": b.inv,
                "backlog": b.backlog,
                "backorders": b.backorders,
                "orders_ema": b.orders_ema,
                "active_scale": b.scale,
                "installed_scale": b.installed,
                "production_started_tick": b.production_started_tick,
                "production_completed_tick": b.production_completed_tick,
                "input_limited_tick": b.input_limited_tick,
                "capacity_limited_tick": b.capacity_limited_tick,
                "spoilage_tick": b.spoilage_tick,
                "wip": sum(q for _, q in b.wip),
            })

    def _record_day_real(self, pressures: tuple[float, float, float, float], primary: float, recycle: float, restoration: float) -> None:
        super()._record_day(pressures, primary, recycle, restoration)
        row = self.hist[-1]
        backlog = sum(getattr(b, "backlog", 0.0) for b in self.biz.values() if b.id != "PARK")
        essential_backlog = sum(getattr(b, "backlog", 0.0) for b in self.biz.values() if b.id != "PARK" and b.essential)
        backorders = sum(getattr(b, "backorders", 0.0) for b in self.biz.values() if b.id != "PARK")
        essential_backorders = sum(getattr(b, "backorders", 0.0) for b in self.biz.values() if b.id != "PARK" and b.essential)
        fill_rate = self.realc.orders_fulfilled / max(1.0, self.realc.orders_created)
        essential_fill = self.realc.essential_orders_fulfilled / max(1.0, self.realc.essential_orders_created)
        avg_wait = self.realc.completed_wait_hours / max(1.0, self.realc.orders_fulfilled)
        row.update({
            "population_mode": self.real.population_mode,
            "orders_created": self.realc.orders_created,
            "orders_fulfilled": self.realc.orders_fulfilled,
            "essential_orders_created": self.realc.essential_orders_created,
            "essential_orders_fulfilled": self.realc.essential_orders_fulfilled,
            "fill_rate": fill_rate,
            "essential_fill_rate": essential_fill,
            "backlog_end": backlog,
            "essential_backlog_end": essential_backlog,
            "backorders_end": backorders,
            "essential_backorders_end": essential_backorders,
            "avg_completed_wait_hours": avg_wait,
            "outstanding_wait_hours": self.realc.outstanding_wait_hours,
            "production_started": self.realc.production_started,
            "production_completed": self.realc.production_completed,
            "spoilage": self.realc.spoilage,
            "labor_available": self.realc.labor_available,
            "labor_used": self.realc.labor_used,
            "labor_utilization": self.realc.labor_used / max(1e-9, self.realc.labor_available),
            "energy_stock": self.input_stocks["energy"],
            "food_feedstock_stock": self.input_stocks["food_feedstock"],
            "bulk_material_stock": self.input_stocks["bulk_material"],
            "medical_supply_stock": self.input_stocks["medical_supply"],
            "energy_inflow": self.realc.energy_inflow,
            "energy_used": self.realc.energy_used,
            "food_feedstock_inflow": self.realc.food_feedstock_inflow,
            "food_feedstock_used": self.realc.food_feedstock_used,
            "bulk_material_inflow": self.realc.bulk_material_inflow,
            "bulk_material_used": self.realc.bulk_material_used,
            "medical_supply_inflow": self.realc.medical_supply_inflow,
            "medical_supply_used": self.realc.medical_supply_used,
            "capacity_limited_units": self.realc.capacity_limited_units,
            "labor_limited_units": self.realc.labor_limited_units,
            "energy_limited_units": self.realc.energy_limited_units,
            "food_feedstock_limited_units": self.realc.food_feedstock_limited_units,
            "bulk_material_limited_units": self.realc.bulk_material_limited_units,
            "medical_supply_limited_units": self.realc.medical_supply_limited_units,
            "transit_requests": self.realc.transit_requests,
            "transit_fulfilled": self.realc.transit_fulfilled,
            "transit_fill_rate": self.realc.transit_fulfilled / max(1.0, self.realc.transit_requests),
            "order_deferrals": self.realc.order_deferrals,
            "order_balks": self.realc.order_balks,
            "peak_essential_waiting": self.realc.peak_essential_waiting,
            "deferred_need_hours": self.realc.deferred_need_hours,
        })
        self._record_sector_day()

    def _day_rollover_real(self, pressures: tuple[float, float, float, float], primary: float, recycle: float, restoration: float) -> None:
        self._finance_day()
        self._on_day_end()
        self._record_day_real(pressures, primary, recycle, restoration)
        self.day += 1
        self.hour = 0
        self.dayc = v85.DayCounters()
        self.realc = RealDayCounters()
        for a in self.ag:
            new_daily = self.cfg.baseline_daily
            repay = min(self.cfg.baseline_debt_repayment_per_day, new_daily, a.debt)
            new_daily -= repay; a.debt -= repay
            self.dayc.debt_repaid += repay; self.debt_repaid_total += repay
            a.daily = new_daily
            a.tips = self.cfg.social_tips_per_day
            a.received_tips_today = 0
            a.tipped_today.clear()

    def tick(self) -> None:
        self.hour += 1
        self.age += 1
        self.prev_ecology = self.ecology
        for b in self.biz.values():
            b.demand_tick = 0; b.unmet_tick = 0
            if b.id != "PARK":
                b.orders_tick = 0.0; b.fulfilled_tick = 0.0
                b.production_started_tick = 0.0; b.production_completed_tick = 0.0
                b.input_limited_tick = 0.0; b.capacity_limited_tick = 0.0; b.spoilage_tick = 0.0

        production_mult, primary_mult, recycling_eff, restoration_cap, service_output = self._scenario_state()
        real_state = self._real_scenario_state()
        self._material_cycle(primary_mult, recycling_eff)
        self._replenish_inputs(real_state)

        pressures_pre = self._pressures()
        if self.hour >= self.cfg.ticks_per_day:
            self._day_rollover_real(pressures_pre, primary_mult, recycling_eff, restoration_cap)

        eco_p, res_p, welfare_p, ineq_p = self._pressures()
        if self.cfg.control_mode == "governors":
            if eco_p > 0.05: self.dayc.eco_interventions += 1
            if res_p > 0.05: self.dayc.resource_interventions += 1
            if welfare_p > 0.05 or ineq_p > 0.05: self.dayc.welfare_interventions += 1

        self.ecology = min(100.0, self.ecology + self.cfg.natural_eco_regen * restoration_cap)
        self._physical_production(production_mult, service_output, real_state["labor"])

        if self.ecology < 50: self.dayc.eco_below50 += 1
        if self.ecology < 35: self.dayc.eco_below35 += 1

        park_trigger = self.eg.park_trigger_normal
        restore = self.cfg.park_restore * restoration_cap
        if self.cfg.control_mode == "governors" and self.eg.enabled:
            park_trigger = self.eg.park_trigger_normal - (self.eg.park_trigger_normal - self.eg.park_trigger_stress) * eco_p
            restore *= 1 + self.eg.restoration_gain * eco_p
        commons_restore_remaining = self.cfg.commons_restore_cap * restoration_cap

        for a in self.ag:
            a.hunger += 4 * a.traits.hunger * self._need_growth_mult(a, "FOOD")
            a.boredom += 3 * a.traits.boredom * self._need_growth_mult(a, "FUN")
            a.wear += 1 * a.traits.wear * self._need_growth_mult(a, "CLOTHES")
            a.maker_cooldown = max(0, a.maker_cooldown - 1)
            if getattr(a, "pending_service", None):
                self.realc.outstanding_wait_hours += 1.0
            if getattr(a, "deferred", None):
                for dk in a.deferred:
                    self.realc.outstanding_wait_hours += 1.0
                    db = self.biz[dk]
                    if db.essential:
                        if not getattr(a, "defer_unaffordable", {}).get(dk):
                            db.unmet_tick += 1
                        self.dayc.unmet += 1
                        a.unmet_hours = getattr(a, "unmet_hours", 0.0) + 1.0
                        self.realc.deferred_need_hours += 1.0
                        a.morale = max(0.0, a.morale - 1.5)
            if a.hunger > 70 or a.boredom > 80 or a.wear > 90 or a.eco_debt > park_trigger:
                a.morale = max(0.0, a.morale - 2)
            else:
                a.morale = min(100.0, a.morale + 0.5)

            if a.state != "SEEK_CLINIC" and getattr(a, "pending_service", None) is None and self.r.random() < 0.005 * a.traits.care_risk * self._need_growth_mult(a, "CLINIC"):
                a.morale = max(0.0, a.morale - 10)
                self._place_order(a, *self._choose_service(a, "CLINIC", "SEEK_CLINIC"))

            if a.state != "SEEK_CLINIC" and getattr(a, "pending_service", None) is None:
                if a.eco_debt > park_trigger:
                    a.state = "SEEK_PARK"; b = self.biz["PARK"]; a.target = (b.x, b.y)
                elif a.hunger > 70 and self._can_order(a, "FOOD"):
                    self._place_order(a, *self._choose_service(a, "FOOD", "SEEK_FOOD"))
                elif a.boredom > 80 and self._can_order(a, "FUN"):
                    self._place_order(a, *self._choose_service(a, "FUN", "SEEK_FUN"))
                elif a.wear > 90 and self._can_order(a, "CLOTHES"):
                    self._place_order(a, *self._choose_service(a, "CLOTHES", "SEEK_CLOTHES"))
                elif a.deferred and "CLINIC" in a.deferred and self._can_order(a, "CLINIC"):
                    self._place_order(a, "CLINIC", "SEEK_CLINIC")
                elif a.state == "WANDERING" and a.maker_cooldown <= 0 and a.wealth >= self._luxury_price(self.biz["MAKER"]) and self._can_order(a, "MAKER") and self.r.random() < self._luxury_buy_prob(a):
                    self._place_order(a, "MAKER", "SEEK_MAKER")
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
                    if not self._trans_real(a, "TRANSIT", transit_ephemeral=True):
                        if not self._walk_when_no_transit(a):
                            break
                        # Walking: one step this tick, no miles, no transit energy.
                        moves = 1
                        a.miles += cost
                    else:
                        a.miles += self.cfg.miles_token
                a.miles -= cost
                a.eco_debt += cost * 0.008
                self.ecology = max(0.0, self.ecology - cost * 0.00008)
                tx, ty = a.target
                if a.x < tx: a.x += 1
                elif a.x > tx: a.x -= 1
                elif a.y < ty: a.y += 1
                elif a.y > ty: a.y -= 1
                moves -= 1

        for a in self.ag:
            if not a.target or (a.x, a.y) != a.target:
                continue
            if a.state == "SEEK_FOOD":
                k = self._arrival_key(a, "FOOD")
                if self._trans_real(a, k):
                    a.hunger = 0; a.state = "WANDERING"; a.target = None; a.morale = min(100.0, a.morale + 10)
                    self._on_need_satisfied(a, "FOOD", k)
            elif a.state == "SEEK_FUN":
                k = self._arrival_key(a, "FUN")
                if self._trans_real(a, k):
                    a.boredom = 0; a.state = "WANDERING"; a.target = None; a.morale = min(100.0, a.morale + 15)
                    self._on_need_satisfied(a, "FUN", k)
            elif a.state == "SEEK_CLOTHES":
                k = self._arrival_key(a, "CLOTHES")
                if self._trans_real(a, k):
                    a.wear = 0; a.state = "WANDERING"; a.target = None; a.morale = min(100.0, a.morale + 10)
                    self._on_need_satisfied(a, "CLOTHES", k)
            elif a.state == "SEEK_CLINIC":
                k = self._arrival_key(a, "CLINIC")
                if self._trans_real(a, k):
                    a.state = "WANDERING"; a.target = None; a.morale = min(100.0, a.morale + 15)
                    self._on_need_satisfied(a, "CLINIC", k)
            elif a.state == "SEEK_PARK":
                a.eco_debt = max(0.0, a.eco_debt - self.cfg.park_debt_reduce)
                actual = min(restore, commons_restore_remaining)
                commons_restore_remaining = max(0.0, commons_restore_remaining - actual)
                self.ecology = min(100.0, self.ecology + actual)
                a.state = "WANDERING"; a.target = None; a.morale = min(100.0, a.morale + 10)
            elif a.state == "SEEK_MAKER":
                if a.wealth < self._luxury_price(self.biz["MAKER"]):
                    self._cancel_order(a); a.state = "WANDERING"; a.target = None; a.maker_cooldown = 12
                elif self._trans_real(a, "MAKER"):
                    a.state = "WANDERING"; a.target = None; a.maker_cooldown = 18; a.morale = min(100.0, a.morale + 5)

        patience = self.real.queue_patience_ticks
        if patience > 0:
            for a in self.ag:
                if a.pending_service and (a.order_backordered or getattr(a, "unaffordable", False)) and a.target and (a.x, a.y) == a.target:
                    a.backorder_ticks += 1
                    if a.backorder_ticks >= patience:
                        self._defer_order(a)

        waiting = 0.0
        for a in self.ag:
            if a.pending_service and a.order_backordered and self.biz[a.pending_service].essential:
                waiting += 1.0
            if getattr(a, "deferred", None):
                waiting += sum(1.0 for dk in a.deferred if self.biz[dk].essential)
        if waiting > self.realc.peak_essential_waiting:
            self.realc.peak_essential_waiting = waiting

        self._social_allocation(ineq_p)
        self._update_order_signals()
        self._capacity_control_real()

    def run(self, days: int) -> "RealEconomySim":
        for _ in range(days * self.cfg.ticks_per_day):
            self.tick()
        production_mult, primary, recycle, restoration, _ = self._scenario_state()
        _ = production_mult
        if self.hour > 0 and (not self.hist or self.hist[-1]["day"] != self.day):
            self._record_day_real(self._pressures(), primary, recycle, restoration)
        return self


def dataclass_from_dict(cls, data: dict[str, Any]):
    allowed = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in data.items() if k in allowed})


def default_manifest() -> dict[str, Any]:
    m = v85.default_manifest()
    m["model_version"] = MODEL_VERSION
    m["experiment"]["name"] = "real-economy-baseline"
    m["config"]["heterogeneity"] = 0.0
    m["real_economy"] = asdict(RealEconomyConfig())
    m["notes"] = "V8.6 closes physical demand/order/input/labor/production loops. Coefficients are synthetic and explicitly versioned."
    return m


def load_manifest(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def make_sim_from_manifest(manifest: dict[str, Any], seed: int):
    real = dataclass_from_dict(RealEconomyConfig, manifest.get("real_economy", {}))
    if not real.enabled:
        return v85.make_sim_from_manifest(manifest, seed)
    cfg = v85.dataclass_from_dict(v85.ModelConfig, manifest.get("config", {}))
    gov = manifest.get("governors", {})
    pg = v85.dataclass_from_dict(v85.ProductionGovernor, gov.get("production", {}))
    eg = v85.dataclass_from_dict(v85.EcologyGovernor, gov.get("ecology", {}))
    rg = v85.dataclass_from_dict(v85.ResourceGovernor, gov.get("resource", {}))
    wg = v85.dataclass_from_dict(v85.WelfareGovernor, gov.get("welfare", {}))
    finance = v85.dataclass_from_dict(v85.FinanceConfig, manifest.get("finance", {}))
    scenarios = [v85.scenario_from_dict(x) for x in manifest.get("scenarios", [])]
    return RealEconomySim(cfg, seed=seed, scenarios=scenarios, production_governor=pg, ecology_governor=eg, resource_governor=rg, welfare_governor=wg, finance_config=finance, real_config=real)


def _binding_constraint(hist: list[dict[str, Any]]) -> str:
    keys = {
        "capacity": "capacity_limited_units",
        "labor": "labor_limited_units",
        "energy": "energy_limited_units",
        "food_feedstock": "food_feedstock_limited_units",
        "bulk_material": "bulk_material_limited_units",
        "medical_supply": "medical_supply_limited_units",
    }
    totals = {name: sum(float(r.get(key, 0.0)) for r in hist) for name, key in keys.items()}
    return max(totals, key=totals.get) if any(v > 1e-9 for v in totals.values()) else "none"


def _percentile(vals: list[float], q: float) -> float:
    if not vals:
        return math.nan
    v = sorted(vals)
    k = (len(v) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def _worst_stretch(sim, hist: list[dict[str, Any]], burn_days: int) -> dict[str, Any]:
    """Worst-stretch diagnostics over the post-burn window.

    Run averages (fill rate, mean wait, unmet per capita-day) dilute short
    crises across the whole run.  These fields report the bad part directly.
    """
    pop = max(1.0, float(sim.cfg.population))
    thr = sim.real.bad_day_unmet_pc
    days = [int(x["day"]) for x in hist]
    upc = [float(x.get("unmet", 0.0)) / pop for x in hist]
    bad = [u >= thr for u in upc]
    streak = best = 0
    for b in bad:
        streak = streak + 1 if b else 0
        best = max(best, streak)
    start_day = days[0] if days else 0
    waits = [w for d, w in sim.completed_wait_log if d >= start_day]
    peak_wait = max((float(x.get("peak_essential_waiting", 0.0)) for x in hist), default=0.0)

    # Recovery after the last scenario window that ends inside the recorded run.
    ends = [sc.start_day + sc.duration_days for sc in sim.scenarios if getattr(sc, "duration_days", 0) > 0]
    ends = [e for e in ends if days and days[0] <= e <= days[-1]]
    shock_in_burn = any(sc.start_day + sc.duration_days <= start_day for sc in sim.scenarios)
    recovery_days: float = math.nan
    recovered: Any = ""
    if ends:
        end = max(ends)
        need = max(1, sim.real.recovery_clear_days)
        recovered = False
        run = 0
        for d, b in zip(days, bad):
            if d < end:
                continue
            run = 0 if b else run + 1
            if run >= need:
                recovery_days = float(d - need + 1 - end)
                recovered = True
                break
    return {
        "stress_window_start_day": start_day,
        "worst_day_unmet_pc": max(upc, default=0.0),
        "bad_days": int(sum(bad)),
        "longest_bad_streak_days": best,
        "peak_essential_waiting_pc": peak_wait / pop,
        "p95_completed_wait_hours": _percentile(waits, 0.95),
        "max_completed_wait_hours": max(waits, default=math.nan),
        "recovery_days_after_last_shock": recovery_days,
        "recovered_after_last_shock": recovered,
        "shock_inside_burn_window": shock_in_burn,
    }


def summarize(sim, burn_days: int = 15, tail_days: int = 60) -> dict[str, Any]:
    if not isinstance(sim, RealEconomySim):
        row = v85.summarize(sim, burn_days=burn_days, tail_days=tail_days)
        row.update({
            "real_economy_enabled": False,
            "population_mode": "legacy",
            "fill_rate": math.nan,
            "essential_fill_rate": math.nan,
            "backlog_end": math.nan,
            "essential_backlog_end": math.nan,
            "avg_completed_wait_hours": math.nan,
            "binding_constraint": "legacy",
        })
        return row

    base = v85.summarize(sim, burn_days=burn_days, tail_days=tail_days)
    hist = sim.hist[burn_days:] if len(sim.hist) > burn_days else sim.hist
    tail = hist[-min(tail_days, len(hist)):]
    orders = sum(float(x.get("orders_created", 0.0)) for x in hist)
    fulfilled = sum(float(x.get("orders_fulfilled", 0.0)) for x in hist)
    eorders = sum(float(x.get("essential_orders_created", 0.0)) for x in hist)
    efulfilled = sum(float(x.get("essential_orders_fulfilled", 0.0)) for x in hist)
    completed_wait = sum(float(x.get("avg_completed_wait_hours", 0.0)) * float(x.get("orders_fulfilled", 0.0)) for x in hist)
    backlog_end = float(hist[-1].get("backlog_end", 0.0))
    ebacklog_end = float(hist[-1].get("essential_backlog_end", 0.0))
    backorders_end = float(hist[-1].get("backorders_end", 0.0))
    ebackorders_end = float(hist[-1].get("essential_backorders_end", 0.0))
    base.update({
        "real_economy_enabled": True,
        "population_mode": sim.real.population_mode,
        "fill_rate": min(1.0, fulfilled / max(1.0, orders)),
        "essential_fill_rate": min(1.0, efulfilled / max(1.0, eorders)),
        "orders_per_capita_day": orders / max(1.0, sim.cfg.population * len(hist)),
        "backlog_end": backlog_end,
        "essential_backlog_end": ebacklog_end,
        "backlog_per_capita_end": backlog_end / max(1.0, sim.cfg.population),
        "backorders_end": backorders_end,
        "essential_backorders_end": ebackorders_end,
        "backorders_per_capita_end": backorders_end / max(1.0, sim.cfg.population),
        "avg_completed_wait_hours": completed_wait / max(1.0, fulfilled),
        "labor_utilization": statistics.mean(float(x.get("labor_utilization", 0.0)) for x in hist),
        "energy_stock_end": float(hist[-1].get("energy_stock", 0.0)),
        "food_feedstock_stock_end": float(hist[-1].get("food_feedstock_stock", 0.0)),
        "bulk_material_stock_end": float(hist[-1].get("bulk_material_stock", 0.0)),
        "medical_supply_stock_end": float(hist[-1].get("medical_supply_stock", 0.0)),
        "energy_stock_slope_tail": v85.linear_slope(tail, "energy_stock"),
        "food_feedstock_slope_tail": v85.linear_slope(tail, "food_feedstock_stock"),
        "bulk_material_slope_tail": v85.linear_slope(tail, "bulk_material_stock"),
        "medical_supply_slope_tail": v85.linear_slope(tail, "medical_supply_stock"),
        "spoilage_per_day": sum(float(x.get("spoilage", 0.0)) for x in hist) / max(1, len(hist)),
        "production_started_per_day": sum(float(x.get("production_started", 0.0)) for x in hist) / max(1, len(hist)),
        "production_completed_per_day": sum(float(x.get("production_completed", 0.0)) for x in hist) / max(1, len(hist)),
        "binding_constraint": _binding_constraint(hist),
    })

    base.update(_worst_stretch(sim, hist, burn_days))

    # Physical input-stock conservation checks.
    residuals = {}
    for k in sim.input_stocks:
        residuals[k] = sim.input_initial[k] + sim.input_inflow_total[k] - sim.input_used_total[k] - sim.input_stocks[k]
    base["input_accounting_max_abs_residual"] = max(abs(v) for v in residuals.values()) if residuals else 0.0
    base["input_accounting_residuals"] = json.dumps(residuals, sort_keys=True)
    output_residuals = {}
    for b in sim.biz.values():
        if b.id == "PARK":
            continue
        output_residuals[b.id] = b.output_initial + b.output_completed_total - b.output_fulfilled_total - b.output_spoiled_total - b.inv
    base["output_accounting_max_abs_residual"] = max(abs(v) for v in output_residuals.values()) if output_residuals else 0.0
    base["output_accounting_residuals"] = json.dumps(output_residuals, sort_keys=True)

    # Diagnostic regime refinement: if access is not yet failed but persistent
    # physical backlog is large, expose that as a separate constrained state.
    if (
        base.get("regime") in {"SUSTAINABLE", "DEGRADED_STABLE"}
        and base["essential_fill_rate"] < 0.995
        and backorders_end / max(1.0, sim.cfg.population) >= sim.real.backlog_failure_per_capita
    ):
        base["regime"] = "SUPPLY_CHAIN_CONSTRAINED"
    return base


def mean_numeric(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return v85.mean_numeric(rows)


def run_manifest(manifest: dict[str, Any]):
    exp = manifest.get("experiment", {})
    days = int(exp.get("days", 180))
    burn = int(exp.get("burn_days", 60))
    tail = int(exp.get("tail_days", 60))
    seeds = [int(s) for s in exp.get("seeds", [1, 2, 3])]
    raw: list[dict[str, Any]] = []
    daily: list[dict[str, Any]] = []
    sector_daily: list[dict[str, Any]] = []
    for seed in seeds:
        sim = make_sim_from_manifest(manifest, seed).run(days)
        row = summarize(sim, burn_days=burn, tail_days=tail)
        row["experiment"] = exp.get("name", "manifest-run")
        raw.append(row)
        for d in sim.hist:
            daily.append({"experiment": exp.get("name", "manifest-run"), "seed": seed, **d})
        if isinstance(sim, RealEconomySim):
            for d in sim.sector_daily:
                sector_daily.append({"experiment": exp.get("name", "manifest-run"), "seed": seed, **d})
    agg = mean_numeric(raw)
    agg["seeds"] = len(seeds)
    agg["experiment"] = exp.get("name", "manifest-run")
    return raw, [agg], daily, sector_daily


def manifest_for_case(name: str, cfg_updates: dict[str, Any] | None = None, real_updates: dict[str, Any] | None = None,
                      scenarios: list[dict[str, Any]] | None = None, *, finance_updates: dict[str, Any] | None = None,
                      days=120, seeds=(1, 2, 3)) -> dict[str, Any]:
    m = default_manifest()
    m["experiment"].update({"name": name, "days": days, "burn_days": max(15, days // 3), "tail_days": min(60, max(20, days // 3)), "seeds": list(seeds)})
    if cfg_updates: m["config"].update(cfg_updates)
    if real_updates: m["real_economy"].update(real_updates)
    if finance_updates: m["finance"].update(finance_updates)
    m["scenarios"] = scenarios or []
    return m


def run_suite(kind: str):
    quick = kind == "quick"
    seeds = (1, 2) if quick else (1, 2, 3, 4, 5)
    days = 90 if quick else 240
    cases = []

    for mode in ["homogeneous", "continuous", "synthetic_mix"]:
        cases.append(manifest_for_case(f"population-structure-{mode}", {"population": 100, "control_mode": "governors"}, {"population_mode": mode}, days=days, seeds=seeds))

    for pop in ([60, 100, 150] if quick else [60, 100, 125, 150]):
        cases.append(manifest_for_case(f"population-{pop}", {"population": pop, "control_mode": "governors"}, {"population_mode": "synthetic_mix"}, days=days, seeds=seeds))

    shock_day = 35 if quick else 90
    shock_len = 14 if quick else 30
    cases.extend([
        manifest_for_case("shock-labor-50pct", {"population": 100}, None,
                          [{"kind": "labor_availability", "start_day": shock_day, "duration_days": shock_len, "severity": 0.50, "label": "50% labor availability"}], days=days, seeds=seeds),
        manifest_for_case("shock-energy-50pct", {"population": 100}, None,
                          [{"kind": "energy_supply", "start_day": shock_day, "duration_days": shock_len, "severity": 0.50, "label": "50% energy supply"}], days=days, seeds=seeds),
        manifest_for_case("shock-food-input-cutoff", {"population": 100}, None,
                          [{"kind": "food_feedstock", "start_day": shock_day, "duration_days": shock_len, "severity": 0.0, "label": "food feedstock cutoff"}], days=days, seeds=seeds),
        manifest_for_case("shock-medical-input-25pct", {"population": 100}, None,
                          [{"kind": "medical_supply", "start_day": shock_day, "duration_days": shock_len, "severity": 0.25, "label": "75% medical supply loss"}], days=days, seeds=seeds),
    ])

    for finance_mode in ["off", "retained", "recycling", "conversion"]:
        cases.append(manifest_for_case(f"finance-{finance_mode}-real", {"population": 100}, {"population_mode": "synthetic_mix"}, finance_updates={"mode": finance_mode}, days=days, seeds=seeds))

    all_raw: list[dict[str, Any]] = []
    all_agg: list[dict[str, Any]] = []
    all_daily: list[dict[str, Any]] = []
    all_sector: list[dict[str, Any]] = []
    for m in cases:
        raw, agg, daily, sector = run_manifest(m)
        all_raw.extend(raw); all_agg.extend(agg)
        if not quick:
            all_daily.extend(daily); all_sector.extend(sector)
    return all_raw, all_agg, all_daily, all_sector


def write_csv(path: str | Path, rows: list[dict[str, Any]]) -> None:
    v85.write_csv(path, rows)


def main() -> None:
    ap = argparse.ArgumentParser(description="EconSim V8.6 Real Economy Lab")
    ap.add_argument("--manifest", help="Run a JSON experiment manifest")
    ap.add_argument("--write-default-manifest", help="Write an example V8.6 manifest and exit")
    ap.add_argument("--suite", choices=["quick", "validation"], help="Run built-in physical-economy stress suite")
    ap.add_argument("--out", default="./EconSimV8_6_aggregate.csv")
    ap.add_argument("--raw-out", default="./EconSimV8_6_raw.csv")
    ap.add_argument("--daily-out", default="./EconSimV8_6_daily.csv")
    ap.add_argument("--sector-out", default="./EconSimV8_6_sector_daily.csv")
    ap.add_argument("--manifest-copy", default="./EconSimV8_6_manifest_used.json")
    args = ap.parse_args()

    if args.write_default_manifest:
        Path(args.write_default_manifest).write_text(json.dumps(default_manifest(), indent=2), encoding="utf-8")
        print(args.write_default_manifest)
        return

    if args.manifest:
        manifest = load_manifest(args.manifest)
        raw, agg, daily, sector = run_manifest(manifest)
        Path(args.manifest_copy).write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    else:
        raw, agg, daily, sector = run_suite(args.suite or "quick")
        Path(args.manifest_copy).write_text(json.dumps({"model_version": MODEL_VERSION, "suite": args.suite or "quick"}, indent=2), encoding="utf-8")

    write_csv(args.raw_out, raw); write_csv(args.out, agg)
    if daily: write_csv(args.daily_out, daily)
    if sector: write_csv(args.sector_out, sector)
    print(f"model={MODEL_VERSION} aggregate={args.out} raw={args.raw_out} daily_rows={len(daily)} sector_rows={len(sector)}")
    for row in agg[:12]:
        print(row)


if __name__ == "__main__":
    main()
