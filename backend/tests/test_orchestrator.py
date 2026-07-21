"""
test_orchestrator.py — planning, gap-checking and critique.

The pipeline sits above machinery that already worked. Two properties matter
more than any individual behaviour:

  1. **It never prevents an answer.** Every stage falls back to what existed
     before it. A failing planner means one question, as before.
  2. **It does not silently rewrite.** The critique is shown to the reader, not
     used to correct the answer behind their back.
"""
from __future__ import annotations

import pytest

from backend.evidence.evidence import Evidence, EvidencePackage
from backend.reasoning.orchestrator import (
    Critic,
    GapChecker,
    Orchestrator,
    Planner,
)


@pytest.fixture
def paket():
    p = EvidencePackage(pertanyaan="What does turnover cost us?", maksud="retensi")
    p.tambah(Evidence(id="E1", pernyataan="Voluntary attrition", nilai=0.131,
                      sumber="voluntary_attrition", lapisan="mart",
                      jenis="skalar", grain="organisation"))
    p.tambah(Evidence(id="E2", pernyataan="Cost of attrition", nilai=46_900_318,
                      sumber="attrition_cost_total", lapisan="mart",
                      jenis="skalar", grain="organisation",
                      catatan="EVERY component comes from ASSUMPTIONS."))
    p.tambah(Evidence(id="E3", pernyataan="Policy: Retention", nilai="Text.",
                      sumber="policy:retention-and-exit.md", lapisan="dokumen",
                      jenis="turunan", grain="policy section", keyakinan=0.5,
                      catatan="FICTIONAL DOCUMENT"))
    return p


# =============================================================== planning
@pytest.mark.parametrize("pertanyaan", [
    "Who is at risk of leaving?",
    "What does turnover cost us?",
    "Show me pay and benefits by department",
])
def test_single_questions_are_left_alone(pertanyaan):
    """
    Splitting one question into fragments yields several thin answers where one
    good one was available — a worse failure than not splitting.
    """
    r = Planner().rencanakan(pertanyaan)
    assert not r.majemuk
    assert r.sub_pertanyaan == [pertanyaan]


@pytest.mark.parametrize("pertanyaan", [
    "Why is attrition high in IT Internal and what should we do about it?",
    "What skills are we missing and should we train or hire?",
])
def test_compound_questions_are_split(pertanyaan):
    r = Planner().rencanakan(pertanyaan)
    assert r.majemuk
    assert len(r.sub_pertanyaan) >= 2


def test_split_fragments_keep_their_subject():
    """
    Regression: the split consumed the question word and left "we do about
    it?" — a fragment with no subject, which cannot be answered alone.
    """
    r = Planner().rencanakan(
        "Why is attrition high and what should we do about it?")
    for s in r.sub_pertanyaan:
        assert len(s.split()) >= 4, f"fragment too thin: {s}"
        assert s.rstrip().endswith("?")
    # The second clause must carry enough context to stand alone.
    assert "attrition" in " ".join(r.sub_pertanyaan[1:]).lower()


def test_planner_never_returns_nothing():
    for q in ("", "   ", "?"):
        assert Planner().rencanakan(q).sub_pertanyaan


def test_plan_records_its_reasoning():
    r = Planner().rencanakan("Why is attrition high and what should we do?")
    assert r.alasan
    assert "conjunction" in r.alasan or "subject" in r.alasan


# ============================================================ gap checking
def test_empty_package_is_reported_as_uncovered(paket):
    kosong = EvidencePackage(pertanyaan="?", maksud="retensi")
    k = GapChecker().periksa("anything", kosong)
    assert not k.tertutup


def test_covered_question_passes(paket):
    k = GapChecker().periksa("what does attrition and turnover cost us?", paket)
    assert k.tertutup


def test_missing_subject_area_is_named():
    """The check must say what is missing, not merely that something is."""
    p = EvidencePackage(pertanyaan="?", maksud="kompensasi")
    p.tambah(Evidence(id="E1", pernyataan="Average salary", nilai=100,
                      sumber="avg_salary_by_department", lapisan="mart",
                      jenis="skalar", grain="department"))
    k = GapChecker().periksa(
        "are our skills and capability gaps being closed by training?", p)
    if not k.tertutup:
        assert k.hilang
        assert k.catatan


# ================================================================ critique
def test_honest_answer_passes(paket):
    k = Critic().periksa(
        "What does turnover cost us?",
        "Attrition is 13.1% [E1] and costs EUR 46.9M [E2], based on stated "
        "assumptions.",
        paket)
    assert k.bersih, k.temuan


def test_cause_asserted_from_associational_evidence(paket):
    k = Critic().periksa(
        "What does turnover cost us?",
        "Attrition is 13.1% [E1] because pay is uncompetitive.",
        paket)
    assert not k.bersih
    assert any("cause" in t.lower() for t in k.temuan)


def test_predicting_an_outcome_is_flagged(paket):
    k = Critic().periksa(
        "What should we do?",
        "Raising pay will reduce attrition by two points [E1].",
        paket)
    assert not k.bersih
    assert any("predict" in t.lower() for t in k.temuan)


def test_assumption_used_without_saying_so(paket):
    k = Critic().periksa(
        "What does turnover cost us?",
        "Turnover costs EUR 46.9M [E2].",
        paket)
    assert not k.bersih
    assert any("assumption" in t.lower() for t in k.temuan)


def test_fictional_document_quoted_without_the_label(paket):
    k = Critic().periksa(
        "What is our retention policy?",
        "The retention policy sets out three cost components [E3].",
        paket)
    assert not k.bersih
    assert any("fictional" in t.lower() for t in k.temuan)


def test_critique_only_considers_cited_evidence(paket):
    """
    Regression: the fictional-document warning fired on answers that never
    quoted one, because the package happened to contain some.
    """
    k = Critic().periksa(
        "What does turnover cost us?",
        "Attrition is 13.1% [E1], based on measured exits.",
        paket)
    assert not any("fictional" in t.lower() for t in k.temuan)


# ============================================================ orchestration
def test_merge_renumbers_and_deduplicates():
    """Sub-questions overlap by design; the same figure must appear once."""
    def buat(qid: str, sumber: str) -> EvidencePackage:
        p = EvidencePackage(pertanyaan=qid, maksud="retensi")
        p.tambah(Evidence(id="E1", pernyataan="Attrition", nilai=0.131,
                          sumber=sumber, lapisan="mart", jenis="skalar",
                          grain="organisation"))
        return p

    gabung = Orchestrator.gabung(
        [buat("a", "voluntary_attrition"),
         buat("b", "voluntary_attrition"),      # duplicate
         buat("c", "headcount")],
        "original")

    assert len(gabung.bukti) == 2, "duplicate evidence was not dropped"
    assert [e.id for e in gabung.bukti] == ["E1", "E2"], "IDs must be sequential"


def test_pipeline_survives_a_failing_planner(monkeypatch):
    """No stage may prevent an answer from being produced."""
    o = Orchestrator()

    def gagal(*a, **kw):
        raise RuntimeError("planner exploded")

    monkeypatch.setattr(o.planner, "rencanakan", gagal)
    hasil = o.tanya("Who is at risk of leaving?")
    assert hasil.jawaban is not None
    assert any("planner failed" in c for c in hasil.catatan)


def test_pipeline_survives_a_failing_critic(monkeypatch):
    o = Orchestrator()

    def gagal(*a, **kw):
        raise RuntimeError("critic exploded")

    monkeypatch.setattr(o.critic, "periksa", gagal)
    hasil = o.tanya("Who is at risk of leaving?")
    assert hasil.jawaban is not None
    assert hasil.kritik.bersih


def test_rounds_are_bounded():
    """
    A loop that cannot terminate is worse than one that gives a thin answer.
    Two assembly rounds at most, always.
    """
    from backend.reasoning.orchestrator import MAKS_PUTARAN
    assert MAKS_PUTARAN == 2

    hasil = Orchestrator().tanya(
        "how do pay and skills and succession and hiring all interact?")
    assert hasil.putaran <= MAKS_PUTARAN


def test_result_serialises_for_inspection():
    hasil = Orchestrator().tanya("Who is at risk of leaving?")
    d = hasil.as_dict()
    for kunci in ("question", "rounds", "plan", "coverage", "critique"):
        assert kunci in d
