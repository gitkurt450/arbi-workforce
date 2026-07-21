# ADR 003 — Organization risk as a rule, not a model

**Status:** Accepted · supersedes the original trained-model design

## Context

The platform flags departments whose organizational health is below average.
The original design trained a logistic regression for this.

## Decision

Replace the trained model with a **transparent deterministic rule**.

## Reasoning

The trained model scored **1.0 on every metric** — precision, recall, accuracy,
ROC-AUC. In behavioural data, perfect scores are a symptom.

The cause was target leakage: the label was `health < median(health)` and
`health` was also a feature. The model memorised a threshold.

Removing `health` was insufficient — `engagement` correlates 0.76 with it and
`enps` 0.66. Meanwhile `turnover` correlates **0.006** with health, meaning
there was no learnable signal to find in the first place.

With 17 departments, there is also not enough data to train anything
meaningful.

## Consequences accepted

- **No predictive capability for this domain.** The rule describes the present;
  it does not forecast.
- **The threshold is a policy choice.** Currently the median — defensible, but
  a choice, and documented as such.
- **The output shape is unchanged**, so downstream layers were unaffected.

## Wider value

The correlation of 0.006 became evidence elsewhere. A retention option in the
decision layer now carries the note: *"this assumption is weak — the
relationship is not visible in this data (r = 0.006)"*.

A finding in one layer improved honesty in another.
