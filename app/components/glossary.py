"""
glossary.py — plain-language explanations for data and AI terms.

WHAT GETS EXPLAINED, AND WHAT DOES NOT

Visitors are assumed to know HR. Headcount, attrition, compa-ratio, eNPS,
time-to-fill and succession coverage appear without explanation — a
practitioner reads those faster in their standard form than in any paraphrase.

Data and AI terms are different. Evidence, lineage, non-additive, grain,
hallucination check — these are ours, not theirs, and every one carries a
plain explanation with a concrete example.

The distinction matters: explaining what your audience already knows is
condescending; leaving your own jargon unexplained is careless.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Term:
    term: str
    short: str                  # one line, shown in the tooltip
    example: str = ""           # a concrete case, because abstractions slide off
    detail: str = ""            # extra paragraph, glossary page only


TERMS: dict[str, Term] = {
    "evidence": Term(
        term="Evidence",
        short="A fact used to build this answer, with its source attached.",
        example="Like a footnote you can actually check — click it and you see "
                "the metric, where it came from, and the rows behind it.",
    ),
    "citation": Term(
        term="Citation",
        short="The [E1] marker after a number, pointing to the evidence it came from.",
        example="\"Attrition is 13.1% [E1]\" — E1 tells you exactly which fact "
                "that figure came from.",
    ),
    "lineage": Term(
        term="Lineage",
        short="The path from a number back to the raw file it came from.",
        example="voluntary_attrition → fact_attrition → stg_employees → "
                "raw_employees → data/employees.csv",
        detail="Computed from the pipeline's own build metadata, so it cannot "
               "drift out of date the way a hand-drawn diagram would.",
    ),
    "non-additive": Term(
        term="Non-additive",
        short="This number cannot be added up or averaged across groups.",
        example="Averaging 13% attrition in one team and 8% in another does not "
                "give company attrition — the teams are different sizes. You "
                "need total exits ÷ total headcount.",
    ),
    "additive": Term(
        term="Additive",
        short="This number can safely be summed across groups.",
        example="Exits per department add up to company exits. Rates do not.",
    ),
    "grain": Term(
        term="Grain",
        short="What one row represents.",
        example="One row per employee, or one row per department per quarter. "
                "Mixing grains is how double-counting starts.",
    ),
    "prediction-vs-rule": Term(
        term="Prediction vs rule",
        short="Some figures come from a trained model; others from a formula we wrote.",
        example="Attrition risk is a prediction — it found patterns in history "
                "and can be wrong. Skill gap is a rule — required level minus "
                "actual level, always the same answer.",
        detail="The difference matters because predictions carry uncertainty "
               "that rules do not. This platform labels which is which.",
    ),
    "confidence": Term(
        term="Confidence score",
        short="How complete the evidence behind an answer is.",
        example="0.95 means nearly all expected sources were available. A lower "
                "score means some were missing — the answer is thinner than it looks.",
    ),
    "hallucination-check": Term(
        term="Hallucination check",
        short="Every figure in an AI answer is matched against the evidence it was given.",
        example="If the answer says \"24.7%\" but no evidence contains that "
                "number, the answer is rejected — not shown with a warning, rejected.",
        detail="This is possible because the model only ever sees the evidence "
               "package. Anything not in it was invented.",
    ),
    "synthetic-data": Term(
        term="Synthetic data",
        short="Generated data that behaves like real data but describes nobody.",
        example="The 3,360 employees of Helios Logistics do not exist. The "
                "statistical relationships between tenure, pay and turnover are "
                "realistic; the people are not.",
    ),
    "data-quality": Term(
        term="Data quality",
        short="Automated checks that run every time the data is rebuilt.",
        example="163 checks — unique keys, valid ranges, no orphaned references. "
                "If one fails, the build stops rather than publishing bad data.",
    ),
    "assumption": Term(
        term="Assumption",
        short="A number we chose rather than measured, stated openly.",
        example="Replacement cost is set at 75% of annual salary. That is an "
                "industry convention, not something present in this data — so "
                "it is written down where you can argue with it.",
    ),
    "policy-document": Term(
        term="Policy document",
        short="A written rule, retrieved and quoted alongside the figures.",
        example="Attrition of 13.1% is a fact; the retention policy saying a "
                "pay gap must be corrected within two review cycles is a "
                "commitment. Where the two disagree, that gap is the finding.",
        detail="In this demo the documents are fictional — written to show the "
               "capability, not describing any real organisation. Every "
               "citation says so.",
    ),
    "org-relationships": Term(
        term="Org relationships",
        short="Who reports to whom, who holds which skills, which roles lead where.",
        example="Used to answer questions that need several hops: \"who could "
                "replace this manager, and what are they missing?\"",
    ),
}


def get(key: str) -> Term | None:
    return TERMS.get(key.lower().replace(" ", "-"))


def tooltip(key: str) -> str:
    """Text for a Streamlit `help=` parameter."""
    t = get(key)
    if t is None:
        return ""
    return f"{t.short}\n\n{t.example}" if t.example else t.short


def label(text: str, key: str) -> tuple[str, str]:
    """Return (label, help) — the ⓘ marker Streamlit renders from `help`."""
    return text, tooltip(key)


def all_terms() -> list[Term]:
    return sorted(TERMS.values(), key=lambda t: t.term)
