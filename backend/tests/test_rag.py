"""
test_rag.py — retrieval over policy documents.

Three things matter here, in order of importance:

  1. Fictional documents are labelled as fictional, everywhere they appear.
  2. Retrieval declines rather than returning the least irrelevant paragraph.
  3. Sections are large enough to answer a question on their own.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from backend.knowledge.rag import (
    POLICY_DIR,
    Chunk,
    DocumentIndex,
    muat_dokumen,
    perluas,
    tokenise,
)

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def index():
    return DocumentIndex().bangun()


# ================================================== honesty about the corpus
def test_every_document_declares_itself_fictional():
    """
    The single most important property here. A plausible-looking policy
    quotation is exactly what a reader would otherwise take at face value.
    """
    berkas = list(POLICY_DIR.glob("*.md"))
    assert len(berkas) >= 8, f"expected a corpus, found {len(berkas)} files"

    for f in berkas:
        isi = f.read_text(encoding="utf-8")
        assert "FICTIONAL" in isi, f"{f.name} does not declare itself fictional"
        assert isi.lstrip().startswith("<!--"), (
            f"{f.name}: the notice must come first, before any content"
        )


def test_chunks_carry_the_fictional_flag():
    for c in muat_dokumen()[:5]:
        assert c.as_dict()["fictional"] is True


def test_banner_is_stripped_from_retrievable_text():
    """The notice is metadata; quoting it back would be noise."""
    for c in muat_dokumen():
        assert "FICTIONAL DOCUMENT" not in c.text
        assert "<!--" not in c.text


# ============================================================== chunking
def test_sections_are_substantial_enough_to_answer_with():
    """
    Regression: two-line sections outranked the tables that actually explained
    the rule, because BM25 normalises by length. Short sections are now merged
    into the clause they qualify.
    """
    c = muat_dokumen()
    assert c, "no documents loaded"
    pendek = [x for x in c if len(x.token) < 12]
    assert len(pendek) <= len(c) * 0.1, (
        f"{len(pendek)} of {len(c)} sections are very short — they will win on "
        f"brevity rather than relevance"
    )


def test_every_chunk_can_cite_itself():
    for c in muat_dokumen():
        assert c.doc_title and c.heading
        assert "—" in c.citation
        assert c.source_file.startswith("data/policies/")


# ============================================================== retrieval
@pytest.mark.parametrize("pertanyaan, dokumen_diharapkan", [
    ("what is our policy on promotion readiness?", "promotion"),
    ("how is attrition calculated?", "retention"),
    ("can I work from another country?", "flexible"),
    ("what does the policy say about compa-ratio?", "compensation"),
    ("how are succession candidates identified?", "succession"),
    ("what happens to my personal data?", "data-and-privacy"),
])
def test_retrieval_finds_the_right_document(index, pertanyaan, dokumen_diharapkan):
    hasil = index.cari(pertanyaan, batas=3)
    assert hasil, f"nothing retrieved for: {pertanyaan}"
    teratas = [h.chunk.doc_id for h in hasil]
    assert any(dokumen_diharapkan in d for d in teratas), (
        f"expected a {dokumen_diharapkan} document, got {teratas}"
    )


@pytest.mark.parametrize("pertanyaan", [
    "what is the capital of France?",
    "how do I make a soufflé",
    "asdfghjkl",
])
def test_retrieval_declines_rather_than_guesses(index, pertanyaan):
    """
    Returning the least irrelevant paragraph is worse than returning nothing:
    it implies the corpus covers something it does not.
    """
    assert index.cari(pertanyaan) == []


def test_results_are_ordered_by_score(index):
    hasil = index.cari("promotion and pay review", batas=5)
    skor = [h.skor for h in hasil]
    assert skor == sorted(skor, reverse=True)


def test_matched_terms_are_reported(index):
    """
    A lexical match can explain itself, which a similarity score cannot. That
    explainability is part of why it was chosen here.
    """
    hasil = index.cari("compa-ratio", batas=1)
    assert hasil
    assert hasil[0].istilah_cocok
    assert "compa-ratio" in " ".join(hasil[0].istilah_cocok)


def test_synonyms_bridge_question_and_policy_vocabulary(index):
    """People ask about quitting; policies are written about resignation."""
    assert "resign" in perluas(tokenise("someone quits"))
    hasil = index.cari("what happens when someone quits?", batas=3)
    assert any("retention" in h.chunk.doc_id for h in hasil)


def test_index_statistics():
    st = DocumentIndex().bangun().statistik()
    assert st["documents"] >= 8
    assert st["sections"] >= 30
    assert st["vocabulary"] > 300


def test_empty_corpus_is_handled(tmp_path):
    idx = DocumentIndex().bangun(muat_dokumen(tmp_path))
    assert idx.cari("anything") == []
    assert idx.statistik()["documents"] == 0


# ================================================= integration as evidence
def test_policy_evidence_is_capped_and_labelled():
    """
    Fictional evidence must never carry the confidence of a measured figure,
    and must say what it is at the point of use.
    """
    from backend.evidence.engine import EvidenceEngine
    from backend.data_platform.cache import TTLCache
    from backend.repositories.repositories import Repositories
    from backend.services.services import Services
    from backend.tests.test_services import SemanticTiruan

    eng = EvidenceEngine(Services.buat(Repositories.buat(SemanticTiruan()), TTLCache()))
    paket = eng.rakit("what is our policy on promotion readiness?")

    dokumen = [e for e in paket.bukti if e.lapisan == "dokumen"]
    assert dokumen, "policy questions should retrieve documents"
    for e in dokumen:
        assert e.keyakinan <= 0.5, "fictional evidence must not look authoritative"
        assert "FICTIONAL" in e.catatan
        assert e.berkas_asal and e.berkas_asal[0].startswith("data/policies/")


def test_out_of_scope_question_still_yields_nothing():
    from backend.evidence.engine import EvidenceEngine
    from backend.data_platform.cache import TTLCache
    from backend.repositories.repositories import Repositories
    from backend.services.services import Services
    from backend.tests.test_services import SemanticTiruan

    eng = EvidenceEngine(Services.buat(Repositories.buat(SemanticTiruan()), TTLCache()))
    assert eng.rakit("what is the capital of France?").kosong
