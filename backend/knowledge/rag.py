"""
rag.py — retrieval over policy documents (Layer 4d).

WHAT THIS ADDS

Every other evidence source in this platform produces a number. Documents
produce a *rule*: what the organisation says it does, as opposed to what the
data shows it did. Questions like "what is our policy on promotion?" had no
answer at all before this.

The two kinds of evidence are more useful together than apart. Attrition of
13.1% is a fact; the retention policy stating that a compa-ratio below 0.85
must be corrected within two review cycles is a commitment. Where the two
disagree, that gap is itself the finding.

WHY LEXICAL RETRIEVAL RATHER THAN EMBEDDINGS

The corpus is ten documents, roughly sixty sections, on clearly distinct
topics. BM25 handles that well, needs no model download, no vector store and no
inference at query time — and, unlike a similarity score, it can explain
exactly which terms caused a match.

The trade-off is real and worth stating: a question phrased entirely in
different vocabulary from the document will retrieve poorly. "What happens when
someone quits" will not match a section that only ever says "resignation".
Synonyms are handled by a small expansion table rather than by understanding.

At a few hundred documents, or a corpus where vocabulary varies widely, dense
retrieval becomes the right answer. That is not this corpus.

EVERYTHING RETRIEVED IS FICTIONAL

These documents were written for the demo. Every citation carries that label,
in the evidence package and on screen, because a plausible-looking policy
quotation is exactly the kind of thing a reader might otherwise take at face
value.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POLICY_DIR = ROOT / "data" / "policies"

# Words carrying no discriminating power in a corpus of HR policies. Kept short
# deliberately — an over-eager stop list removes terms that matter here, and
# "management" is a real topic even though it looks generic.
STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "of", "to", "in", "on", "at",
    "for", "with", "by", "from", "as", "is", "are", "was", "were", "be", "been",
    "being", "it", "its", "this", "that", "these", "those", "we", "our", "us",
    "they", "their", "them", "he", "she", "his", "her", "you", "your", "i",
    "not", "no", "do", "does", "did", "have", "has", "had", "will", "would",
    "can", "could", "should", "may", "might", "must", "shall", "there", "than",
    "then", "so", "such", "any", "all", "each", "which", "what", "when", "how",
    "where", "who", "whom", "why", "about", "into", "over", "under", "more",
    "most", "other", "some", "only", "own", "same", "very", "just", "also",
    # Added after retrieval put a promotion clause at the top of a question
    # about resignation, on the strength of the word "someone".
    "someone", "anyone", "another", "handle", "within", "between", "both",
    "where", "whether", "before", "after", "during", "while", "against",
    "following", "including", "per", "one", "two", "three", "cent",
}

# A few pairs where the vocabulary genuinely differs between how people ask and
# how policies are written. This is a patch over lexical matching, not a
# substitute for understanding, and it is deliberately small.
SINONIM = {
    "quit": ["resign", "resignation", "leave", "leaving", "departure"],
    "quits": ["resign", "resignation", "departure"],
    "fired": ["dismissal", "termination", "underperformance"],
    "raise": ["salary", "compensation", "pay", "adjustment"],
    "wage": ["salary", "compensation", "pay"],
    "wfh": ["remote", "flexible", "home"],
    "promotion": ["promotion", "progression", "readiness"],
    "training": ["development", "learning", "programme", "capability"],
    "hiring": ["recruitment", "requisition", "selection"],
    "privacy": ["data", "personal", "retention", "confidential"],
}


def tokenise(teks: str) -> list[str]:
    """Lowercase, split on non-letters, drop stopwords and single characters."""
    kata = re.findall(r"[a-z][a-z0-9-]*", teks.lower())
    return [k for k in kata if k not in STOPWORDS and len(k) > 1]


def perluas(kata: list[str]) -> list[str]:
    """Add synonyms for terms where question and policy vocabulary differ."""
    keluar = list(kata)
    for k in kata:
        keluar.extend(SINONIM.get(k, []))
    return keluar


# ---------------------------------------------------------------- documents
@dataclass
class Chunk:
    """
    One section of one policy document.

    Sections are the natural unit here: policy documents are written as
    self-contained clauses under headings, so a heading plus its body answers a
    question without needing its neighbours. Splitting by character count would
    cut through the middle of a rule.
    """
    doc_id: str
    doc_title: str
    heading: str
    text: str
    urutan: int
    token: list[str] = field(default_factory=list, repr=False)

    @property
    def citation(self) -> str:
        return f"{self.doc_title} — {self.heading}"

    @property
    def source_file(self) -> str:
        return f"data/policies/{self.doc_id}"

    def as_dict(self) -> dict:
        return {
            "doc_id": self.doc_id,
            "doc_title": self.doc_title,
            "heading": self.heading,
            "citation": self.citation,
            "source_file": self.source_file,
            "text": self.text,
            "fictional": True,
        }


def _buang_banner(teks: str) -> str:
    """Strip the HTML comment marking the document as fictional."""
    return re.sub(r"<!--.*?-->", "", teks, flags=re.S).strip()


def muat_dokumen(direktori: Path | None = None) -> list[Chunk]:
    """Read every policy file and split it into sections."""
    d = direktori or POLICY_DIR
    if not d.exists():
        return []

    potongan: list[Chunk] = []
    for berkas in sorted(d.glob("*.md")):
        isi = _buang_banner(berkas.read_text(encoding="utf-8"))
        baris = isi.split("\n")

        judul = berkas.stem.replace("-", " ").title()
        if baris and baris[0].startswith("# "):
            judul = baris[0][2:].strip()
            baris = baris[1:]

        heading = "Overview"
        buffer: list[str] = []
        urutan = 0

        # A section shorter than this carries too little to stand alone, and —
        # because BM25 normalises by length — would otherwise outrank a fuller
        # section that answers the question better. A two-line "Transparency"
        # clause was beating the "Pay structure" table that actually explains
        # compa-ratio.
        MIN_TOKEN = 18
        tertunda: list[Chunk] = []

        def simpan() -> None:
            nonlocal urutan, buffer
            teks = "\n".join(buffer).strip()
            buffer = []
            if len(teks) < 30:
                return

            token = tokenise(f"{judul} {heading} {teks}")
            baru = Chunk(doc_id=berkas.name, doc_title=judul, heading=heading,
                         text=teks, urutan=urutan, token=token)

            # Merge a short section into the one before it, keeping the earlier
            # heading — a clause belongs with the rule it qualifies.
            if len(token) < MIN_TOKEN and tertunda:
                sebelum = tertunda[-1]
                sebelum.text = f"{sebelum.text}\n\n**{heading}**\n{teks}"
                sebelum.token = tokenise(
                    f"{judul} {sebelum.heading} {heading} {sebelum.text}")
                return

            tertunda.append(baru)
            urutan += 1

        for b in baris:
            if b.startswith("## "):
                simpan()
                heading = b[3:].strip()
            else:
                buffer.append(b)
        simpan()
        potongan.extend(tertunda)

    return potongan


# ----------------------------------------------------------------- BM25
@dataclass
class Hasil:
    chunk: Chunk
    skor: float
    istilah_cocok: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {**self.chunk.as_dict(),
                "score": round(self.skor, 3),
                "matched_terms": self.istilah_cocok}


class DocumentIndex:
    """
    BM25 over policy sections.

    Implemented directly rather than pulled in as a dependency: it is forty
    lines, the parameters matter and are worth seeing, and the same reasoning
    applies as with the knowledge graph — a library that adds no capability at
    this scale adds only an upgrade path to maintain.
    """

    def __init__(self, k1: float = 1.5, b: float = 0.55):
        self.k1 = k1          # term-frequency saturation
        # Length normalisation, lowered from the usual 0.75. Policy sections
        # vary from a single clause to a full table, and at 0.75 the shortest
        # ones won on brevity rather than relevance.
        self.b = b
        self.chunks: list[Chunk] = []
        self.df: Counter = Counter()
        self.panjang_rata: float = 0.0
        self._terbangun = False

    def bangun(self, chunks: list[Chunk] | None = None) -> "DocumentIndex":
        self.chunks = chunks if chunks is not None else muat_dokumen()
        if not self.chunks:
            self._terbangun = True
            return self

        self.df = Counter()
        for c in self.chunks:
            for t in set(c.token):
                self.df[t] += 1
        self.panjang_rata = sum(len(c.token) for c in self.chunks) / len(self.chunks)
        self._terbangun = True
        return self

    def _idf(self, istilah: str) -> float:
        n = len(self.chunks)
        df = self.df.get(istilah, 0)
        # Robertson-Sparck Jones IDF, floored so a term appearing everywhere
        # contributes nothing rather than a negative score.
        return max(0.0, math.log(1 + (n - df + 0.5) / (df + 0.5)))

    def cari(self, pertanyaan: str, batas: int = 4,
             ambang: float = 0.5) -> list[Hasil]:
        """
        Sections most relevant to a question.

        `ambang` matters as much as `batas`: a question about something these
        documents do not cover should return nothing, not the least irrelevant
        paragraph available.
        """
        if not self._terbangun:
            self.bangun()
        if not self.chunks:
            return []

        istilah = perluas(tokenise(pertanyaan))
        if not istilah:
            return []

        hasil: list[Hasil] = []
        for c in self.chunks:
            tf = Counter(c.token)
            panjang = len(c.token) or 1
            skor = 0.0
            cocok: list[str] = []

            for t in set(istilah):
                f = tf.get(t, 0)
                if not f:
                    continue
                idf = self._idf(t)
                norm = f * (self.k1 + 1) / (
                    f + self.k1 * (1 - self.b + self.b * panjang / self.panjang_rata)
                )
                skor += idf * norm
                cocok.append(t)

            if skor > ambang:
                hasil.append(Hasil(chunk=c, skor=skor,
                                   istilah_cocok=sorted(set(cocok))[:6]))

        hasil.sort(key=lambda h: -h.skor)
        return hasil[:batas]

    # ------------------------------------------------------------ metadata
    def statistik(self) -> dict:
        if not self._terbangun:
            self.bangun()
        dokumen = {c.doc_id for c in self.chunks}
        return {
            "documents": len(dokumen),
            "sections": len(self.chunks),
            "vocabulary": len(self.df),
            "avg_section_tokens": round(self.panjang_rata, 1),
        }

    def daftar_dokumen(self) -> list[dict]:
        if not self._terbangun:
            self.bangun()
        keluar: dict[str, dict] = {}
        for c in self.chunks:
            d = keluar.setdefault(c.doc_id, {
                "doc_id": c.doc_id, "title": c.doc_title,
                "sections": 0, "source_file": c.source_file, "fictional": True,
            })
            d["sections"] += 1
        return sorted(keluar.values(), key=lambda x: x["title"])


_index: DocumentIndex | None = None


def get_index() -> DocumentIndex:
    global _index
    if _index is None:
        _index = DocumentIndex().bangun()
    return _index


def reset_index() -> None:
    global _index
    _index = None
