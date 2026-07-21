"""
unggah_github.py — stage the first push as a sequence of coherent commits.

WHY NOT ONE COMMIT

A repository whose entire history is a single "initial commit" tells a reviewer
nothing about how it was built. The same files, grouped into fifteen commits
that follow the actual order of construction, let someone scan the log and see
the shape of the work in ten seconds.

ON HONESTY

Every commit carries today's date. Back-dating them to imply months of work
would be a lie, and an easily detected one — the author dates and commit dates
would agree suspiciously well with nothing else.

Grouping today's import into logical commits is not the same thing. Nothing is
claimed about *when* the work happened; the history describes *what depends on
what*, which is true regardless of dates.

    python scripts/unggah_github.py --dry-run
    python scripts/unggah_github.py
    python scripts/unggah_github.py --push
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REMOTE = "https://github.com/gitkurt450/arbi-workforce.git"

# Order matters: each commit should stand on what came before it. A reviewer
# reading top to bottom sees the platform assembled layer by layer.
#
# Message shape is deliberate — a subject line naming what was added, then a
# body giving the reason and the number that shows it worked. Commits that only
# say what changed are of no use to anyone who was not there.
COMMITS: list[tuple[str, list[str], str]] = [
    (
        "Project scaffolding and synthetic dataset",
        [".gitignore", "dbt_project.yml", "profiles.example.yml",
         "requirements.txt", "pytest.ini", "conftest.py", "data/"],
        """24 CSV files describing a fictional 3,360-person logistics company.

The data is generated, but the relationships in it are not arbitrary: tenure,
pay position and engagement correlate with departure in the way they do in
real workforces, so the analysis downstream has something to find.

profiles.example.yml is committed; profiles.yml is not — it carries the
project ID and connection settings.""",
    ),
    (
        "Portability macros for DuckDB and BigQuery",
        ["macros/"],
        """The same dbt project runs against DuckDB locally and BigQuery in
production, which is only possible if the SQL avoids anything dialect-specific.

An audit found ten categories of DuckDB-only syntax across seventeen files,
including date_diff and date_trunc — whose argument order is reversed between
the two engines. Nine dispatching macros cover the constructs with no shared
form; four other categories were resolved by using what both engines accept.""",
    ),
    (
        "Staging models: typed, named and documented",
        ["models/staging/", "models/intermediate/"],
        """Raw tables are loaded with every column as a string, deliberately, so
the load can never fail on an unexpected value. Type conversion is the staging
layer's job.

Grain is stated at the top of every model. Most double-counting begins with a
join between two tables whose grain nobody wrote down.""",
    ),
    (
        "Star schema marts with 96 data quality tests",
        ["models/marts/", "models/_sources.yml", "tests/"],
        """Dimension and fact tables at stated grain, with tests on every key.

Two findings worth recording. Voluntary attrition must divide by ACTIVE
headcount — dividing by everyone ever recorded gives 11.0% instead of 13.1%
and answers a different question. And a metric named open_vacancies turned out
to count completed hires; the name was wrong, which is more dangerous than a
wrong number because nobody re-checks a value with a sensible label.""",
    ),
    (
        "Cost layer with exchange rates locked per period",
        ["seeds/", "scripts/perbarui_kurs.py"],
        """Salaries are recorded in three currencies. Summing them without
conversion gives EUR 436M, which mixes three units and means nothing.

Rates come from the ECB and are fixed per reporting period rather than daily:
daily rates would make payroll change with no change in the workforce, and last
month's report would stop reproducing.

The guard against implausible movement caught a real bug — the source returns
1 EUR = 1.41 SGD while the column needs 1 SGD = 0.71 EUR. Uncorrected,
Singapore payroll would have doubled.""",
    ),
    (
        "Time series: monthly attrition, yearly engagement and pay",
        ["models/marts/fact_attrition_monthly.sql",
         "models/marts/fact_attrition_quarterly.sql",
         "models/marts/fact_engagement_yearly.sql",
         "models/marts/fact_compensation_yearly.sql",
         "models/staging/stg_engagement_riwayat.sql"],
        """Only four of thirteen marts had a time dimension, so trends were
invisible — including a 5.85% attrition peak in June 2024 that nothing surfaced.

Granularity follows volume rather than preference. Monthly works at
organisation level (13.3 departures a month). By department it does not: 49% of
cells would be empty, and a team going from one departure to two would read as
+100%.""",
    ),
    (
        "BigQuery ML: three trained models, two rules",
        ["ml/"],
        """Attrition risk, headcount forecast and quality of hire are trained.
Skill gap and organisation risk are deterministic rules, and are labelled as
such.

The organisation-risk model was abandoned after scoring a perfect 1.0 on every
metric — target leakage, its label derived from one of its own features. In
behavioural data a perfect score is a symptom, not an achievement.""",
    ),
    (
        "Semantic layer: 46 governed metrics",
        ["backend/data_platform/", "scripts/verifikasi_semantic.py"],
        """The single place metric SQL is written, so that 'attrition' means one
thing everywhere.

Each metric carries its grain, its additivity and a usage note. Those notes
travel with the number into the evidence package and on into the AI prompt —
which is how a warning about non-additive measures reaches the place it
matters.""",
    ),
    (
        "Repositories, services and caching",
        ["backend/repositories/", "backend/services/", "backend/config/"],
        """Composition above the metrics, with a TTL cache: a repeated question
drops from 1,818ms to 0ms.

Each layer may call only the layer below it, and the boundary is enforced by
tests rather than by convention.""",
    ),
    (
        "Knowledge graph: 4,114 nodes, 38,384 edges",
        ["backend/knowledge/graph.py", "scripts/demo_graph.py"],
        """Reporting lines, skills and career paths, held in NetworkX rather than
a graph database. It rebuilds in 0.2 seconds; a server would add operations
without adding capability at this scale.

It found a manager with 89 direct reports where 90% have two or fewer — an
anomaly no aggregate would show.""",
    ),
    (
        "Evidence engine: cited, validated evidence packages",
        ["backend/evidence/"],
        """A question becomes a package of facts, each carrying its source, its
grain and its usage warnings.

Unavailable sources are recorded rather than silently omitted, and the package
confidence drops accordingly — an answer built from partial evidence should not
look like a complete one.""",
    ),
    (
        "LLM gateway with mechanical hallucination detection",
        ["backend/reasoning/gateway.py", "backend/reasoning/validator.py",
         "scripts/demo_llm.py"],
        """The model receives only the evidence package: no database access, no
SQL, no table names.

That constraint is what makes checking possible. Any figure in the answer that
is not in the package was invented, and can be detected mechanically. Answers
citing nothing, or citing evidence that does not exist, are rejected.

The default provider needs no model at all — it assembles a structured summary
directly from the evidence, and cannot hallucinate.""",
    ),
    (
        "Decision layer: options with stated assumptions",
        ["backend/decision/"],
        """Options rather than recommendations, each with its assumptions written
down and a confidence derived from how well the data supports them.

One retention option carries the note that its central assumption is weak:
organisation health correlates 0.006 with turnover here. Presenting that option
without the caveat would be the more comfortable choice and the wrong one.

The simulation is deterministic. The uncertainty lives in the assumptions, not
the arithmetic, and adding statistical noise on top of an unvalidated
assumption would make the output feel more rigorous without being more
correct.""",
    ),
    (
        "Governance: lineage to source files, data quality, warehouse proof",
        ["backend/governance/", "scripts/demo_governance.py",
         "scripts/bukti_gudang.py", "scripts/verifikasi_prod.py"],
        """Lineage is computed from dbt's own build metadata, so it cannot drift
away from the code the way a hand-drawn diagram does. It reaches the CSV file,
and marks seed values as the manual assumptions they are.

The warehouse describes itself through INFORMATION_SCHEMA — storage sizes, job
history, a live query with its job ID. Running locally it reports that no
warehouse execution occurred and none is claimed.""",
    ),
    (
        "Policy documents and lexical retrieval",
        ["data/policies/", "backend/knowledge/rag.py", "scripts/demo_rag.py"],
        """Ten synthetic HR policies, every one labelled fictional in its first
line and in every citation.

They answer what the metrics cannot. Attrition of 13.1% is a fact; a policy
stating that a pay gap must be corrected within two review cycles is a
commitment — and where the two disagree, that gap is the finding.

Retrieval is BM25 over sections rather than embeddings. For ten documents on
distinct topics it separates them well, and unlike a similarity score it can
name the terms that caused each match.""",
    ),
    (
        "Orchestration: plan, gap check, critique",
        ["backend/reasoning/orchestrator.py", "scripts/demo_orkestrasi.py"],
        """Three roles above the evidence engine, each closing a gap that was
demonstrated first: compound questions received one collector, a single pass
could not notice thin evidence, and nothing checked the reasoning.

Not an agent framework. Control flow is ordinary code, nothing calls itself,
and the loop is bounded at two assembly rounds.

The critique is shown beside the answer, never used to rewrite it. A reader who
can see the objection is better served than one handed a quietly corrected
answer.""",
    ),
    (
        "Backend test suite",
        ["backend/__init__.py", "backend/exceptions.py",
         "backend/tests/", "backend/knowledge/__init__.py",
         "backend/reasoning/__init__.py"],
        """Tests for every layer, including several that exist because of a
specific bug rather than for coverage.

The portability check scans every SQL file and rejects eight dialect-specific
patterns. It has caught four regressions, one of which was a blind spot in
itself — it originally scanned only models/, leaving custom tests unchecked
until they failed in production.

Tests skip rather than fail when the local database is missing, and the skip
condition derives what it needs from the metric definitions, so adding a mart
does not require updating a test.""",
    ),
    (
        "Streamlit application: eight pages",
        ["app/", ".streamlit/"],
        """Start Here, Ask a Question, Workforce Analytics, Scenario Planning,
Cost & Budget, Strategic Planning, Data Trust, About & Glossary.

No page writes SQL — a test scans for SELECT and FROM and fails the build if it
finds them. HR terms are used in their standard form; data and AI terms carry a
plain explanation with a concrete example.

The Technical view adds metric names, SQL, lineage, test status and query proof
to every page. A toggle that promises depth and delivers none is worse than no
toggle.""",
    ),
    (
        "Deployment, CI and documentation",
        ["Dockerfile", ".dockerignore", ".github/", "docs/", "README.md",
         "ENGINEERING-LOG.md", "scripts/"],
        """Cloud Run container, GitHub Actions running the full suite against
DuckDB, and eight architecture decision records stating the consequences
accepted alongside each choice.

The engineering log documents thirty-one real faults found while building
this — an inverted exchange rate that would have doubled payroll, a model
scoring 1.0 through target leakage, line endings that broke 146 models, a
control that displayed one number and passed another — and the guard added for
each.""",
    ),
]


# ---------------------------------------------------------------- helpers
def jalankan(*args: str, cek: bool = True) -> str:
    hasil = subprocess.run(["git", *args], cwd=ROOT,
                           capture_output=True, text=True)
    if cek and hasil.returncode != 0:
        print(f"\ngit {' '.join(args)}\n{hasil.stderr}", file=sys.stderr)
        sys.exit(1)
    return hasil.stdout.strip()


def semua_berkas() -> set[str]:
    """Everything git would track, honouring .gitignore."""
    jalankan("add", "-A", "--intent-to-add", cek=False)
    keluar = jalankan("ls-files", "--cached", "--others", "--exclude-standard")
    jalankan("reset", "-q", cek=False)
    return {b for b in keluar.splitlines() if b}


def panjang_cocok(berkas: str, pola: list[str]) -> int:
    """
    How specifically a pattern claims a file — zero when it does not.

    Longest match wins, regardless of commit order. Without this, a broad
    pattern like `models/marts/` swallows the four time-series models that
    belong to a later, narrower commit, and that commit silently vanishes from
    the plan.
    """
    terbaik = 0
    for pola_satu in pola:
        if berkas == pola_satu or berkas.startswith(pola_satu):
            terbaik = max(terbaik, len(pola_satu))
    return terbaik


def periksa_rahasia(berkas: set[str]) -> list[str]:
    """A credential pushed to a public repository is compromised on arrival."""
    bahaya = []
    for b in berkas:
        rendah = b.lower()
        if rendah.endswith(("profiles.yml", ".duckdb", ".env")):
            bahaya.append(b)
        elif rendah.endswith(".json") and "package" not in rendah:
            bahaya.append(b)
        elif "service-account" in rendah or "credential" in rendah:
            bahaya.append(b)
    return sorted(bahaya)


# ------------------------------------------------------------------- main
def main() -> None:
    p = argparse.ArgumentParser(description="Stage the first push as commits")
    p.add_argument("--dry-run", action="store_true",
                   help="show the plan without writing anything")
    p.add_argument("--push", action="store_true",
                   help="push to the remote once commits are made")
    p.add_argument("--remote", default=REMOTE)
    args = p.parse_args()

    if not (ROOT / ".git").exists():
        # Initialised even for a dry run: listing what would be committed
        # requires git to know about the directory, and `git init` writes
        # nothing beyond an empty .git — no files are staged or recorded.
        jalankan("init", "-q")
        jalankan("branch", "-M", "main")
        print("Initialised repository on branch main.\n")
    elif jalankan("log", "--oneline", "-1", cek=False):
        print("This repository already has commits.\n"
              "This script stages a FIRST push and will not rewrite history.",
              file=sys.stderr)
        sys.exit(1)

    berkas = semua_berkas()
    if not berkas:
        print("Nothing to commit.", file=sys.stderr)
        sys.exit(1)

    # ---- safety first ----
    bahaya = periksa_rahasia(berkas)
    if bahaya:
        print("REFUSING TO CONTINUE — these would be published:\n", file=sys.stderr)
        for b in bahaya:
            print(f"  {b}", file=sys.stderr)
        print("\nFix .gitignore first. A credential in a public repository is\n"
              "compromised the moment it lands, and deleting it later does not\n"
              "remove it from the history.", file=sys.stderr)
        sys.exit(1)

    # ---- assign every file to exactly one commit, by specificity ----
    milik: dict[int, list[str]] = {i: [] for i in range(len(COMMITS))}
    tersisa: set[str] = set()
    for b in berkas:
        skor = [(panjang_cocok(b, pola), i) for i, (_, pola, _) in enumerate(COMMITS)]
        terbaik, indeks = max(skor)
        if terbaik:
            milik[indeks].append(b)
        else:
            tersisa.add(b)

    rencana = [(COMMITS[i][0], sorted(milik[i]), COMMITS[i][2])
               for i in range(len(COMMITS)) if milik[i]]

    print("=" * 72)
    print("COMMIT PLAN")
    print("=" * 72)
    for i, (judul, bagian, _) in enumerate(rencana, 1):
        print(f"  {i:2}. {judul:<52} {len(bagian):>4} files")
    print("  " + "-" * 66)
    print(f"      {'TOTAL':<52} {sum(len(b) for _, b, _ in rencana):>4} files")

    if tersisa:
        print(f"\n  {len(tersisa)} files match no commit and would be lost:")
        for b in sorted(tersisa)[:12]:
            print(f"    {b}")
        if len(tersisa) > 12:
            print(f"    … and {len(tersisa) - 12} more")
        print("\n  Add a pattern for them before continuing.", file=sys.stderr)
        sys.exit(1)

    print(f"\n  Every file is accounted for. {len(berkas)} in total.")

    if args.dry_run:
        print("\nDRY RUN — nothing was written.")
        print("Run without --dry-run to create these commits.")
        return

    # ---- create the commits ----
    print("\n" + "=" * 72)
    print("COMMITTING")
    print("=" * 72)
    for i, (judul, bagian, isi) in enumerate(rencana, 1):
        jalankan("add", "--", *bagian)
        jalankan("commit", "-q", "-m", judul, "-m", isi.strip())
        print(f"  {i:2}. {judul}")

    print(f"\n{len(rencana)} commits created.")
    print("\nReview before pushing:")
    print("    git log --oneline")
    print("    git log --stat -1")

    if args.push:
        ada = jalankan("remote", cek=False)
        if "origin" not in ada.split():
            jalankan("remote", "add", "origin", args.remote)
        print(f"\nPushing to {args.remote} …")
        jalankan("push", "-u", "origin", "main")
        print("Done.")
    else:
        print("\nTo publish:")
        print(f"    git remote add origin {args.remote}")
        print("    git push -u origin main")


if __name__ == "__main__":
    main()
