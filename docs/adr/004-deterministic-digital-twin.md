# ADR 004 — Deterministic digital twin

**Status:** Accepted

## Context

The scenario simulator answers questions like *what happens to headcount if
attrition falls two points*. Monte Carlo simulation is the conventional
approach.

## Decision

Use **deterministic arithmetic** with explicitly stated assumptions. No
stochastic modelling.

## Reasoning

The uncertainty in this problem is not in the arithmetic — it is in the
assumption that an intervention will move attrition at all. Adding statistical
uncertainty on top of an unvalidated assumption obscures rather than clarifies.

A simple formula can be checked by hand. A complex model feels more convincing
without being more correct — which is worse than useless when the output feeds
decisions.

## Consequences accepted

- **No confidence intervals on simulated outcomes.** Sensitivity analysis is
  offered instead: the result across a range of assumptions, which shows how
  much the conclusion depends on the guess.
- **Cannot model interaction effects.** Attrition and hiring are treated
  independently.
- **A single organization-wide attrition rate.** In reality it varies widely by
  department; per-unit simulation is a reasonable extension.

## How assumptions are surfaced

Every result lists them:

```
ASSUMPTIONS:
  - Attrition changes by -2.0% due to intervention — THIS IS AN
    ASSUMPTION, not a model output.
  - Cost per departure €106,553 — derived from stated assumptions
    in seeds/asumsi_biaya.csv, not a measured figure.
  - Attrition is evenly distributed through the year.
```

A test asserts that identical inputs always produce identical outputs.
