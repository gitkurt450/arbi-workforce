"""
orchestrator.py — planning, gap-checking and critique (Layer 5c).

WHAT THIS IS, AND WHAT IT IS NOT

Not an agent framework. There are no tools, no memory, no autonomous loop, and
no agent decides what to do next. Control flow is ordinary code:

    question
      → plan          is this one question or several?
      → assemble      the existing Evidence Engine, once per sub-question
      → merge         one package, evidence renumbered, duplicates dropped
      → gap check     does the evidence actually cover what was asked?
      → answer        the existing LLM Gateway
      → validate      the existing figure check
      → critique      does the reasoning hold?

The loop is bounded at two assembly rounds and cannot recurse. A pipeline whose
shape is visible in code can be reasoned about; one that emerges from agents
negotiating cannot.

WHY THESE THREE ROLES

Each fills a gap that was identified and documented, not invented to justify
the architecture:

**Planner.** "Why is attrition high in IT Internal and what should we do?" was
classified as a single intent and served by one collector. It is three
questions.

**Gap checker.** "Is our pay competitive enough to keep people?" resolved to
compensation alone. It needs retention too, and the engine had no way to notice
its evidence was thin and fetch more.

**Critic.** The answer validator checks figures against evidence. It does not
check whether the answer addresses the question, or whether cause has been
inferred from correlation. That limitation is stated in the README; this is
what closes it.

DEGRADATION

Every stage falls back to the behaviour that existed before it. Planner fails →
one question, as before. Gap check fails → answer from what was gathered.
Critic fails → answer shown without critique. Nothing here can prevent an
answer being produced.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from backend.evidence.evidence import Evidence, EvidencePackage

MAKS_SUB_PERTANYAAN = 3
MAKS_PUTARAN = 2


# ---------------------------------------------------------------- planning
@dataclass
class Rencana:
    """How a question was broken up, and why."""
    pertanyaan_asli: str
    sub_pertanyaan: list[str] = field(default_factory=list)
    majemuk: bool = False
    alasan: str = ""

    def as_dict(self) -> dict:
        return {
            "original": self.pertanyaan_asli,
            "compound": self.majemuk,
            "sub_questions": self.sub_pertanyaan,
            "reason": self.alasan,
        }


# Clauses that usually join two separate questions rather than two parts of
# one. "and what should we do" is a second question; "pay and benefits" is not.
#
# Each pattern uses a lookahead so the question word stays with the clause it
# introduces. An earlier version consumed it, leaving fragments like
# "we do about it?" — which has no subject and cannot be answered alone.
POLA_PEMISAH = [
    r"\band\s+(?=(?:what|why|how|which|who|where|should|can|do|does|is|are)\b)",
    r"\band\s+then\s+",
    r"[;?]\s+(?=[A-Za-z])",
    r"\balso[, ]\s*(?=(?:what|why|how|which|should)\b)",
]

KATA_TANYA = r"\b(what|why|how|which|who|where|when|should|can|is|are|does|do)\b"


class Planner:
    """
    Decides whether a question is really several, and splits it if so.

    Deliberately conservative. Splitting a single question into fragments
    produces several thin answers where one good one was available, which is a
    worse failure than not splitting at all.
    """

    def __init__(self, gateway=None):
        self.gateway = gateway            # optional LLM, for harder cases

    # ------------------------------------------------------------------
    def rencanakan(self, pertanyaan: str) -> Rencana:
        teks = (pertanyaan or "").strip()
        if not teks:
            return Rencana(pertanyaan_asli=teks, sub_pertanyaan=[teks])

        bagian = self._pisah_leksikal(teks)
        if len(bagian) > 1:
            return Rencana(
                pertanyaan_asli=teks,
                sub_pertanyaan=bagian[:MAKS_SUB_PERTANYAAN],
                majemuk=True,
                alasan="two question clauses joined by a conjunction",
            )

        intent = self._intent_ganda(teks)
        if intent:
            return Rencana(
                pertanyaan_asli=teks,
                sub_pertanyaan=intent,
                majemuk=True,
                alasan="the question spans more than one subject area",
            )

        return Rencana(pertanyaan_asli=teks, sub_pertanyaan=[teks],
                       alasan="a single question")

    # ------------------------------------------------------------------
    @staticmethod
    def _pisah_leksikal(teks: str) -> list[str]:
        """Split on conjunctions that introduce a second question."""
        bagian = [teks]
        for pola in POLA_PEMISAH:
            keluar: list[str] = []
            for b in bagian:
                potong = re.split(pola, b, flags=re.I)
                keluar.extend(p for p in potong if p)
            bagian = keluar

        rapi: list[str] = []
        for b in bagian:
            b = b.strip(" ,;?").strip()
            # A fragment without a question word is a clause, not a question.
            if len(b.split()) >= 3 and re.search(KATA_TANYA, b, re.I):
                rapi.append(b if b.endswith("?") else b + "?")

        if len(rapi) < 2:
            return [teks]

        # A later clause often refers back — "what should we do about it" only
        # means something alongside what came before. Carrying the subject
        # forward keeps each sub-question answerable on its own.
        subjek = Planner._subjek(rapi[0])
        keluar = [rapi[0]]
        for b in rapi[1:]:
            if subjek and not any(k in b.lower() for k in subjek.lower().split()):
                b = b.rstrip("?") + f" — regarding {subjek}?"
            keluar.append(b)
        return keluar

    @staticmethod
    def _subjek(pertanyaan: str) -> str:
        """
        The subject of a question, for carrying into later clauses.

        Taken from the metric vocabulary rather than parsed, so the planner
        stays aligned with what the platform can actually answer.
        """
        try:
            from backend.evidence.engine import POLA_MAKSUD
        except Exception:                            # noqa: BLE001
            return ""

        rendah = pertanyaan.lower()
        cocok = [k for kunci in POLA_MAKSUD.values() for k in kunci
                 if re.search(rf"\b{re.escape(k)}", rendah)]
        return max(cocok, key=len) if cocok else ""

    @staticmethod
    def _intent_ganda(teks: str) -> list[str]:
        """
        Detect a question spanning two subject areas.

        Uses the same keyword scores the classifier already computes, so the
        planner and the classifier cannot disagree about what a question is
        about.
        """
        try:
            from backend.evidence.engine import POLA_MAKSUD
        except Exception:                            # noqa: BLE001
            return []

        rendah = teks.lower()
        skor: dict[str, int] = {}
        for maksud, kunci in POLA_MAKSUD.items():
            if maksud == "ikhtisar":
                continue
            n = sum(1 for k in kunci if re.search(rf"\b{re.escape(k)}", rendah))
            if n:
                skor[maksud] = n

        if len(skor) < 2:
            return []

        urut = sorted(skor.items(), key=lambda x: -x[1])
        teratas, kedua = urut[0], urut[1]
        # Only split when the second subject is genuinely present, not a
        # single incidental keyword against a dominant one.
        if kedua[1] < teratas[1] or kedua[1] < 2:
            return []

        return [f"{teks} (focusing on {m})" for m, _ in urut[:2]]


# ------------------------------------------------------------- gap checking
@dataclass
class Kesenjangan:
    tertutup: bool
    hilang: list[str] = field(default_factory=list)
    catatan: str = ""

    def as_dict(self) -> dict:
        return {"covered": self.tertutup, "missing": self.hilang,
                "note": self.catatan}


class GapChecker:
    """
    Asks whether the assembled evidence actually covers the question.

    Rule-based rather than model-based: it looks for subject areas named in the
    question that produced no evidence. That is checkable, cheap, and cannot
    hallucinate a gap that is not there.
    """

    def periksa(self, pertanyaan: str, paket: EvidencePackage) -> Kesenjangan:
        if paket.kosong:
            return Kesenjangan(False, ["any evidence at all"],
                               "nothing was assembled")

        try:
            from backend.evidence.engine import POLA_MAKSUD
        except Exception:                            # noqa: BLE001
            return Kesenjangan(True)

        rendah = pertanyaan.lower()
        diminta = {m for m, kunci in POLA_MAKSUD.items()
                   if m != "ikhtisar"
                   and sum(1 for k in kunci
                           if re.search(rf"\b{re.escape(k)}", rendah)) >= 2}

        if not diminta:
            return Kesenjangan(True, catatan="no specific subject area named")

        # Which subjects the gathered evidence actually speaks to, judged by
        # the metric names present.
        sumber = " ".join(e.sumber for e in paket.bukti).lower()
        tertutup = {m for m, kunci in POLA_MAKSUD.items()
                    if any(re.search(rf"\b{re.escape(k)}", sumber)
                           for k in kunci)}

        hilang = sorted(diminta - tertutup)
        if not hilang:
            return Kesenjangan(True, catatan=f"covers {', '.join(sorted(diminta))}")

        return Kesenjangan(
            False, hilang,
            f"the question asks about {', '.join(hilang)}, "
            f"which the assembled evidence does not address",
        )


# ----------------------------------------------------------------- critique
@dataclass
class Kritik:
    temuan: list[str] = field(default_factory=list)
    sumber: str = "rules"

    @property
    def bersih(self) -> bool:
        return not self.temuan

    def as_dict(self) -> dict:
        return {"clean": self.bersih, "findings": self.temuan,
                "source": self.sumber}


# Language that asserts cause. The evidence in this platform is almost entirely
# associational, so any of these words is worth a second look.
POLA_SEBAB = [
    (r"\bbecause\b", "asserts a cause"),
    (r"\bdue to\b", "asserts a cause"),
    (r"\bcaused? by\b", "asserts a cause"),
    (r"\bdrives?\b", "asserts a cause"),
    (r"\bleads? to\b", "asserts a cause"),
    (r"\bresults? in\b", "asserts a cause"),
    (r"\bexplains?\b", "asserts a cause"),
    (r"\btherefore\b", "asserts a consequence"),
]

POLA_KEPASTIAN = [
    (r"\bwill (?:reduce|increase|improve|prevent|save)\b", "predicts an outcome"),
    (r"\bguarantees?\b", "claims certainty"),
    (r"\bproves?\b", "claims proof"),
    (r"\bclearly shows?\b", "overstates the evidence"),
]


class Critic:
    """
    Checks the reasoning, which the figure validator does not.

    Three things it looks for, each one a mistake this platform's own data
    makes easy: inferring cause from association, presenting an assumption as a
    finding, and answering a question that was not asked.

    Findings are shown to the reader alongside the answer. They are not used to
    silently rewrite it — a reader who can see the objection is better served
    than one handed a quietly corrected answer.
    """

    def __init__(self, gateway=None):
        self.gateway = gateway

    def periksa(self, pertanyaan: str, jawaban: str,
                paket: EvidencePackage) -> Kritik:
        temuan: list[str] = []
        rendah = jawaban.lower()

        # Which evidence the answer actually used. Checking against the whole
        # package produced false positives: a warning about fictional documents
        # fired on answers that never quoted one, simply because the package
        # happened to contain some.
        disitir = set(re.findall(r"\[(E\d+)", jawaban))
        dipakai = [e for e in paket.bukti if e.id in disitir] or list(paket.bukti)

        # --- cause asserted from associational evidence ---
        for pola, jenis in POLA_SEBAB:
            m = re.search(pola, rendah)
            if m:
                temuan.append(
                    f"The answer {jenis} (\"{m.group(0)}\"). The evidence here "
                    f"is associational — it shows what occurred together, not "
                    f"what produced what."
                )
                break

        # --- certainty the evidence cannot support ---
        for pola, jenis in POLA_KEPASTIAN:
            m = re.search(pola, rendah)
            if m:
                temuan.append(
                    f"The answer {jenis} (\"{m.group(0)}\"). Nothing in the "
                    f"evidence supports a claim about what will happen."
                )
                break

        # --- assumption presented as measurement ---
        asumsi = [e for e in dipakai
                  if "assumption" in (e.catatan or "").lower()
                  or "ASUMSI" in (e.catatan or "")]
        if asumsi:
            disebut = any(k in rendah for k in
                          ("assum", "estimate", "based on", "convention"))
            if not disebut:
                nama = ", ".join(sorted({e.sumber for e in asumsi})[:2])
                temuan.append(
                    f"The answer uses figures resting on stated assumptions "
                    f"({nama}) without saying so."
                )

        # --- fictional documents quoted without the label ---
        dokumen = [e for e in dipakai if e.lapisan == "dokumen"]
        if dokumen and "fictional" not in rendah:
            temuan.append(
                "A policy document is quoted without noting that these "
                "documents are fictional."
            )

        # --- the question was not addressed ---
        if paket.kosong and len(jawaban.split()) > 60:
            temuan.append(
                "A long answer was produced from an empty evidence package."
            )

        return Kritik(temuan=temuan, sumber="rules")


# ------------------------------------------------------------- orchestration
@dataclass
class HasilOrkestrasi:
    pertanyaan: str
    jawaban: object                       # Jawaban from the gateway
    rencana: Rencana
    kesenjangan: Kesenjangan
    kritik: Kritik
    putaran: int = 1
    catatan: list[str] = field(default_factory=list)

    @property
    def paket(self):
        return getattr(self.jawaban, "paket", None)

    def as_dict(self) -> dict:
        return {
            "question": self.pertanyaan,
            "rounds": self.putaran,
            "plan": self.rencana.as_dict(),
            "coverage": self.kesenjangan.as_dict(),
            "critique": self.kritik.as_dict(),
            "notes": self.catatan,
        }


class Orchestrator:
    """The pipeline. Ordinary code; the model is consulted, never in charge."""

    def __init__(self, gateway=None):
        self._gateway = gateway
        self.planner = Planner(gateway)
        self.gap = GapChecker()
        self.critic = Critic(gateway)

    @property
    def gateway(self):
        if self._gateway is None:
            from backend.reasoning.gateway import get_gateway
            self._gateway = get_gateway()
        return self._gateway

    # ------------------------------------------------------------------
    def tanya(self, pertanyaan: str) -> HasilOrkestrasi:
        catatan: list[str] = []

        # ---- 1. plan ----
        try:
            rencana = self.planner.rencanakan(pertanyaan)
        except Exception as e:                       # noqa: BLE001
            catatan.append(f"planner failed, treating as one question: {str(e)[:70]}")
            rencana = Rencana(pertanyaan_asli=pertanyaan,
                              sub_pertanyaan=[pertanyaan])

        # ---- 2. assemble ----
        paket = self._rakit(rencana.sub_pertanyaan, pertanyaan)
        putaran = 1

        # ---- 3. gap check, one extra round at most ----
        try:
            kesenjangan = self.gap.periksa(pertanyaan, paket)
        except Exception as e:                       # noqa: BLE001
            catatan.append(f"gap check failed: {str(e)[:70]}")
            kesenjangan = Kesenjangan(True)

        if not kesenjangan.tertutup and kesenjangan.hilang and putaran < MAKS_PUTARAN:
            tambahan = [f"{pertanyaan} (focusing on {m})"
                        for m in kesenjangan.hilang[:2]]
            paket = self._rakit(rencana.sub_pertanyaan + tambahan, pertanyaan)
            putaran += 1
            catatan.append(
                "evidence was thin on "
                + ", ".join(kesenjangan.hilang)
                + " — a second assembly round was run"
            )
            try:
                kesenjangan = self.gap.periksa(pertanyaan, paket)
            except Exception:                        # noqa: BLE001
                pass

        # ---- 4. answer ----
        jawaban = self.gateway.jawab(paket)

        # ---- 5. critique ----
        try:
            kritik = self.critic.periksa(pertanyaan, jawaban.teks, paket)
        except Exception as e:                       # noqa: BLE001
            catatan.append(f"critic failed: {str(e)[:70]}")
            kritik = Kritik()

        return HasilOrkestrasi(
            pertanyaan=pertanyaan, jawaban=jawaban, rencana=rencana,
            kesenjangan=kesenjangan, kritik=kritik,
            putaran=putaran, catatan=catatan,
        )

    # ------------------------------------------------------------------
    def _rakit(self, sub: list[str], asli: str) -> EvidencePackage:
        """Run each sub-question through the existing engine, then merge."""
        from backend.evidence.engine import get_engine

        engine = get_engine()
        paket_list = []
        for s in sub:
            try:
                paket_list.append(engine.rakit(s))
            except Exception:                        # noqa: BLE001
                continue

        if not paket_list:
            return EvidencePackage(pertanyaan=asli, maksud="tidak_dikenali")
        if len(paket_list) == 1:
            return paket_list[0]
        return self.gabung(paket_list, asli)

    @staticmethod
    def gabung(paket_list: list[EvidencePackage], asli: str) -> EvidencePackage:
        """
        Merge packages into one, renumbering evidence and dropping duplicates.

        Deduplication is by metric name: sub-questions overlap by design, and a
        package listing the same figure three times under different IDs would
        make the citations meaningless.
        """
        maksud = "+".join(sorted({p.maksud for p in paket_list}))
        keluar = EvidencePackage(pertanyaan=asli, maksud=maksud)

        terlihat: set[str] = set()
        nomor = 1
        for p in paket_list:
            for e in p.bukti:
                kunci = f"{e.sumber}|{e.pernyataan}"
                if kunci in terlihat:
                    continue
                terlihat.add(kunci)
                keluar.tambah(Evidence(
                    id=f"E{nomor}", pernyataan=e.pernyataan, nilai=e.nilai,
                    sumber=e.sumber, lapisan=e.lapisan, jenis=e.jenis,
                    grain=e.grain, aditivitas=e.aditivitas, catatan=e.catatan,
                    keyakinan=e.keyakinan, berkas_asal=e.berkas_asal,
                    kualitas=e.kualitas, punya_rincian=e.punya_rincian,
                ))
                nomor += 1
            for s in p.sumber_tidak_tersedia:
                if s not in keluar.sumber_tidak_tersedia:
                    keluar.tandai_tidak_tersedia(s, "")

        return keluar


_orchestrator: Orchestrator | None = None


def get_orchestrator() -> Orchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = Orchestrator()
    return _orchestrator


def reset_orchestrator() -> None:
    global _orchestrator
    _orchestrator = None
