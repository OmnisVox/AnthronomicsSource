#!/usr/bin/env python3
"""EconSim V8.9 Contribution Lab.

Adds the missing behavioural question to the V8.8 comparison: if everyone's needs
are guaranteed, do people still choose to contribute, and what reward keeps them
contributing?

Mechanisms (all synthetic, all documented, identical in every system unless noted):

1. Heterogeneous drive.  Each agent draws a fixed drive d ~ lognormal(0, sigma).
2. Daily contribution choice.  Each day an agent chooses what share of their
   capacity to offer as paid work:
       value  = d * reward_per_hour * money_value(wealth) + urgency
       share  = logistic(k * (value - leisure_cost))
   - reward_per_hour is what contributors actually earned per worked hour
     yesterday (wages + workers' profit share), smoothed.
   - money_value(w) = 1 / (1 + w / W0): money matters less the more you have.
   - urgency is positive only when the agent recently could not get an essential
     (unaffordable or out of stock).  In needs-credit systems needs are met, so
     urgency is ~0; in market systems poverty creates it.  This is the main way
     the systems differ in motivation.
3. Community work choice.  From spare hours, an agent chooses community work by
   the same logistic form, valuing any stipend plus recognition (scaled by their
   social trait).
4. Work-sharing.  The hours the economy needs are shared in proportion to hours
   offered, so offering more means working (and earning) more.
5. Employment-linked workers' share (community_dynamic only), "needs first":
   profit first covers the fund's expected daily obligations; contributors then
   receive a bonus of `profit_bonus_per_hour` per hour actually worked (capped at
   `max_worker_share` of a business's distributable profit); any remainder goes to
   the fund.  If nobody works, the workers' share is zero and all profit goes to
   the fund (the explicit no-workers rule).
6. Contribution dividend (community_dynamic only).  The social dividend is paid
   in proportion to contributed hours (paid work + community work) instead of
   equally.  Needs credits remain unconditional for everyone.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import econsim_v8_6_real_economy_harness as v86
import econsim_v8_7_community_capital as v87
import econsim_v8_8_economy_comparison as v88

MODEL_VERSION = "8.9-contribution-lab"


@dataclass
class ContributionConfig:
    enabled: bool = True
    drive_sigma: float = 0.5
    choice_steepness: float = 4.0
    leisure_cost: float = 0.40
    money_value_ref: float = 12.0          # W0: wealth at which money is worth half as much
    urgency_weight: float = 1.0
    urgency_decay: float = 0.7             # per day
    reward_ema: float = 0.3
    initial_reward_per_hour: float = 1.0
    capacity_scale: float = 0.80           # capacity relative to V8.6 hours (choice decides how much is offered)
    recognition_value: float = 0.30        # value of recognition per community-work hour (x social trait)
    community_work_max_share: float = 0.6  # most of spare time anyone gives to community work
    # community_dynamic rules
    profit_bonus_per_hour: float = 0.5
    max_worker_share: float = 0.5          # cap on the workers' share of any business's distributable profit
    contribution_dividend: bool = False
    contribution_dividend_per_capita: float = 0.75


def regime_preset(name: str) -> v88.RegimeConfig:
    if name == "community_dynamic":
        r = v88.regime_preset("community_80")
        r.name = name
        r.tips_funded = False   # replaced by the contribution dividend
        return r
    return v88.regime_preset(name)


REGIMES = ["market_safety_net", "market_safety_net_high", "community_80", "community_dynamic"]


class ContributionSim(v88.ComparisonSim):
    def __init__(self, *args, contribution: ContributionConfig, **kwargs):
        self.contrib = contribution
        super().__init__(*args, **kwargs)
        c = contribution
        for a in self.ag:
            # undo the V8.8 fixed scaling and set capacity from the V8.6 hours
            base_hours = a.labor_hours_day / max(1e-9, self.social.labor_supply_scale)
            a.capacity_hours = base_hours * c.capacity_scale
            u1 = max(1e-12, self.process_r.random()); u2 = self.process_r.random()
            z = math.sqrt(-2.0 * math.log(u1)) * math.cos(2 * math.pi * u2)
            a.drive = math.exp(c.drive_sigma * z)
            a.urgency = 0.0
            a.offer_share = 0.7
            a.labor_hours_day = a.capacity_hours * a.offer_share
            a.unmet_seen = a.unmet_hours
            a.contributed_hours_total = 0.0
            a.offered_hours_total = 0.0
            a.income_contrib_dividend = 0.0
        self.reward_per_hour = c.initial_reward_per_hour
        self._worker_pool = 0.0
        self._labor_weights = v87.CommunityCapitalSim._compute_labor_weights(self)
        self.cx = {"worker_pay": 0.0, "worker_profit": 0.0, "dividend_paid": 0.0, "dividend_due": 0.0,
                   "cw_hours": 0.0, "offered": 0.0, "capacity": 0.0}
        self.money_initial = self._money_total()

    # ---- income tracking for the observed reward
    def _pay_workers(self, amount, hours, kind):
        if getattr(self, "_cc_ready", False) and hasattr(self, "cx") and amount > 0 and kind in ("wage", "profit"):
            t = self.regime.income_tax_rate
            self.cx["worker_pay"] += amount * (1 - t)
            if kind == "profit":
                self.cx["worker_profit"] += amount * (1 - t)
        super()._pay_workers(amount, hours, kind)

    # ---- employment-linked profit split
    def _split_profit(self, bm, distributable):
        if self.regime.name != "community_dynamic":
            return super()._split_profit(bm, distributable)
        # Needs first: the fund takes what it needs to cover expected obligations;
        # contributors then get their per-hour bonus; any remainder goes to the fund.
        take_f = min(distributable, self._fund_first_remaining)
        self._fund_first_remaining -= take_f
        rem = distributable - take_f
        rest = min(rem, self._worker_pool, distributable * self.contrib.max_worker_share)
        self._worker_pool -= rest
        return distributable - rest, rest

    def _community_work_day(self) -> None:
        c, s = self.contrib, self.social
        hours = []
        wage = self.regime.community_work_wage
        for a in self.ag:
            slack = max(0.0, a.capacity_hours - a.employed_day)
            value = a.traits.social * (c.recognition_value + wage * self._money_value(a.wealth))
            share = c.community_work_max_share / (1.0 + math.exp(-c.choice_steepness * (value - c.leisure_cost)))
            hours.append(slack * share)
        total = sum(hours)
        eco = min(s.community_work_eco_cap_per_day, total * s.community_work_eco_per_hour)
        self.ecology = min(100.0, self.ecology + eco)
        self.xd.community_work_hours += total
        self.xd.community_work_eco += eco
        due = total * wage
        paid = self._fund_pay(due) if due > 0 else 0.0
        self.xd.stipend_due += due
        self.xd.stipend_paid += paid
        frac = paid / due if due > 0 else 0.0
        for a, h in zip(self.ag, hours):
            a.community_work_total += h
            a.cw_today = h
            if h > 0 and paid > 0:
                x = h * wage * frac
                a.wealth += x; a.income_day += x; a.income_stipend += x
        self.cx["cw_hours"] += total

    def _money_value(self, w: float) -> float:
        return 1.0 / (1.0 + max(0.0, w) / self.contrib.money_value_ref)

    def _contribution_dividend_day(self) -> None:
        c = self.contrib
        if self.regime.name != "community_dynamic" or not c.contribution_dividend:
            return
        weights = [a.employed_day + getattr(a, "cw_today", 0.0) for a in self.ag]
        W = sum(weights)
        due = c.contribution_dividend_per_capita * len(self.ag)
        if W <= 0 or due <= 0:
            return
        self._low_priority = True
        try:
            paid = self._fund_pay(due)
        finally:
            self._low_priority = False
        self.xd.tips_like_due = due
        self.md.tips_due += due
        self.md.tips_paid += paid
        self.cx["dividend_due"] += due
        self.cx["dividend_paid"] += paid
        for a, w in zip(self.ag, weights):
            if w > 0:
                x = paid * w / W
                a.wealth += x; a.income_day += x; a.income_tips += x; a.income_contrib_dividend += x

    def _choose_offers(self) -> None:
        c = self.contrib
        # Observed reward per OFFERED hour: work income actually received yesterday divided by
        # hours offered yesterday. This includes job scarcity (offering an hour when there is
        # little work pays little) and excludes any money that fell back to the fund.
        work_income = sum(a.income_wages + a.income_profit - getattr(a, "_work_income_seen", 0.0) for a in self.ag
                          if not getattr(a, "is_owner", False) or self.regime.profit_remainder_to != "owners")
        for a in self.ag:
            a._work_income_seen = a.income_wages + a.income_profit
        offered_yday = sum(a.labor_hours_day for a in self.ag)
        if offered_yday > 0:
            observed = work_income / offered_yday
            self.reward_per_hour = (1 - c.reward_ema) * self.reward_per_hour + c.reward_ema * observed
        offered = cap = 0.0
        for a in self.ag:
            new_unmet = a.unmet_hours - a.unmet_seen
            a.unmet_seen = a.unmet_hours
            a.urgency = a.urgency * c.urgency_decay + (c.urgency_weight if new_unmet > 0 else 0.0)
            value = a.drive * self.reward_per_hour * self._money_value(a.wealth) + a.urgency
            a.offer_share = 1.0 / (1.0 + math.exp(-c.choice_steepness * (value - c.leisure_cost)))
            a.labor_hours_day = a.capacity_hours * a.offer_share
            offered += a.labor_hours_day; cap += a.capacity_hours
            a.offered_hours_total += a.labor_hours_day
            a.contributed_hours_total += a.employed_day + getattr(a, "cw_today", 0.0)
        self.cx["offered"] = offered
        self.cx["capacity"] = cap

    def _on_day_end(self):
        if not self._cc_ready:
            return
        # Worker pool for today's profit split: bonus per hour actually worked (lagged one day).
        self._worker_pool = self.contrib.profit_bonus_per_hour * sum(a.employed_day for a in self.ag)
        # Fund's first claim = expected daily obligations, less what it already holds above its reserve.
        ema = self._fund_first_basis()
        spare = max(0.0, self.fund - self.social.priority_reserve_days * getattr(self, "ess_wage_ema", 0.0))
        self._fund_first_remaining = max(0.0, ema - 0.2 * spare)
        if self.regime.name == "community_dynamic" and self.contrib.contribution_dividend:
            self.regime.tips_funded = False
        super()._on_day_end()

    def _fund_first_basis(self) -> float:
        return getattr(self, "obligation_ema", 200.0)

    def _benefit_day(self) -> None:
        super()._benefit_day()
        self._contribution_dividend_day()

    def _record_money_day(self) -> None:
        super()._record_money_day()
        row = self.money_hist[-1]
        cap = sum(a.capacity_hours for a in self.ag if a.capacity_hours > 0)
        offered = sum(a.labor_hours_day for a in self.ag if a.capacity_hours > 0)
        workers = [a for a in self.ag if a.capacity_hours > 0]
        row.update({
            "reward_per_hour": self.reward_per_hour,
            "offered_share_of_capacity": offered / max(1e-9, cap),
            "participation": sum(1 for a in workers if a.offer_share > 0.25) / max(1, len(workers)),
            "worker_profit_paid": self.cx["worker_profit"],
            "contribution_dividend_paid": self.cx["dividend_paid"],
        })
        # labor shortfall: demand that could not be met for lack of labor
        self.cx.update({"worker_pay": 0.0, "worker_profit": 0.0, "dividend_paid": 0.0, "dividend_due": 0.0, "cw_hours": 0.0})

    def _update_employment(self) -> None:
        super()._update_employment()
        self._choose_offers()


def summarize(sim: ContributionSim, burn: int, tail: int) -> dict[str, Any]:
    row = v88.summarize(sim, burn, tail)
    mh = sim.money_hist[burn:] if len(sim.money_hist) > burn else sim.money_hist
    D = sim.hist[burn:] if len(sim.hist) > burn else sim.hist
    t = sim.transition
    phases = {"pre": (burn, t.start_day), "post": (t.end_day, 10 ** 9)} if t.automation_max > 0 else {"all": (burn, 10 ** 9)}
    for ph, (a, b) in phases.items():
        H = [x for x in sim.money_hist if a <= int(x["day"]) < b]
        DD = [x for x in sim.hist if a <= int(float(x["day"])) < b]
        if H:
            row[f"{ph}_offered_share"] = statistics.mean(float(x["offered_share_of_capacity"]) for x in H)
            row[f"{ph}_participation"] = statistics.mean(float(x["participation"]) for x in H)
            row[f"{ph}_reward_per_hour"] = statistics.mean(float(x["reward_per_hour"]) for x in H)
            row[f"{ph}_labor_limited_units"] = statistics.mean(float(x["labor_limited_units"]) for x in DD)
            row[f"{ph}_community_work_pc"] = statistics.mean(float(x["community_work_hours"]) for x in H) / len(sim.ag)
    # Does contribution pay?  Correlate contributed hours with income among those able to work.
    able = [a for a in sim.ag if a.capacity_hours > 0]
    contrib = [a.contributed_hours_total for a in able]
    income = [sim._income_total(a) for a in able]
    wealth = [a.wealth for a in able]
    def corr(x, y):
        if len(x) < 3: return math.nan
        mx, my = statistics.mean(x), statistics.mean(y)
        sx = math.sqrt(sum((v - mx) ** 2 for v in x)); sy = math.sqrt(sum((v - my) ** 2 for v in y))
        return sum((u - mx) * (v - my) for u, v in zip(x, y)) / (sx * sy) if sx > 0 and sy > 0 else math.nan
    row["corr_contribution_income"] = corr(contrib, income)
    row["corr_contribution_wealth"] = corr(contrib, wealth)
    row["corr_drive_offer"] = corr([a.drive for a in able], [a.offered_hours_total for a in able])
    q = sorted(range(len(able)), key=lambda i: contrib[i])
    n = max(1, len(q) // 5)
    row["top_contributor_quintile_income_per_day"] = statistics.mean(income[i] for i in q[-n:]) / max(1, len(sim.money_hist))
    row["bottom_contributor_quintile_income_per_day"] = statistics.mean(income[i] for i in q[:n]) / max(1, len(sim.money_hist))
    row["labor_limited_units_per_day"] = statistics.mean(float(x["labor_limited_units"]) for x in D)
    row["worker_profit_per_day"] = statistics.mean(float(x["worker_profit_paid"]) for x in mh)
    row["contribution_dividend_per_day"] = statistics.mean(float(x["contribution_dividend_paid"]) for x in mh)
    return row


def default_manifest(regime="community_dynamic", automation=0.0) -> dict[str, Any]:
    m = v88.default_manifest("community_80" if regime == "community_dynamic" else regime, automation)
    m["model_version"] = MODEL_VERSION
    m["regime"] = asdict(regime_preset(regime))
    c = ContributionConfig(contribution_dividend=(regime == "community_dynamic"))
    m["contribution"] = asdict(c)
    m["social"]["employment_mode"] = "pooled"     # work-sharing: hours shared in proportion to hours offered
    m["social"]["gate_credit_production_by_fund"] = True
    return m


def make_sim_from_manifest(manifest: dict[str, Any], seed: int) -> ContributionSim:
    base = v88.make_sim_from_manifest.__wrapped__ if hasattr(v88.make_sim_from_manifest, "__wrapped__") else None
    cc = v86.dataclass_from_dict(v87.CommunityCapitalConfig, manifest.get("community_capital", {}))
    real = v86.dataclass_from_dict(v86.RealEconomyConfig, manifest.get("real_economy", {}))
    rg = manifest.get("regime", {})
    regime = v88.RegimeConfig(**{k: v for k, v in rg.items() if k in v88.RegimeConfig.__dataclass_fields__})
    tr = v86.dataclass_from_dict(v88.TransitionConfig, manifest.get("transition", {}))
    so = v86.dataclass_from_dict(v88.SocialConfig, manifest.get("social", {}))
    co = v86.dataclass_from_dict(ContributionConfig, manifest.get("contribution", {}))
    v85 = v88.v85
    cfg = v85.dataclass_from_dict(v85.ModelConfig, manifest.get("config", {}))
    gov = manifest.get("governors", {})
    return ContributionSim(cfg, seed=seed, scenarios=[v85.scenario_from_dict(x) for x in manifest.get("scenarios", [])],
                           production_governor=v85.dataclass_from_dict(v85.ProductionGovernor, gov.get("production", {})),
                           ecology_governor=v85.dataclass_from_dict(v85.EcologyGovernor, gov.get("ecology", {})),
                           resource_governor=v85.dataclass_from_dict(v85.ResourceGovernor, gov.get("resource", {})),
                           welfare_governor=v85.dataclass_from_dict(v85.WelfareGovernor, gov.get("welfare", {})),
                           finance_config=v85.dataclass_from_dict(v85.FinanceConfig, manifest.get("finance", {})),
                           real_config=real, community_config=cc, regime=regime, transition=tr, social=so, contribution=co)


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


def manifest_for(regime, pop=100, automation=0.0, days=360, seeds=(1, 2), **contrib):
    m = default_manifest(regime, automation)
    m["experiment"].update({"name": f"{regime}|pop{pop}|auto{automation}", "days": days, "burn_days": 60, "tail_days": 60, "seeds": list(seeds)})
    m["config"]["population"] = pop
    m["contribution"].update(contrib)
    return m


def main() -> None:
    ap = argparse.ArgumentParser(description="EconSim V8.9 Contribution Lab")
    ap.add_argument("--regime", default="community_dynamic", choices=REGIMES)
    ap.add_argument("--automation", type=float, default=0.0)
    ap.add_argument("--manifest")
    ap.add_argument("--write-default-manifest")
    ap.add_argument("--out", default="./EconSimV8_9_aggregate.csv")
    ap.add_argument("--raw-out", default="./EconSimV8_9_raw.csv")
    ap.add_argument("--money-out", default="./EconSimV8_9_money_daily.csv")
    args = ap.parse_args()
    if args.write_default_manifest:
        Path(args.write_default_manifest).write_text(json.dumps(default_manifest(args.regime, args.automation), indent=2)); return
    m = v86.load_manifest(args.manifest) if args.manifest else default_manifest(args.regime, args.automation)
    raw, agg, money = run_manifest(m)
    v86.write_csv(args.raw_out, raw); v86.write_csv(args.out, agg); v86.write_csv(args.money_out, money)
    a = agg[0]
    print(f"model={MODEL_VERSION} regime={m['regime']['name']} automation={m['transition']['automation_max']}")
    for k in ["unmet_pc_day", "fund_coverage_ratio", "all_offered_share", "corr_contribution_income", "wealth_gini_end",
              "money_conservation_max_abs_residual"]:
        print(f"  {k}: {a.get(k)}")


if __name__ == "__main__":
    main()
