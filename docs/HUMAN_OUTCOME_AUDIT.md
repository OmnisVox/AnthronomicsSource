# Human outcome instrumentation audit

| Outcome | Status | Source |
|---|---|---|
| Essential fill, unmet hours/person/day and worst-day unmet | Direct | V8.10 summary and historical raw fields. Fill can conceal unmet hours: inspect both. |
| Bottom-decile unmet, income and wealth Gini | Direct when defined | Summary fields; some high-automation historical cells have null/undefined values. |
| Required labor and luxury labor hours | Partial | Labor utilization, offered hours, luxury labor hours; no complete necessary-labor taxonomy. |
| Deprivation days, maximum consecutive days, share ever deprived | Derived in v0.2.0 adapter | Per-agent cumulative unmet-hour increments sampled after each day; original engine unchanged. This is a proxy for duration, not a direct housing/food survey. |
| Discretionary resources | Partial | Luxury sold/spending and cash/wealth measures; no individual capability measure. |
| Recovery after shock | Direct but conditional | `recovery_days_after_last_shock` when defined; null otherwise. |
| Housing and food access, autonomy, household resilience distribution | Missing | Requires explicit agent variables and validated operational definitions; propose separately before engine modification. |

Proposed future engine change: add audited per-agent essential category access and duration counters with reset semantics, subgroup identifiers chosen by needs-related variables, and explicit shock onset/recovery records. Version the model separately and rerun old manifests for backward compatibility. Avoid inferring individual wellbeing from aggregate production or wealth.
