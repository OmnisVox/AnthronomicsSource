# EconSim Research & Version History

**Coverage:** Original V5 baseline through V8.6 Real Economy Lab  
**Development record date:** November 18, 2026
**Purpose:** Preserve the model's design history, experimental methods, rejected approaches, key findings, current assumptions, and the reasoning behind each architectural change.

---

## 1. Executive summary

EconSim began as a compact 15×15 React agent simulation illustrating a post-scarcity economy: automated essential production, fixed baseline prices, universal daily credits, personal wealth, social tipping, public transit, care, recreation, and an ecological commons.

The project has since evolved into a reproducible agent-based experimental platform with explicit physical scarcity, adaptive productive capacity, ecological and resource governance, stochastic stress tests, ablation analysis, long-run phase mapping, and a physical material/recycling loop.

The most important methodological change has been a shift from **demonstrating a preferred equilibrium** to **trying to falsify it**. Each major version introduced a failure mode the previous version could not represent, then measured where the system ceased to work.

The current model distinguishes at least six independent constraint/flow domains:

1. **Access/productive capacity** — can essential goods and services actually be delivered?
2. **Ecological capacity** — can material access be maintained without depleting ecological health?
3. **Infrastructure materials** — can capacity be built and maintained with the available material bank?
4. **Circularity/recycling** — is apparent stability truly renewable, or is the system living off stored material capital?
5. **Financial claims and recirculation** — where does discretionary wealth accumulate, and what changes when financial flows are retained, recycled, or converted?
6. **Physical supply/process capacity** — can real orders be fulfilled when production requires finite labor, energy, feedstocks, materials, medical supplies, and lead time?

The current V8.6 architecture is intentionally not treated as a finished theory of an economy. It is a controllable test bed whose parameters and feedback loops can be subjected to longer runs, shocks, ablations, sensitivity analysis, and eventually richer spatial/3D representation.

---

## 2. Version-at-a-glance

| Version | Main question | Major change | Principal lesson |
|---|---|---|---|
| **V5** | Can a simple automated baseline economy remain humane and stable? | Original React toy model | Architecture was coherent, but several failure modes were impossible by construction. |
| **V6** | What happens when scarcity is physically real? | Enforced inventory, unmet-need hours, ledger separation, stock/flow ecology, shocks | Capacity rather than money becomes the primary access failure; ecological limits can bind before production limits. |
| **V7** | Can automation adapt capacity to demand? | Adaptive production controller, hysteresis, installed vs active capacity | Adaptive production eliminates many shortages but can solve access by overshooting ecology. Controller design itself can introduce instability. |
| **V8** | Can several bounded governors coordinate competing objectives? | Production, ecology, resource, and welfare/social governors | Coordinated control can preserve access with less ecological and construction cost, but not every governor adds value. |
| **V8.1** | Which governors actually matter? | Full governor ablation; E+R core; welfare authority reduced | Ecology is the strongest loop; resource governance is conditional; morale is a poor production signal. Long horizons matter. |
| **V8.2** | Where are the long-run regime boundaries? | 180-day population × restoration phase map | Ecological and access ceilings separate; restoration shifts the ecological boundary; high restoration can induce controller oscillation. |
| **V8.3** | Are resources truly circular, or is the system spending down stored capital? | Primary material flow, wear, recycling, maintenance, salvage, reserve-drawdown classification | Recycling and primary supply partially substitute; finite reserves can masquerade as sustainability; material flow is a third independent carrying constraint. |
| **V8.4** | Can the interactive and headless models become reproducible research instruments? | Seeded PRNG, run manifests/schema, configurable heterogeneity, richer shocks, debt/material slopes, construction-accounting split | Reproducibility and auditability can be added without changing the V8.3 baseline when new features are disabled. |
| **V8.5** | What happens when discretionary wealth can be financialized, retained, recycled, or gradually converted? | Stylized financial assets, finance pool, fee recycling, principal conversion, market shocks, conservation audit | Financialization can now be tested as an explicit flow layer rather than assumed; finance-policy claims remain experimental and require parameter sweeps/calibration. |
| **V8.6** | Does the architecture still work when demand is represented by explicit orders and production requires physical inputs, labor, inventory, and time? | Population-structure modes, order/backorder separation, finite input stocks, fixed-coefficient recipes, WIP/lead time, spoilage, sector diagnostics, stock-flow audits | The core can remain viable with closed physical loops, while supply-chain shocks and process bottlenecks now create measurable delays/failures rather than being hidden by automatic restocking. |

---

# 3. V5 — Original Post-Scarcity Baseline

## 3.1 Intended architecture

The original V5 React simulation used:

- A **15×15 spatial grid** with 10 named agents.
- Automated essential infrastructure for food, clothing, transit, recreation, and care.
- An ecological commons represented by the park.
- Fixed baseline prices, generally 1 credit per service.
- A daily baseline allocation (`daily = 15`) that reset rather than accumulated.
- Persistent personal wealth (`wealth`).
- Five daily social-tip credits (`tip`) that could create persistent wealth for another agent.
- Transit-mile credits as a separate mobility entitlement.
- A debt/commons-buffer mechanism if an agent could not pay.
- Need variables for hunger, boredom, clothing wear, ecological debt, and morale.

A conceptually important feature already existed: **baseline access credits and persistent wealth were different ledgers**. Daily credits expired/reset while personal wealth accumulated. Social tips were also a separate issuance channel rather than transfers from the sender's existing wealth.

## 3.2 What was good about V5

V5 already contained the skeleton of a multi-ledger post-scarcity system rather than a conventional single-currency market:

- Baseline provisioning could be separated from wealth accumulation.
- Automated production did not require sales revenue to continue operating.
- Prices were fixed at a maintenance/energy baseline rather than dynamically gouged upward under pressure.
- Social value allocation existed separately from guaranteed material access.
- The commons could buffer failed private purchasing power.

This gave the project a useful research question: **can guaranteed access be decoupled from persistent discretionary wealth while physical production remains ecologically bounded?**

## 3.3 Problems discovered in V5

### A. Inventory was displayed but not enforced

A transaction always succeeded even when inventory reached zero. Stock was decremented with a floor of zero, but zero inventory never blocked consumption.

**Consequence:** scarcity could not cause unmet demand. The model could display low stock while still satisfying everyone.

### B. Automated restocking made shortages structurally unlikely

Each non-park business regenerated two inventory units every tick, or 48 units per day. With only 10 agents, demand was far below that replenishment rate.

**Consequence:** the original parameterization demonstrated a comfortable equilibrium but did not identify its carrying capacity.

### C. Persistent wealth could mask baseline-system failure

The transaction hierarchy was baseline credits → personal wealth → debt/commons buffer.

**Consequence:** social tipping could accumulate enough persistent wealth to pay for essentials, making it difficult to determine whether guaranteed baseline provisioning itself was sufficient.

### D. Ecology was not yet a physical stock/flow model

Every agent accumulated `ecoDebt += 2` per hour, and reaching the park reset that individual eco-debt to zero. Global ecological health was effectively `100 - average individual ecoDebt`.

**Consequence:** a park visit could “repair ecology” without a physical relationship to production, transportation, consumption, regeneration, or restoration throughput.

### E. “Velocity” was cumulative transaction volume, not money velocity

The dashboard called cumulative transactions “velocity,” but no money stock denominator or time-normalized turnover metric was used.

### F. The success criterion was underspecified

There was no explicit metric for unmet essential access, recovery time after a disruption, carrying capacity, reserve margin, or ecological trajectory.

## 3.4 Decision taken

V5 was retained as the conceptual baseline, but the next version would make scarcity and failure **observable and falsifiable**, not merely visible in UI counters.

---

# 4. V6 — Physical Scarcity, Measurement, and Ledger Separation

## 4.1 Core changes

V6 introduced the first major research-grade changes:

1. **Inventory became physical.** If stock was zero, the agent waited rather than receiving a nonexistent item.
2. **Prices stayed fixed.** Scarcity appeared as delay/unmet need rather than price inflation.
3. **Unmet essential need-hours** became a primary welfare/failure metric.
4. **Baseline credits were separated from persistent wealth.** Essentials used baseline allocation and then the commons buffer; persistent wealth was reserved for discretionary scarcity.
5. A **discretionary/custom production channel** gave persistent wealth a meaningful use without allowing wealth to deny someone food or care.
6. Ecology became a **global stock/flow variable** affected by activity and restoration rather than a simple personal “eco debt” reset.
7. Population presets, production shocks, wealth Gini, recovery time, and richer CSV export were added.
8. Headless stress testing began so the model could run faster than the React visualization.

## 4.2 Representative V6 population sweep

| Population | Unmet need-hours/person/day | Avg morale | Ending ecology |
|---:|---:|---:|---:|
| 10 | 0.00 | 96.1% | 99.8% |
| 20 | 0.00 | 95.3% | 96.5% |
| 30 | 0.00 | 94.7% | 92.6% |
| 40 | 0.00 | 94.4% | 72.1% |
| 50 | 0.00 | 94.1% | 52.1% |
| 60 | 3.39 | 81.2% | 48.3% |
| 70 | 6.06 | 69.7% | 43.8% |
| 80 | 8.51 | 59.7% | 37.5% |

## 4.3 What V6 taught us

### A. Capacity, not money, became the true baseline failure mode

Once zero stock actually blocked service, shortage was no longer financial fiction. The model could now distinguish “everyone has credits” from “the physical system can actually deliver.”

### B. There are at least two carrying capacities

Around 50 agents, essential access could still be effectively universal while ecology was already near the low-50s. Access began failing at roughly 60 agents under that parameterization.

This produced the distinction:

- **Productive carrying capacity** — population supportable with low unmet need.
- **Ecological carrying capacity** — population supportable without unacceptable ecological degradation.

These need not be equal.

### C. The commons buffer could be experimentally tested

Once personal wealth was prevented from paying for essentials, the baseline allocation could be swept directly. In the tested configuration, very low baseline credits caused heavy commons-buffer use, while the buffer became nearly unnecessary at around six daily baseline credits.

This changed the design question from “set UBI to 15” to “estimate the minimum provisioning allocation that keeps unmet needs/buffer dependence below a chosen threshold.”

### D. Shocks became measurable

Production shocks could now be described by unmet need during the disruption and recovery time afterward instead of only visual stock changes.

## 4.4 Remaining weaknesses

V6 still used fixed production rates. A designed economy with adequate headroom could remain stable, but it could not autonomously expand capacity as demand changed.

This led directly to V7.

---

# 5. V7 — Adaptive Production

## 5.1 Research question

Could an automated production layer learn demand and maintain a reserve margin without chronic overproduction, ecological overshoot, or unstable capacity cycling?

## 5.2 First adaptive-controller attempt — rejected

The first controller was too reactive. It repeatedly shrank and rebuilt capacity, causing controller “chatter.” Because construction carried resource/ecological cost, the controller burned through the infrastructure resource bank simply by changing its mind.

**Lesson:** a fast feedback controller can create scarcity through its own intervention costs even when underlying demand is stable.

## 5.3 Controller redesign

The revised controller introduced:

- A slower **six-hour decision cadence**.
- **Hysteresis:** expand relatively quickly under real shortage pressure; contract only after sustained excess capacity.
- Demand learning from **fulfilled demand plus blocked demand**. This prevents the classic error where shortages suppress measured sales and convince the controller that demand is low.
- A distinction between **installed capacity** and **active capacity**.
- Cheap idling/reactivation of existing infrastructure.
- Construction cost only when capacity exceeds the historical installed peak.

This removed the artificial behavior of “demolish a factory, rebuild it six hours later.”

## 5.4 Major modeling artifact discovered during V7

The stress harness revealed that wandering agents were effectively traveling continuously, 24 hours per day. At 10 miles per grid step and up to two steps per hour, ambient wandering could approach hundreds of miles per person per day.

**Consequence:** ecological pressure was measuring perpetual random commuting more than economic activity.

**Change:** ambient movement was made occasional/local while purposeful trips for essentials, care, recreation, ecological activity, etc. remained explicit.

This was one of the most important “simulation realism” corrections in the project.

## 5.5 Representative fixed vs adaptive results

| Population | Fixed unmet/person/day | Adaptive unmet/person/day | Adaptive ending ecology | Adaptive avg capacity scale |
|---:|---:|---:|---:|---:|
| 50 | 0.00 | 0.00 | 78.5% | 1.08× |
| 60 | 2.97 | 0.00 | 66.9% | 1.26× |
| 70 | 5.83 | 0.00 | 55.8% | 1.43× |
| 75 | 6.87 | 0.00 | 47.8% | 1.55× |
| 80 | 7.76 | 0.00 | 26.5% | 1.68× |
| 100 | 10.94 | 0.05 | 0.8% | 1.97× |

## 5.6 Reserve-factor sweep

Reserve targets around 1.20×, 1.35×, and 1.50× were compared. At 60 agents all three maintained zero unmet access, but higher reserve targets spent substantially more infrastructure resources and slightly worsened ecology without measurable welfare benefit.

**Decision:** 1.20× became the default production reserve target.

## 5.7 Main V7 lesson

Adaptive production solved the material-access problem too well. It could chase demand all the way beyond ecological sustainability.

At 80–100 agents, the system could keep essential access almost perfect while ecology collapsed.

**Conclusion:** production optimization alone is not sustainability. The next model needed interacting bounded governors rather than one controller whose only objective was sufficient output.

---

# 6. V8 — Coordinated Multi-Governor Control

## 6.1 Architecture introduced

V8 created multiple bounded control loops:

1. **Production governor** — proposes productive capacity from demand and blocked demand.
2. **Ecology governor** — constrains unnecessary productive/discretionary load and increases restoration pressure when ecology falls.
3. **Resource governor** — limits construction when infrastructure resources are scarce.
4. **Welfare/social governor** — initially attempted to protect welfare and influence production/social allocation.
5. **Coordinator** — resolves conflicting proposals rather than simply averaging them.

The design principle was that no single “super-controller” should encode every objective.

## 6.2 Another scale artifact discovered

Restoration work was initially effectively unlimited per tick. A larger population could therefore create ecological recovery simply by sending more people to the commons.

**Change:** useful restoration throughput was capped, initially around one ecological unit per hour in the tested configuration.

**Lesson:** restoration needs physical throughput limits just as production does.

## 6.3 Representative V8 comparison

At 75 agents over the provisional benchmark:

- Production-only adaptive control: essentially zero unmet access, ending ecology around **41**, infrastructure expansion spending around **300**.
- Coordinated governors: essentially zero unmet access, ending ecology around **60**, expansion spending around **209**.

At 100 agents:

- Production-only: about **0.79 unmet hours/person/day**, ecology near **0.4**, and infrastructure resources nearly exhausted.
- Coordinated governors: **0 unmet**, ecology around **49.4**, with meaningful infrastructure resources remaining.

## 6.4 Severe-shock tradeoff

Under strong production shocks, coordinated governance sometimes tolerated slightly more short-term unmet demand than production-only control, while preserving far more ecological and infrastructure resilience.

This was treated as a feature of the experiment rather than hidden as a defect: the governor architecture was making an intertemporal tradeoff rather than maximizing every metric simultaneously.

---

# 7. V8.1 — Governor Ablation and Core Simplification

## 7.1 Why ablation was necessary

After adding multiple governors, a good aggregate result did not prove each governor was useful. V8.1 therefore ran a full factorial ablation over Ecology (E), Resource (R), and Welfare/Social (W), with adaptive Production left on.

Configurations tested included NONE, E, R, W, ER, EW, RW, and ERW under steady population, production shock, and low-resource scenarios.

## 7.2 Findings

### Ecology governor — retained as core

Ecology was the strongest and most consistent non-production loop. At 100 agents, enabling ecology substantially improved ecological health, reduced unnecessary construction, and also reduced unmet essential demand.

### Resource governor — retained as conditional core

The resource loop had little visible effect when materials were abundant, which is appropriate for a constraint governor. Under low-resource conditions it preserved roughly 56 additional infrastructure-resource units and eliminated a small access shortfall.

### Welfare/social governor — production authority rejected

The original welfare loop used low morale as a signal to increase production.

Ablation exposed this as a Goodhart-like mistake: morale can fall because of ecological conditions, shocks, travel, care events, or unmet access. Increasing production in response can therefore treat the wrong cause.

The loop was redesigned to react to unmet access rather than morale, but the revised version still did not improve severe-shock performance enough to justify production authority.

**Decision:** social/access governance remained experimental and was **off by default**. Morale became an outcome metric, not a command to build more infrastructure.

## 7.3 V8.1 default core

- Production: ON
- Ecology: ON
- Resources: ON
- Social/access: OFF by default, experimental
- Ecological target: approximately 70 in the tested control configuration

## 7.4 Long-run validation changed the interpretation

Shorter 30–50 day runs suggested ecology at 90–100 agents might be drifting downward. A 100-day validation showed a different dynamic:

| Population | Eco day 25 | Eco day 50 | Eco day 75 | Eco day 100 | Unmet need |
|---:|---:|---:|---:|---:|---:|
| 75 | 61.6 | 60.9 | 63.5 | 63.8 | 0.000 |
| 90 | 52.4 | 51.9 | 56.6 | 60.5 | 0.000 |
| 100 | 50.3 | 48.8 | 55.3 | 60.0 | 0.000 |

The system experienced an ecological drawdown while building/adapting infrastructure, then recovered after capacity settled.

**Major methodological lesson:** simulation horizon is itself an experimental variable. A transient can be misclassified as a long-run collapse if the run is stopped too early.

---

# 8. V8.2 — Long-Run Phase Mapping

## 8.1 Research question

Instead of asking for one “maximum population,” V8.2 mapped which long-run dynamical regime emerged from combinations of population and ecological restoration capability.

## 8.2 Method

- Main runs: **180 simulated days**.
- Classifier focused on the final **60-day tail**.
- Population and restoration capability were swept over a coarse grid.
- Boundary cells were rerun with additional random seeds.
- A fine sweep was run around the important restoration transition.

Restoration capability scaled natural regeneration, per-visit restoration effectiveness, and useful commons restoration throughput together.

## 8.3 Regime classifier

The experiment distinguished states such as:

- Sustainable equilibrium
- Degraded stable
- Oscillation
- Access failure
- Resource exhaustion
- Ecological collapse

The thresholds are model-analysis tools, not claims about real-world sustainability standards.

## 8.4 Main phase-map result

At **0.5× restoration**, ecology collapsed across the tested population range.

At **0.75×**, lower populations could remain degraded-stable while higher populations crossed into ecological collapse.

At **1.0×**, the conservative sustainable region reached approximately 95 agents; roughly 110–140 remained materially functional but ecologically degraded, and around 155 access failure appeared.

At **1.25×**, the sustainable region extended through about 140 agents, but 155 still tended toward access failure.

At **1.5–2.0×**, ecology ceased to be the primary constraint, but some 110–140 population runs developed bounded controller oscillation before access eventually failed near the highest tested population.

## 8.5 Fine transition

A tighter restoration sweep showed a qualitative change around roughly 1.05–1.10× in the current parameterization. Near 1.1×, the tested 80–150 population range moved into the sustainable class under the selected criteria.

Again, this number is a property of the toy model's constants, not a universal ecological coefficient.

## 8.6 Main V8.2 lesson

The model now clearly separated:

- An ecological boundary that moves when restoration capability changes.
- An access/productive boundary that remains even when ecology is very healthy.
- A control-dynamics region in which excessive restoration/controller gain can create bounded oscillation rather than collapse.

The next missing physical axis was infrastructure material availability and recycling.

---

# 9. V8.3 — Material Availability, Recycling, Wear, and Circularity

## 9.1 Why V8.3 was needed

Earlier versions treated the infrastructure resource bank too abstractly. A passive `+0.08 resources/tick` acted like an unexplained external material faucet and was sometimes described as recycling even though it was not tied to physical material recovery.

V8.3 replaced that with an explicit material loop.

## 9.2 Material-loop changes

V8.3 added:

- **Primary material inflow** as an explicit experimental parameter.
- **Infrastructure material wear** proportional to installed productive capacity.
- **Recycling efficiency** as the fraction of worn/decommissioned material recovered.
- **Unrecovered material loss**.
- **Maintenance replacement demand** on the material bank.
- **Maintenance failure** that can degrade installed capacity when replacement material is unavailable.
- **Decommissioning/salvage** of long-idle excess installed capacity.
- Separate tracking of material blocked by the physical bank versus construction merely deferred by the governor's build budget.

## 9.3 Calibration failure — corrected

The first material-wear calibration was too harsh. Even the previously comfortable baseline resource configuration eventually depleted, causing the new material axis to dominate every experiment and erase the ecological structure found in V8.2.

**Change:** wear was reduced until the prior baseline (roughly 400 starting resources with strong recycling) remained viable while deliberately low-resource/low-recycling cases could still fail.

**Lesson:** adding realism is not useful if the newly introduced parameter mechanically overwhelms all existing dynamics.

## 9.4 Four-dimensional phase experiment

The V8.3 experiment varied:

- Population: representative high-load values such as 95, 125, and 150.
- Restoration capability: including 0.9×, 1.0×, and 1.1×.
- Primary material availability: 0×, 0.5×, 1×, and 2× baseline input.
- Recycling efficiency: 25%, 50%, 80%, and 95%.

The coarse phase cube contained 144 primary parameter cells, with additional stochastic boundary validation and selected 300–600 day long-run probes.

## 9.5 Important result: primary materials and recycling partially substitute

At **125 agents / 1.1× restoration**:

- Zero primary input eventually produced resource exhaustion across the tested recycling levels in the 120-day phase experiment.
- At 0.5× primary input, outcomes ranged from exhaustion/constrained to degraded depending on recycling.
- At 1× primary availability, 50%, 80%, and 95% recycling produced sustainable outcomes across the validated seeds; 25% recycling remained weaker/degraded.
- At 2× primary availability, the region was comfortably sustainable across the tested recycling levels.

At **150 agents / 1.1× restoration**, approximately 2× primary availability produced the cleanest sustainable region. Lower primary flow remained borderline/degraded even when recycling was good.

This demonstrated a real substitution relationship, but not perfect substitutability:

**better recycling reduces required primary material flow, but does not remove material throughput requirements at high scale.**

## 9.6 The “stored capital” trap

At lower population, a system with zero primary material input could look sustainable for 120 days simply because it began with a 400-unit material reserve.

This prompted a new classification:

### RESERVE_DRAWING

A system may have:

- good material access,
- acceptable ecology,
- a nonempty material bank,

while still being structurally unsustainable because the material bank has a persistent negative long-run slope.

## 9.7 Long-run material checks

At 95 agents with zero primary material input:

- 25% recycling eventually depleted the bank and caused maintenance failure.
- 80% recycling maintained access for hundreds of days but still showed a late material decline of roughly **0.28 units/day** in a 600-day probe.
- 95% recycling approached a near-circular state, with a late decline of only roughly **0.02 units/day**, but was not perfectly closed.

**Major lesson:** “nothing failed during the run” is not enough to call a system sustainable. Stock trends and replenishment sources matter.

---

# 10. V8.4 — Reproducible Lab and Configurable Heterogeneity

## 10.1 Research question

Could the V8.3 material-cycle model be made reproducible, portable between the interactive UI and headless harness, and easier for outside researchers to configure without silently changing the prior baseline?

## 10.2 Changes

V8.4 added:

- a seeded XorShift32 PRNG shared by the JSX and Python implementations,
- a JSON run-manifest contract and JSON Schema,
- a setup wizard for population, run length, seed, heterogeneity, governance, restoration, primary materials, and recycling,
- configurable agent heterogeneity for need rates, mobility, care-event risk, social propensity, and discretionary propensity,
- bounded interest-free baseline-debt repayment with debt level/slope tracking,
- explicit separation of bank-blocked construction from governor-deferred construction,
- richer production/material/recycling/restoration/service shocks,
- raw per-seed, aggregate, and daily-history CSV output,
- material, ecology, and debt tail slopes in the classifier.

## 10.3 Validation

A matched finance-disabled V8.5/V8.4 conformance check later confirmed that the V8.4 baseline can be preserved exactly on common metrics under the same manifest and seed. This is important because new research instrumentation should not create a hidden model revision merely by being present.

## 10.4 Main lesson

Reproducibility is not cosmetic. A model intended to invite criticism needs explicit seeds, manifests, raw outputs, and versioned assumptions so another researcher can rerun the same experiment rather than only inspect a dashboard.

---

# 11. V8.5 — Stylized Finance Layer and Financial Recycling

## 11.1 Research question

What changes when persistent discretionary wealth can move into financial claims, and how do retained-finance, recycling, and gradual-conversion rules affect liquid demand, household wealth distribution, concentration, and resilience while baseline survival access remains separate?

## 11.2 Finance modes

The finance layer is deliberately stylized and off by default. It defines four controlled comparison modes:

- **OFF** — V8.4-compatible baseline with no financial claims.
- **RETAINED** — agents can move discretionary liquid wealth into financial assets; asset-servicing fees accumulate in a finance-sector pool and are not automatically returned.
- **RECYCLING** — the same financialization mechanism, but a configurable fraction of the finance pool is redistributed to households using an explicit weighting rule.
- **CONVERSION** — new financial inflows are throttled and a small configurable fraction of existing financial claims is gradually retired into the pool and redistributed.

The names describe model flow rules, not moral or empirical claims about real financial institutions.

## 11.3 Accounting design

Per-agent **financial assets** are separate from baseline credits and liquid discretionary wealth. The model tracks:

- financial contributions,
- market book revaluation,
- asset-servicing fees,
- finance-sector pool balance,
- recycled value,
- converted principal,
- liquid-wealth Gini,
- total-household-wealth Gini,
- financialization ratio,
- Maker-lab transactions/spending as a discretionary real-economy demand proxy.

A finance conservation residual verifies that transfers conserve liquid wealth + financial claims + finance-pool value; only explicit market revaluation is allowed to change total nominal claims. Finance also uses an independent seeded PRNG stream so turning the finance module on does not merely shift every later behavioral random draw.

## 11.4 Stress support

V8.5 adds a one-time financial-asset haircut scenario and a time-bounded finance-return multiplier. These allow market losses to be studied without treating a crash as an unexplained change in household behavior.

## 11.5 Initial controlled comparison

A focused 180-day, five-seed comparison at population 100, 35% configured agent heterogeneity, and core governors produced zero unmet essential access in all four finance modes under the current defaults. The modes materially changed the composition of liquid wealth, financial claims, and finance-pool balances while the accounting residual remained approximately zero (floating-point error scale).

The initial comparison is **not** evidence that a specific finance mode is generally superior. It establishes that financialization and recycling are now measurable mechanisms that can be swept, ablated, shocked, and eventually calibrated.

## 11.6 Main lesson

A finance layer should not be evaluated only by asset growth. It should be evaluated by where claims accumulate, what happens to liquid real-economy demand, how distribution changes, and whether any proposed recycling/conversion rule is accounting-consistent and robust across parameter ranges.

---

# 12. V8.6 — Real Economy Process Layer

## 12.1 Research question

Does the Anthronomics control architecture remain coherent when demand is represented by explicit household orders and production can no longer create output directly from a restock rate, but instead requires finite labor, energy, feedstocks, bulk materials, medical supplies, inventory buffers, and production time?

## 12.2 Population structure / homogeneity controls

V8.6 separates **population structure** from generic continuous trait variation. Three reproducible modes are available:

- **homogeneous** — every agent uses the same worker profile and need/labor multipliers; useful as the clean control.
- **continuous** — preserves the V8.4/V8.5 continuously sampled behavioral traits.
- **synthetic_mix** — deterministic seeded assignment to worker, caregiver, dependent, and senior archetypes with different labor availability, mobility, care risk, social propensity, discretionary propensity, and need rates.

The default synthetic fractions are experimental fixtures, not census claims. They exist to make demographic composition a controlled variable rather than an untracked source of noise.

## 12.3 Explicit demand and backorders

Need events now create a **single explicit order** before the agent travels to the service. The model distinguishes:

- open orders, including customers still traveling,
- true backorders, created only when an agent reaches the service and finds no stock,
- fulfilled orders,
- stockout/unmet hours while an essential order is actually waiting for supply.

This corrected an early V8.6 artifact in which all open orders were treated as backorders. That caused the controller to interpret normal travel pipeline as scarcity and overbuild capacity.

## 12.4 Physical production recipes

Each producing/service sector now uses a fixed-coefficient, Leontief-style recipe. Output is limited by the minimum of:

- active installed capacity,
- available normalized labor hours,
- energy,
- food feedstock where applicable,
- bulk production material where applicable,
- medical supplies where applicable,
- storage/WIP room.

The current recipes are synthetic model units. They are explicit, versioned, and intended for later calibration rather than presented as empirical production coefficients.

## 12.5 Work in process, lead time, and spoilage

Physical goods can enter work-in-process before becoming inventory. Food, clothing, and Maker output have process delays; services can be delivered with zero production lead once capacity and inputs are available. Food inventory also experiences bounded spoilage.

The production governor therefore responds to orders, stock, and true backorders rather than assuming produced output is immediately available.

## 12.6 Upstream physical stocks

V8.6 adds finite operational stocks for:

- energy,
- food feedstock,
- bulk production material,
- medical supplies.

These have finite initial buffers, finite maximum buffers, and explicit daily inflows. Supply does **not** automatically scale with population. This allows population growth and input shocks to reveal actual process bottlenecks. Infrastructure material from V8.3 remains separate from these operating inputs.

## 12.7 New shocks and diagnostics

The scenario layer now supports labor availability, energy supply, food-feedstock supply, bulk-material supply, and medical-supply shocks in addition to the earlier production, material, restoration, service, and finance shocks.

New diagnostics include order creation/fulfillment, fill rates, open orders vs true backorders, completed-order wait time, labor utilization, operating-input stocks/inflows/consumption, production started/completed, spoilage, constraint-specific lost output, per-sector inventory/backorder/WIP/scale histories, and physical conservation residuals.

## 12.8 Reproducibility and backward conformance

V8.6 keeps the V8.5 engine intact as a legacy path. With `real_economy.enabled = false`, a matched 60-day/two-seed conformance run produced **zero differences across 47 common summary fields** versus V8.5.

Repeated V8.6 real-economy runs with the same manifest and seed produced byte-identical aggregate, raw, daily, and sector CSV files. Input and finished-output accounting residuals in the baseline validation were approximately `10^-11`, consistent with floating-point roundoff rather than hidden creation/destruction.

## 12.9 Focused validation result

A 120-day, three-seed focused validation using the synthetic population mix found:

- the 100-agent baseline maintained zero average essential unmet hours in the tested run and remained near the ecological boundary,
- 150 agents remained materially functional but closer to degraded ecological/access margins,
- a 24-day total food-feedstock cutoff produced a clear access-failure regime,
- a 24-day 75% labor-availability loss also produced access failure.

These are model results under synthetic coefficients, not real-world forecasts. Their value is that the physical constraints can now bind independently and create traceable causal failure chains.

## 12.10 Main lesson

The model no longer has to infer supply and demand from inventory counters alone. V8.6 explicitly represents **orders -> production planning -> finite inputs/labor -> WIP -> inventory -> fulfillment/backorders**. This is a materially stronger foundation for later empirical calibration and comparison with conventional economic models.

---

# 13. Methods We Tried, Rejected, or Revised

This section is intentionally preserved as a research decision log.

## 13.1 Stock display without stock enforcement — rejected

**Problem:** inventory could hit zero without blocking transactions.  
**Replacement:** physical stock gate and unmet-need waiting time.

## 13.2 Persistent wealth as a fallback for essentials — rejected for baseline testing

**Problem:** social wealth could hide insufficiency in the guaranteed-access ledger.  
**Replacement:** baseline credits → commons buffer for essentials; persistent wealth → discretionary scarcity.

## 13.3 Personal eco-debt reset by park visits — rejected

**Problem:** ecology was a behavioral meter rather than a physical system.  
**Replacement:** global ecological stock/flow affected by production, movement, regeneration, and capped restoration.

## 13.4 Cumulative transaction count labeled “velocity” — corrected conceptually

**Problem:** not actual monetary velocity.  
**Replacement:** treat it as throughput unless divided by an appropriate money stock/time basis.

## 13.5 Fast adaptive production controller — rejected

**Problem:** controller chatter repeatedly destroyed/rebuilt capacity and consumed resources.  
**Replacement:** six-hour control cadence, hysteresis, and installed-vs-active capacity separation.

## 13.6 Demand estimated only from fulfilled sales — rejected

**Problem:** a shortage would reduce observed sales and falsely signal lower demand.  
**Replacement:** demand learning includes fulfilled plus blocked demand.

## 13.7 Capacity contraction treated as physical demolition — rejected

**Problem:** idling production incurred unrealistic rebuilding cost.  
**Replacement:** installed capacity is durable; active capacity can idle/reactivate cheaply; construction is paid only above the installed peak.

## 13.8 Continuous 24-hour ambient wandering — rejected

**Problem:** generated implausible travel and distorted ecological pressure.  
**Replacement:** occasional/local ambient movement plus purposeful trips.

## 13.9 Unlimited restoration throughput — rejected

**Problem:** larger populations could produce arbitrary ecological recovery by sending more agents to the commons.  
**Replacement:** capped physically useful restoration throughput.

## 13.10 Morale as a production command — rejected

**Problem:** low morale is causally ambiguous; more production can be the wrong intervention.  
**Replacement:** morale is primarily an observed outcome; social/access governance remains experimental and does not control production by default.

## 13.11 Short run used as proof of long-run trend — rejected

**Problem:** 30–50 day ecological drawdown was mistaken for ongoing collapse.  
**Replacement:** 100–180 day runs, tail-window analysis, and selected 300–600 day validation.

## 13.12 External resource faucet described as recycling — rejected

**Problem:** resource replenishment was not tied to physical material flows.  
**Replacement:** separate primary inflow, wear, recovered recycling, unrecovered loss, maintenance, and salvage.

## 13.13 “Construction blocked” conflating policy rationing and physical scarcity — rejected

**Problem:** a controller's chosen build budget looked like material scarcity.  
**Replacement:** track bank-blocked construction separately from governor-deferred construction.

## 13.14 Nonempty material bank treated as sustainability — rejected

**Problem:** a finite reserve can support an apparently successful run while being steadily consumed.  
**Replacement:** track material-bank trend and classify reserve-drawing states separately.

## 13.15 Finance using the behavioral RNG stream — rejected

**Problem:** turning the finance module on consumed extra random draws, so later care/social/movement events could differ merely because the random-number sequence shifted. That weakens paired mode comparisons.  
**Replacement:** finance uses an independent deterministic PRNG derived from the same root seed, preserving the behavioral random stream unless finance changes behavior through actual economic state.

## 13.16 Financial transfers without a conservation audit — rejected

**Problem:** a recycling or conversion rule could appear beneficial while silently creating or destroying nominal claims through an accounting error.  
**Replacement:** track liquid wealth + financial claims + finance-pool value before and after each finance step; only explicit market revaluation is allowed to change the nominal total.

## 13.17 Open orders treated as supply backorders — rejected

**Problem:** the first V8.6 order implementation counted customers who were merely traveling toward a service as if they were already blocked by unavailable supply. The controller therefore interpreted normal travel pipeline as scarcity and could overbuild capacity.  
**Replacement:** track open orders separately from true backorders. A backorder is created only after the customer reaches the service and cannot be fulfilled because inventory is unavailable.

---

# 14. Experimental Method Evolution

The project's testing method evolved alongside the model.

## Stage 1 — Visual toy simulation

React UI, event log, qualitative observation.

## Stage 2 — Headless mirror and stress tests

A Python headless model was introduced to run many more simulated days and populations than the UI could practically visualize.

## Stage 3 — Population and parameter sweeps

Instead of testing one “normal” setting, populations, baseline allocations, reserve factors, and shock severities were swept.

## Stage 4 — Stochastic repeated seeds

Selected comparisons were averaged or validated across multiple random seeds to reduce dependence on a lucky trajectory.

## Stage 5 — Shock/recovery experiments

Production capacity was temporarily reduced and recovery measured using unmet essential hours and post-shock recovery.

## Stage 6 — Controller ablation

Governors were disabled one at a time and in factorial combinations to identify which feedback loops actually caused the improved result.

## Stage 7 — Long-run phase classification

Population × restoration sweeps were run for 180 days and classified from the final 60-day tail into stable, degraded, oscillatory, access-failure, resource-failure, and ecological-collapse regimes.

## Stage 8 — Boundary validation

Transition cells were rerun with additional seeds rather than accepting a single stochastic phase boundary.

## Stage 9 — Material-cycle phase cube

Population, restoration, primary resource availability, and recycling were varied together, followed by 300–600 day probes to distinguish stable circulation from finite-reserve drawdown.

## Stage 10 — Reproducible finance-mode ablation

Finance OFF/RETAINED/RECYCLING/CONVERSION modes are run from explicit manifests with common seeds, a separate finance RNG stream, conservation auditing, and market-shock scenarios so financial-flow hypotheses can be compared without contaminating the behavioral random stream.

## Stage 11 — Physical-process closure and causal bottleneck tests

V8.6 represents demand as explicit orders and closes the production path through finite labor, operating-input stocks, fixed-coefficient recipes, work-in-process, lead times, inventory, fulfillment, and true backorders. Input and finished-output conservation residuals are audited, and targeted labor/feedstock shocks are used to verify that physical constraints can bind independently and produce traceable access failure.

---

# 15. Current V8.6 Conceptual Architecture

## 15.1 Agent layer

Agents currently have needs, location/movement, morale, baseline access credits, persistent discretionary wealth, social allocation behavior, and consumption/restoration decisions.

The agent layer is deliberately simpler than the system layer. This remains one of the largest areas for future realism work.

## 15.2 Essential-access ledger

Essentials are provisioned through baseline credits and, when necessary, a commons/system buffer. Persistent discretionary wealth is not meant to determine access to basic needs.

## 15.3 Discretionary/social ledger

Persistent wealth and social issuance/tipping represent discretionary allocation rather than baseline survival rights.

## 15.4 Production / physical process layer

The legacy controller still distinguishes active output from durable installed capacity, but V8.6 can route production through explicit physical recipes. Household need events create orders; the production system sees order flow and true backorders; finite labor and operating inputs constrain output; selected goods pass through work-in-process before entering inventory; fulfillment consumes real inventory.

## 15.5 Ecology layer

Ecology is a shared stock affected by economic throughput, movement, regeneration, and capped restoration. Ecological governance constrains the production system when meeting demand begins to consume excessive ecological headroom.

## 15.6 Infrastructure resource/material layer

A material bank supports expansion and maintenance. Infrastructure wears; some material is recycled; some is lost; long-idle excess capacity can be salvaged. Insufficient maintenance can degrade installed productive capacity.

## 15.7 Governor layer

Current default core:

- Production governor — ON
- Ecology governor — ON
- Resource governor — ON
- Social/access governor — experimental/OFF by default

The coordinator resolves competing constraints rather than allowing one optimization target to dominate.

## 15.8 Finance layer

Financial claims are an optional experimental layer over persistent discretionary wealth; they never replace baseline survival access. The layer can be disabled, retain intermediation fees, recycle those flows to households, or gradually convert financial claims back toward liquid household wealth. Finance defaults are analytical parameters, not policy recommendations.

---

# 16. Metrics That Now Matter

The project has moved away from judging success by dashboard appearance alone. Important measures now include:

- **Unmet essential hours/person/day** — primary access-failure metric.
- **Ecological health level and slope** — distinguishes temporary drawdown, recovery, and collapse.
- **Material-bank level and slope** — distinguishes circularity from reserve drawdown.
- **Maintenance shortfall** — detects material scarcity that physically damages capacity.
- **Bank-blocked expansion** — distinguishes physical scarcity from policy throttling.
- **Installed vs active capacity** — distinguishes infrastructure from current utilization.
- **Idle capacity / reserve margin** — measures resilience and overbuilding.
- **Recovery time after shocks**.
- **Morale** — welfare outcome, no longer treated as a direct production command.
- **Liquid wealth per capita and Gini** — distributional outcomes for immediately spendable discretionary wealth.
- **Total household wealth Gini** — includes financial claims as well as liquid wealth.
- **Financialization ratio / finance-pool balance** — distinguishes household liquidity from claims held in the financial layer.
- **Maker spending/transactions** — a simple proxy for discretionary real-economy demand.
- **Finance conservation residual** — audit check that transfers conserve nominal claims except for explicit market revaluation.
- **Construction/expansion spending** — measures intervention cost.
- **Regime classification** — sustainable, degraded, oscillatory, access failure, resource exhaustion/constrained, ecological collapse, reserve drawing.

---

# 17. Important Scientific Caveats

## 17.1 This is a toy model, not a calibrated real economy

Population thresholds such as 95, 125, or 150 are only meaningful relative to the arbitrary unit scales and production/restoration coefficients inside this simulation.

The value is in the **relationships and regime changes**, not the literal population counts.

## 17.2 Some headless benchmarks simplify the social layer

For performance, some stress harnesses omit the exact O(n²) pairwise social/tipping calculation used by the React sim and approximate discretionary/social outcomes. Therefore production, shortage, ecology, and material findings are stronger than detailed claims about wealth distribution or social behavior from those harnesses.

## 17.3 Current agents are behaviorally simple

V8.4 introduced configurable heterogeneity in several behavioral rates, but agents still do not model realistic occupation, household structure, long-term planning, culture, political behavior, institutions, skill specialization, or complex cooperation.

## 17.4 Spatial infrastructure is still highly abstract

The 2D grid represents distance and service locations, but not roads, congestion, buildings, land use, logistics networks, housing, energy grids, or geographic constraints in a detailed way.

## 17.5 Controller thresholds are still hand-designed

Governors are engineered feedback rules, not learned policies or empirically calibrated institutions. This is useful for interpretable experiments but should not be mistaken for optimal control.

## 17.6 Classifier thresholds are analytical conventions

“Ecology ≥55” or particular unmet-hour thresholds are internal research definitions chosen to separate regimes. They are not normative real-world sustainability thresholds.

## 17.7 The finance layer is not a calibrated stock market

V8.5 models abstract financial claims, fees, revaluation, recycling, and conversion. It does not yet model securities issuance, order books, banks, leverage, interest-rate term structures, bankruptcy cascades, derivatives, or empirically calibrated investor behavior. Finance results are therefore mechanism tests, not forecasts of real markets.

---

# 18. Major Findings So Far

1. **Money is not the binding variable once baseline purchasing power is guaranteed.** Physical productive capacity becomes the first access constraint.
2. **Automation can eliminate shortages while worsening ecology.** Material abundance and ecological sustainability are different objectives.
3. **Adaptive production needs damping.** A controller can create instability through intervention costs even when demand is stable.
4. **Blocked demand must be observed.** Otherwise shortage can masquerade as low demand.
5. **Installed capacity should be separated from active capacity.** Idling is not demolition.
6. **Ecological restoration has throughput limits.** More agents cannot imply infinite repair capacity.
7. **The ecology governor is currently the most valuable non-production governor.**
8. **Resource governance is state-dependent.** It should be quiet when resources are abundant and decisive when scarcity appears.
9. **Morale is an outcome, not a reliable causal command signal.**
10. **Short-run and long-run conclusions can differ.** The system may draw down ecology during adaptation and recover later.
11. **Improved restoration moves the ecological carrying boundary outward but does not remove the productive/access ceiling.**
12. **Very strong restoration can create controller oscillation rather than collapse.**
13. **Primary materials and recycling partially substitute but are not perfectly interchangeable.**
14. **A finite reserve can masquerade as sustainability for hundreds of simulated days.** Stock trajectory matters.
15. **The model now produces multiple distinct failure regimes instead of one generic “collapse.”**
16. **Reproducibility can be added without changing the baseline.** A finance-disabled V8.5 run can reproduce V8.4 common metrics exactly under the same seed/manifest.
17. **Financialization should be treated as a stock/flow layer, not a slogan.** Liquid wealth, financial claims, retained pools, recycling, and conversion can now be measured separately.
18. **Finance transfers require conservation checks.** Apparent redistribution is not meaningful if the model silently creates or destroys claims outside explicit revaluation.
19. **Demand should be measured when the need/order appears, not only when a sale succeeds.** V8.6 distinguishes demand, open orders, backorders, and fulfillment.
20. **Operating inputs and labor can fail independently from infrastructure capital.** Installed capacity is not productive if energy, feedstock, materials, medical supplies, or labor are unavailable.
21. **Travel pipeline is not a supply backlog.** Separating open orders from true stockout backorders prevented a controller artifact that would otherwise overbuild capacity.
22. **Physical conservation can be audited.** Input and finished-output residuals are now tracked in addition to finance conservation.

---

# 19. Current Research Direction / Recommended Next Steps

The next revisions should preserve the science-first approach and treat V8.6 as a process-complete **synthetic** baseline rather than an empirical economy.

## 19.1 Immediate: empirical calibration ladder

Calibrate one layer at a time: household need frequencies, labor participation/effective hours, sector input-output coefficients, energy intensity, inventory days, production lead times, spoilage/depreciation, care utilization, and operating-input buffers. Every imported coefficient should record source, units, transformation, uncertainty range, and a sensitivity sweep.

## 19.2 Build an explicit input-output calibration map

Map the synthetic recipes to a small sector input-output matrix so conventional Leontief/input-output data can be compared directly with Anthronomics runs. Add sectors only when they expose a new bottleneck or improve calibration.

## 19.3 Endogenize upstream capacity

Energy, food feedstock, bulk material, and medical supplies now have explicit stocks and inflows, but the inflows are still exogenous. The next physical step is to give each upstream flow its own installed capacity, maintenance, inventory, labor, and shock/recovery process.

## 19.4 Add households and work assignment

The synthetic population distinguishes worker/caregiver/dependent/senior archetypes, but labor is pooled. Later tests should add households, dependents, skill matching, sector assignment, caregiving time, and unemployment/underemployment as explicit hypotheses.

## 19.5 Logistics and geography

Add delivery capacity, local inventories, congestion, housing/land constraints, and spatially uneven resources. Keep these in the headless engine; the visual client should subscribe to state rather than own the economic logic.

## 19.6 Finance interaction with the physical economy

Now that physical demand and production are explicit, finance experiments can measure whether retained/recycled/converted claims alter real discretionary orders, input demand, capacity investment, or resilience rather than only household balance sheets.

## 19.7 External-model comparison

Use conventional models as calibration/comparison tools rather than importing their normative assumptions wholesale. Run matched shocks and compare common observables such as output, inventory, unmet demand, labor utilization, distribution, recovery time, and stock trajectories.

## 19.8 Later: interactive/3D embodiment

Keep the Python/headless engine canonical. A browser or 3D client should load/export the same manifests and visualize agents, orders, inventories, WIP, input stocks, services, finance, and shock propagation.

---

# 20. Artifact Record

The development session produced the following principal artifacts.

## V6

- `EconSimV6_App.jsx`
- `EconSimV6_stress_results.csv`

## V7

- `EconSimV7_Adaptive_App.jsx`
- `econsim_v7_stress.py`
- `EconSimV7_adaptive_results.csv`

## V8

- `EconSimV8_MultiGovernor_App.jsx`
- `econsim_v8_governors_stress.py`
- `EconSimV8_governor_results.csv`

## V8.1

- `EconSimV8_1_CoreGovernors_App.jsx`
- `econsim_v8_ablation.py`
- `EconSimV8_ablation_results.csv`
- `EconSimV8_ablation_effects.csv`
- `EconSimV8_1_ablation_results.csv`
- `EconSimV8_1_core_validation.csv`
- `EconSimV8_1_longrun_core.csv`
- `EconSimV8_1_ablation_report.md`

## V8.2

- `econsim_v8_2_phase_map.py`
- `EconSimV8_2_phase_map.csv`
- `EconSimV8_2_phase_raw.csv`
- `EconSimV8_2_phase_fine.csv`
- `EconSimV8_2_phase_diagram.xlsx`

## V8.3

- `EconSimV8_3_MaterialCycles_App.jsx`
- `econsim_v8_3_materials.py`
- `econsim_v8_3_material_phase.py`
- `EconSimV8_3_resource_phase_final.csv`
- `EconSimV8_3_resource_raw.csv`
- `EconSimV8_3_boundary_validation.csv`
- `EconSimV8_3_longrun_material_checks.csv`
- `EconSimV8_3_material_phase_dashboard.xlsx`

## V8.4

- `EconSimV8_4_ReproducibleLab_App.jsx`
- `econsim_v8_4_research_harness.py`
- `EconSimV8_4_default_manifest.json`
- `econsim_run_manifest.schema.json`
- V8.4 quick/manifest/conformance CSV outputs

## V8.5

- `EconSimV8_5_FinanceLab_App.jsx`
- `econsim_v8_5_finance_harness.py`
- `EconSimV8_5_default_manifest.json`
- `econsim_v8_5_run_manifest.schema.json`
- `EconSimV8_5_finance_mode_comparison.csv`
- updated V5-to-V8.5 Markdown/DOCX version history

## V8.6

- `econsim_v8_6_real_economy_harness.py`
- `EconSimV8_6_default_manifest.json`
- `econsim_v8_6_manifest.schema.json`
- `econsim_v8_6_wizard.py`
- V8.6 quick and focused-validation aggregate/per-seed CSVs
- deterministic replay and V8.5 backward-conformance checks
- updated V5-to-V8.6 Markdown/DOCX version history

---

# 21. Versioning Policy Going Forward

For future versions, every significant model revision should record:

1. **Version number and date.**
2. **Research question.**
3. **Hypothesis.**
4. **Code/mechanism changes.**
5. **Parameters changed from prior version.**
6. **Benchmark design and random seeds.**
7. **Primary metrics.**
8. **Results.**
9. **Unexpected artifacts/failures.**
10. **Accepted changes.**
11. **Rejected or deprecated methods.**
12. **Known limitations.**
13. **Artifacts generated.**
14. **Next falsifiable question.**

A version should not be promoted merely because its dashboard looks better. Promotion should require either a new measurable capability, a corrected modeling artifact, or evidence that the new mechanism improves robustness under controlled comparison.

---

# 22. Current Model Status

**Current baseline:** V8.6 Real Economy Lab, preserving the V8.5 reproducible finance/material/governor core while adding an optional process-realistic layer with explicit population structure, orders/backorders, labor, operating inputs, production recipes, WIP/lead time, spoilage, and physical stock-flow audits. Finance remains OFF by default.

The model has progressed from a post-scarcity visualization to an interpretable dynamical-system test bed capable of expressing separate access, ecological, control, material-cycle, debt-trend, financial-flow, labor, operating-input, and supply-chain failure modes.

The strongest current scientific insight is not a particular “optimal population.” It is that apparent prosperity can fail in several independent ways:

- productive capacity can be insufficient,
- ecology can be depleted despite adequate production,
- resource stocks can be exhausted despite good ecology,
- a system can appear stable while drawing down finite stored capital,
- controllers themselves can create oscillation or waste if their signals are poorly chosen,
- financial claims can accumulate, be retained, recycled, or converted without being confused with baseline survival access,
- and real orders can fail because of capacity, labor, energy, feedstocks, production material, medical supplies, or process lead time.

That separation of failure modes, plus seeded reproducibility and auditable financial **and physical** stock-flow accounting, is the main foundation for the next stage of the project.
