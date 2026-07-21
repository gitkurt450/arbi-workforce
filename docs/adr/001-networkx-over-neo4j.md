# ADR 001 — NetworkX instead of Neo4j

**Status:** Accepted

## Context

The platform answers questions that require traversing relationships:
*who could replace this manager*, *which managers are overloaded*, *who holds
the rarest skills*. These need two or more hops, which is awkward in SQL.

A graph database is the conventional answer. Neo4j is the conventional choice.

## Decision

Use **NetworkX** — an in-process Python graph library — rather than a graph
database server.

## Reasoning

The graph is 4,114 nodes and 38,384 edges. It rebuilds from the mart in
**0.2 seconds** and fits comfortably in memory.

Neo4j would add a server to install, secure, back up, monitor and version —
without providing any capability this graph needs. Query performance is not a
constraint at this size; correctness and clarity are.

## Consequences accepted

- **The graph is rebuilt on every process start.** Acceptable at 0.2s; would
  not be at 100× the size.
- **No persistence, no concurrent writers.** The graph is derived state, not a
  source of truth — it can always be rebuilt from the mart.
- **No Cypher.** Traversals are written in Python, which is more verbose for
  complex patterns.
- **This decision reverses if scale changes.** Beyond roughly a million nodes,
  or once multiple applications need shared graph access, a graph database
  becomes the right answer.

## Alternatives considered

**Neo4j** — rejected as operational overhead disproportionate to the problem.

**Recursive SQL** — viable for the reporting hierarchy, but succession matching
(role → required skills → employees holding them → readiness) becomes an
unreadable pile of joins.
