# ADR 006 — DuckDB locally, BigQuery in production

**Status:** Accepted

## Context

Development requires fast, free, repeatable iteration. Production requires a
warehouse that scales and that reviewers recognise.

## Decision

Run the **same dbt project** against DuckDB locally and BigQuery in production,
selected by target.

## Reasoning

DuckDB needs no account, no network and no cost, and rebuilds the full mart in
seconds. That makes it viable to run the entire pipeline dozens of times while
developing.

BigQuery is where the platform actually lives — and being publicly queryable
lets reviewers verify the architecture themselves.

## Consequences accepted

- **SQL must be portable**, which is harder than it sounds. An initial audit
  found **ten categories of DuckDB-specific syntax across seventeen files**,
  including `date_diff` and `date_trunc` whose argument order is *reversed*
  between engines.
- **Nine dispatching macros** now exist for constructs with no shared form.
- **Local results can differ slightly.** `approx_quantile` and
  `APPROX_QUANTILES` use different algorithms, so a heuristic count differs by
  2 out of 3,360. Documented rather than hidden.

## The guard this required

A test scans every `.sql` file in `models/` **and** `tests/`, rejecting eight
forbidden patterns and naming the file, line and correct replacement.

It has caught four separate regressions — including one where the guard itself
had a blind spot: it originally scanned only `models/`, so custom dbt tests
went unchecked until they failed in production.

## Alternatives considered

**BigQuery only** — rejected: slow iteration, and every developer needs cloud
credentials.

**dbt-core with a Postgres dev target** — similar benefit, more setup than
DuckDB, and Postgres is no closer to BigQuery dialect.
