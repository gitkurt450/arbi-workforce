# ADR 005 — The LLM never touches the database

**Status:** Accepted

## Context

The obvious way to build a natural-language interface over a warehouse is
text-to-SQL: let the model write queries.

## Decision

The LLM receives **only a pre-assembled evidence package**. It has no database
access, no SQL, and no table names.

## Reasoning

Three problems with text-to-SQL, in increasing order of severity:

**Correctness.** A generated query may be syntactically valid and semantically
wrong — averaging a non-additive ratio, or joining at the wrong grain and
inflating every count.

**Governance.** Metric definitions exist so that "attrition" means one thing
everywhere. A model writing its own SQL bypasses that entirely.

**Verifiability.** This is the decisive one. If the model only sees the
evidence package, then **any figure in its answer that is not in that package
was invented** — and that can be checked mechanically.

## Consequences accepted

- **Only pre-defined metrics can be answered.** A genuinely novel question
  requires adding a metric, which is a deliberate act rather than an
  improvisation.
- **Intent classification is keyword-based**, so unusual phrasing may misroute.
  Chosen for auditability: an explicit rule can be inspected and argued with.
- **Answers are narrower than text-to-SQL could produce** — and correspondingly
  more defensible.

## What this enables

```
[ACCEPTED] Honest — all figures from evidence
[REJECTED] Fabricated figures: 24.7%, 892, 19.3%
[REJECTED] Citation E99 does not exist
[REJECTED] No citations — figures cannot be traced
```

Not hoping the model behaves. Checking whether it did.

## Known limit

The validator checks **figures, not reasoning**. An answer can cite correctly
and still confuse correlation with causation. That check remains human work.
