# ADR 008 — Three roles, not an agent framework

**Status:** Accepted · supersedes an earlier decision to skip this layer

## Context

The Evidence Engine assembles facts and the LLM Gateway turns them into a cited
answer. Both work. An earlier judgement — recorded and now reversed — was that a
multi-agent layer would add moving parts without adding capability.

That was wrong, and testing the engine showed why. Three limitations were
demonstrable:

**Compound questions get one collector.** *"Why is attrition high in IT
Internal and what should we do about it?"* classified as a single intent. It is
three questions.

**One pass, no way to notice thin evidence.** *"Is our pay competitive enough
to keep people?"* resolved to compensation alone. It needs retention too, and
nothing could observe the gap and fetch more.

**Nothing checks the reasoning.** The answer validator matches figures against
evidence. It does not ask whether the answer addresses the question, or whether
cause has been inferred from correlation — a limitation already stated openly
in the README.

## Decision

Add **three named roles** in a fixed pipeline. Not an agent framework.

```
question
  → plan          is this one question or several?
  → assemble      the existing Evidence Engine, once per sub-question
  → merge         one package, renumbered, duplicates dropped
  → gap check     does the evidence cover what was asked?
  → answer        the existing LLM Gateway
  → validate      the existing figure check
  → critique      does the reasoning hold?
```

## Reasoning

Each role closes a gap that was identified before the role was designed. None
was invented to complete a pattern.

**Control flow is code.** No agent decides what happens next, nothing calls
itself, and the loop is bounded at two assembly rounds. A pipeline whose shape
is visible in the source can be reasoned about; one that emerges from agents
negotiating cannot.

**The critique is shown, not applied.** It appears beside the answer rather
than being used to rewrite it. A reader who can see the objection is better
served than one handed a quietly corrected answer — and a system that revises
itself invisibly is exactly what this project argues against.

**Rules before models.** Planning splits on conjunctions and on the classifier's
own keyword scores. Gap checking compares subject areas named in the question
against metric names present in the evidence. Critique matches causal and
predictive language. All three work without a language model, which matters:
every other capability here runs without one, and it would be odd for the layer
that checks the reasoning to be the one that cannot.

## Consequences accepted

**Latency.** Compound questions run the engine two or three times. Single
questions take the direct path, so the common case is unaffected.

**Conservative splitting.** The planner splits only on clear signals. Some
compound questions will be answered as one — a thin answer to a whole question
beats several fragments.

**Rule-based critique misses nuance.** It catches causal language and unstated
assumptions. It will not notice a subtler misreading. An LLM critic could go
further, and the interface is there for it, but the rules are testable and the
model would not be.

**More to fail.** Mitigated by making every stage optional: a failing planner
means one question, a failing critic means an answer without critique. Two tests
enforce that nothing here can prevent an answer.

## Alternatives considered

**A generic agent framework** — tools, memory, an autonomous loop. Rejected:
substantial surface area, non-deterministic control flow, and no capability
these three roles do not already provide.

**An LLM planner** — plausible, and the interface accepts one. Rejected as the
default because the keyword scores it would replace are the same ones the
classifier uses, so a model version could disagree with the classifier about
what a question is about.

**Leaving it out** — the earlier decision. Reversed because the critic closes a
limitation this project had already written down, and leaving a known gap open
while documenting it is weaker than closing it.
