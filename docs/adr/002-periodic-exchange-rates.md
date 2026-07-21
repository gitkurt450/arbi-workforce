# ADR 002 — Exchange rates locked per period

**Status:** Accepted

## Context

Compensation data spans three currencies: SGD (1,251 employees), EUR (1,311)
and USD (798). Summing them without conversion produces €436.3M — a
meaningless figure that mixes three units.

The source data contains no exchange rates at all.

## Decision

Fetch **monthly average rates** from the European Central Bank and **lock them
per reporting period**. The active period is stated explicitly:

```bash
dbt build --vars 'periode_kurs: 2025-01'
```

## Reasoning

Daily rates would make payroll change every day with no change in the workforce
data. Last month's report would no longer reproduce — which defeats the purpose
of a report.

Locking a rate per period is standard financial reporting practice: it gives
stability while still tracking the market.

## Consequences accepted

- **Figures lag the market by up to a month.** Acceptable for workforce
  planning; would not be for treasury operations.
- **Someone must run the update.** `scripts/perbarui_kurs.py` fetches and
  appends a new period; it is not automatic.
- **Historical periods must never be edited.** Doing so silently breaks
  reproducibility, so the script refuses unless `--timpa` is passed explicitly.
- **Year-over-year salary comparisons use a single rate for all years.**
  Deliberate: the change shown then comes from salaries, not currency movement.

## What this decision caught

The first implementation inverted the rate direction — the API returns
`1 EUR = 1.4095 SGD`, but the column needs `1 SGD = 0.7095 EUR`. Singapore
salaries would have appeared at twice their value, inflating payroll by roughly
€100M.

A plausibility range check (0.3–3.0) **failed to catch it** — 1.4095 sits
inside that range. What caught it was comparing against the previous period:
major currencies do not move 104% in a month. That check now rejects rather
than warns.
