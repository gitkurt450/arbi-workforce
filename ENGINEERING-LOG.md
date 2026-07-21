# Engineering Log

*ARBI Workforce Intelligence — built against the Helios Logistics demo dataset.*

Every bug below was found while building this platform against real
infrastructure — not invented for illustration. Each entry follows the same
shape: **symptom → diagnosis → fix → guard**.

The last column matters most. A bug that is merely fixed will come back; a bug
that produces a test does not.

---

## Why this document exists

Portfolio projects tend to look flawless, which is itself a signal: software
that has never met production has no scars. This log is the opposite claim —
it shows what broke, why, and what now prevents it.

It also shows something harder to fake: **several guards caught problems the
author could not see by reading the code**, and one guard turned out to have a
blind spot of its own.

---

## 1 · Decimal parsed as thousands separator

**Symptom.** The answer validator rejected `0.157` as a hallucinated number,
even though that exact value appeared in the evidence package.

**Diagnosis.** The number normaliser treated `X.YYY` as a thousands separator,
matching the pattern `\d{1,3}\.\d{3}`. `0.157` matched, becoming `157`.

A false positive here is worse than a missed one: a validator that rejects
truthful answers destroys trust in the validator itself.

**Fix.** Require a non-zero leading digit: `[1-9]\d{0,2}\.\d{3}`.

**Guard.** `test_normalisasi_angka` — parametrised regression test including
the exact `0.157` case.

---

## 2 · Exchange rate inverted — payroll would have doubled

**Symptom.** After fetching real ECB rates, the change guard fired:

```
SGD  0.6900 -> 1.4095  (+104.28%)
       CHECK: change exceeds 10%
```

**Diagnosis.** The API returns `1 EUR = 1.4095 SGD`. The column is
`kurs_ke_eur` and is used as `salary × rate`, so it needs the inverse:
`1 SGD = 0.7095 EUR`.

Left unfixed, Singapore salaries would have appeared **twice their real
value**. Total payroll would have jumped by roughly €100M with nothing in the
workforce data having changed — and that number feeds attrition cost, budget
projections, and every recommendation downstream.

**Fix.** `kurs_ke_eur = 1 / api_average`, with a comment stating the direction
explicitly.

**Guard.** Two layers, because the first was not enough:

- A range check (0.3–3.0) — **which failed**. SGD at 1.4095 sits comfortably
  inside that range. My own test showed this.
- A period-over-period check that **rejects** changes above 15%. Major
  currencies do not move 104% in a month. This is what actually catches an
  inverted rate.

**Lesson.** A plausibility range is weaker than a comparison against history.

---

## 3 · CRLF line endings broke the entire build

**Symptom.**

```
Invalid Input Error: Error when sniffing file kurs_mata_uang.csv
It was not possible to automatically detect the CSV parsing dialect
```

146 models failed. The cause was a six-line seed file.

**Diagnosis.** Python's `csv` module writes CRLF by default. After transfer to
Windows, line endings doubled and DuckDB could no longer detect the dialect.
The failure occurred at the *seed* step, long before anything touched the
exchange-rate model.

**Fix.** Write the CSV manually as bytes rather than through the `csv` module,
then read it back and verify no `\r` or quoting is present. Source text is
also stripped of commas so no field ever needs quoting.

**Guard.** `test_seed_memakai_akhir_baris_lf` and
`test_seed_tidak_memuat_field_terkutip`.

**Lesson.** The most disruptive failure in this project was not in business
logic. It was line endings — and it could only appear on a different operating
system than the one used to write the code.

---

## 4 · Target leakage produced a perfect model

**Symptom.** The organization-risk classifier scored **1.0 on every metric** —
precision, recall, accuracy, ROC-AUC.

**Diagnosis.** The label was defined as `health < median(health)`, and `health`
was also supplied as a feature. The model simply memorised the threshold.

Removing `health` was not enough either: `engagement` correlates 0.76 with it
and `enps` 0.66. Meanwhile `turnover` correlates just **0.006** with health —
meaning there was no learnable signal in the first place.

**Fix.** Replace the trained model with a transparent deterministic rule.

**Lesson.** When a "model" only reproduces a rule you wrote yourself, machine
learning adds obscurity rather than insight. Perfect scores are a symptom, not
an achievement.

**Bonus.** That 0.006 correlation later became evidence in the decision layer:
one retention option now carries the note *"this assumption is weak — the
relationship is not visible in this data (r = 0.006)"*.

---

## 5 · Hard-coded threshold silently returned nothing

**Symptom.** The key-person-risk query in the knowledge graph always returned
an empty list.

**Diagnosis.** "Rare skill" was defined as *fewer than 30 holders*. In the
actual data the rarest skill (Java) is held by **114 people**. The threshold
filtered out everything.

**Fix.** Derive the threshold from the distribution — bottom quartile of holder
counts.

**Guard.** `test_risiko_orang_kunci_memakai_ambang_relatif`.

**Lesson.** This is the third time the same class of mistake appeared in this
project: **thresholds must come from the data, not from a guess.** It also
happened with `org_risk` (§4) and with the build-vs-buy guidance, where a fixed
cut-off of 50 candidates placed all 27 skills in a single bucket because every
skill had 153–230 candidates.

---

## 6 · A metric measured something other than its name

**Symptom.** `open_vacancies` reported 316.

**Diagnosis.** Its SQL was
`MAX(CASE WHEN stage = 'Hired' THEN candidates END)` — that is **completed
hires**, not open positions. Actual open requisitions: **59**, of which 26 are
high priority and have been open for an average of 352 days.

The error had already propagated into the evidence engine and the decision
layer, both of which spoke of "316 vacancies".

**Fix.** Rename the metric to `completed_hires`, matching what it measures, and
add a correct `open_requisitions` reading from real requisition data.

**Lesson.** A wrong name is more dangerous than a wrong number: nobody
re-checks a value that appears to have a sensible label.

---

## 7 · Portability: syntax that passed locally, failed in production

**Symptom.**

```
Syntax error: Expected ")" but got "(" at [36:25]
  fact_hiring_plan · fact_future_skill_readiness · fact_talent_pool
```

Everything passed on DuckDB. All three failed on BigQuery.

**Diagnosis.** `FILTER (WHERE ...)` and `approx_quantile` are DuckDB-specific.
A wider scan found **ten categories across seventeen files**, including
`date_diff` and `date_trunc` — whose argument order is *reversed* between the
two engines.

The irony: the semantic layer already had a test forbidding
`FILTER (WHERE ...)`. The dbt models had no such guard, so the same mistake was
simply rewritten somewhere else.

**Fix.** Nine dispatching macros, plus replacing what both engines accept
(`countif`, `extract`, `int64`) — which removed four of the ten categories
without any macro at all.

**Guard.** `test_portabilitas.py` scans every `.sql` file and rejects eight
forbidden patterns, naming the file, line number and the correct replacement.

**Lesson.** A rule enforced in one place will be broken in another.

---

## 8 · The portability guard had a blind spot

**Symptom.** Two custom dbt tests failed on BigQuery — after the portability
guard was already in place.

```
Type not found: varchar
Aggregations of aggregations are not allowed
```

**Diagnosis.** Two separate issues:

- BigQuery has no `VARCHAR` type, only `STRING`.
- `sum(responden) AS responden` followed by `HAVING sum(responden)` makes
  BigQuery resolve the alias, producing `sum(sum(...))`. DuckDB tolerates it.

But the real problem was the guard itself: **it only scanned `models/`**. Custom
tests in `tests/` are equally SQL executed by dbt, and were never checked.

**Fix.** Scan both directories; add `as varchar)` to the forbidden list.

**Guard.** `test_memindai_model_dan_tes` asserts the scan actually covers
`tests/`, so the gap cannot silently reopen.

**Lesson.** The fourth time the portability guard caught something — and the
first time it caught a weakness in itself.

---

## 9 · A test failed when it should have skipped

**Symptom.** Three tests failed with `Table dim_skill does not exist` after
new marts were added.

**Diagnosis.** The skip condition only checked whether `helios.duckdb` existed.
The file existed but was stale — built before the new models.

A failure here is misleading: it reads as "something is broken" when the honest
answer is "there is nothing to test yet".

**Fix.** Check for the *required tables*, not just the file. Then, when cost
tables were added and the same problem recurred, make the condition
**derive itself** from the metric SQL:

```python
def tabel_yang_dirujuk(*metrics):
    for name in (metrics or METRICS):
        tables |= set(re.findall(r"\{p\}(\w+)", METRICS[name].sql))
```

**Result.** Adding a new mart no longer requires updating any test manually,
and the skip message names exactly which tables are missing.

---

## 10 · A simulation that implied collapse

**Symptom.** The "no intervention" scenario showed headcount falling from
3,360 to 2,920 in one year.

**Diagnosis.** The retention evidence package contained no recruitment figure,
so the simulation assumed **zero hiring**.

**Fix.** Include `completed_hires` in the retention collector, and warn
explicitly when hiring is zero or below attrition.

**Outcome.** The corrected baseline revealed a genuine finding: Helios loses
440 people a year and hires 316 — a structural deficit of **124 per year**,
consistent with the observed historical trend of 3,600 → 3,360.

**Lesson.** A missing input is more dangerous than a wrong one, because the
model fills the gap with a silent default.

---

## 11 · The interface was English; the platform was not

**Symptom.** With the application running, Indonesian text appeared throughout
the English interface — metric descriptions, build-vs-buy guidance, data
quality statuses, simulation assumptions, and the answer text itself.

**Diagnosis.** The platform was built in Indonesian and the application in
English. Several strings travel directly from backend to screen: metric
metadata, usage warnings, quality statuses, decision options, simulation
assumptions. None had been translated.

**Fix.** Systematic translation of every string that reaches a user: 54 metric
descriptions and grains, 24 usage notes, evidence statements, decision options
and their assumptions, simulation output, lineage node labels, quality
statuses, and the cost assumption seed.

**Guard.** `test_no_indonesian_leaks_into_the_interface` scans metric metadata
for Indonesian markers and fails if any are found.

---

## 12 · The intent classifier only understood one language

**Symptom.** English questions produced thin, generic answers. The scenario
simulator reported zero hires and showed headcount collapsing.

**Diagnosis.** Intent keywords were Indonesian only. Five of six English
questions fell through to the generic "overview" collector — which does not
gather a hiring figure. The simulation therefore assumed no recruitment at all.

One bug, two symptoms that looked unrelated.

**Fix.** Bilingual keyword lists, plus `completed_hires` added to the generic
collector so the simulation always has a counterbalance.

**Guard.** `test_intent_classifier_understands_english` asserts the correct
intent for seven English questions.

---

## 13 · The validator rejected its own output

**Symptom.** After the mock provider was translated, every answer it produced
failed validation on the figure `71%`.

**Diagnosis.** The validator excludes sections that *quote* metric metadata
from its figure check, splitting on headings like "Perlu diperhatikan". The
provider now wrote "Worth noting", so the split no longer matched and the
package confidence figure was treated as a fabricated claim.

**Fix.** Bilingual section markers.

**Lesson.** Translating one component broke another that depended on its exact
wording — the kind of coupling that only surfaces at runtime.

---

## 14 · Indented HTML rendered as source code

**Symptom.** The hero block and profile footer displayed raw HTML on screen
instead of rendering.

**Diagnosis.** The HTML was indented eight spaces inside an f-string. Markdown
treats any line indented four or more spaces as a code block, so
`unsafe_allow_html` never applied.

The first page a visitor sees was showing markup.

**Fix.** Build the HTML as a flush-left concatenation.

**Guard.** `test_inline_html_is_not_indented` rejects any line in the component
starting with four spaces followed by `<`.

---

## 15 · Writing to a widget's own session key

**Symptom.**

```
StreamlitAPIException: st.session_state.question cannot be modified after
the widget with key question is instantiated
```

Every suggested-question button crashed the flagship page.

**Diagnosis.** The suggestion buttons set `st.session_state["question"]`, the
same key the text input already used. Streamlit forbids that.

**Fix.** Hold the value under `question_value` and pass it to the widget as
`value=`, keeping the widget's own key separate.

**Guard.** `test_ask_page_keeps_widget_key_separate_from_state`.

---

## 16 · A page about trust that contradicted itself

**Symptom.** Data Trust reported *"0 checks failed · last build passed every
check"* directly above a table listing `dim_department` with **3 checks
FAILED** and `dim_kurs` as **not built**.

**Diagnosis.** Two separate faults compounding.

Skipped tests were counted as failures. The per-table loop treated anything
that was not `pass` or `warn` as a failure, and `skipped` fell into that
bucket. The summary excluded skipped correctly, so the two disagreed.

Tables outside the run were reported as "not built". A partial build —
`dbt build --select some_model+` — leaves most of the project untouched. Those
tables exist and are healthy; nothing current is simply known about them.

**Fix.** Track skipped separately, and distinguish three states: a genuine
failure, a table outside the last run, and a table that was run but has no
checks defined.

**Guard.** `test_summary_and_table_agree` asserts the headline and the detail
cannot disagree. `test_skipped_is_not_counted_as_failed` and
`test_table_outside_the_run_says_so` cover each fault.

**Lesson.** The page whose purpose is verification is the worst possible place
for a contradiction — it undermines not just itself but every number the
platform reports.

---

## 17 · Answering a question it had not understood

**Symptom.** Asking *"where are you?"* produced a full workforce summary at
**100% confidence**.

**Diagnosis.** The intent classifier fell back to an "overview" intent whenever
no keyword matched. Two very different situations shared one outcome: a genuine
request for a summary, and a question the platform could not place at all.

**Fix.** Overview became an intent with its own keywords. Anything matching
nothing returns an unrecognised marker, and the engine assembles no evidence
for it. The reply names what the platform *can* answer instead.

**Guard.** `test_unrelated_questions_are_not_forced_into_an_intent` and
`test_genuine_overview_requests_still_work` — the second matters as much as
the first, since over-correcting would decline real requests.

**Lesson.** A confident answer to a misunderstood question is worse than no
answer. It is the failure mode this whole architecture exists to prevent, and
it appeared in the fallback branch nobody thought about.

---

## 18 · Looking like every other Streamlit app

Not a bug, but worth recording because the fix was cheap and the effect was
larger than expected.

**Symptom.** A reviewer's first impression was that the application looked like
an AI chat product. The menu carried a speech bubble, a crystal ball and a
magnifying glass; the palette was Streamlit's default bright blue on pure
white.

**Diagnosis.** Three defaults, none of them chosen:

- Emoji as navigation icons. They bring their own colour scheme, render
  differently on every platform, and several have become the visual signature
  of chat interfaces.
- No `.streamlit/config.toml`, so the framework's default theme applied.
- Charts using a generic palette unrelated to anything else on screen.

**Fix.** Material Symbols for navigation — monochrome, inheriting the theme
colour. A theme built on warm neutrals with a desaturated navy accent and
serif headings. A chart palette drawn from the same file, using terracotta and
sage rather than red and green so it stays readable in greyscale and for
readers with colour vision deficiency.

**Guard.** Tests reject emoji in the menu, reject Streamlit's default accent
colour, and assert the chart palette matches the theme file.

**Lesson.** Defaults are decisions someone else made. For a project whose
argument is that everything has been considered, shipping three of them on the
first screen undercuts the claim before a single number is read.

---

## 19 · A switch that promised more than it delivered

**Symptom.** The sidebar offered a choice between an HR Leader view and a
Technical one. Selecting Technical changed almost nothing on most pages.

**Diagnosis.** `is_technical()` was consulted on two pages out of eight. The
control existed everywhere and did something almost nowhere.

That is worse than having no switch. It tells a visitor the platform has depth,
then fails to show any — and a reviewer who tries the toggle and sees nothing
reasonably concludes the depth is not there.

**Fix.** A shared component providing four consistent additions, wired into
every page:

- **Footnotes** naming the metrics behind each figure, with grain and additivity
- **Panels** carrying the metric SQL, lineage to source files, the tests
  guarding those tables, and the underlying rows
- **Query proof** — job ID, bytes scanned, duration; or an honest statement
  that none exists when running locally
- **Formulas** for figures computed in Python rather than SQL, so a simulation
  result can be checked by hand

Measured across the eight pages, the Technical view went from adding almost
nothing to adding roughly 400 elements.

**Guard.** `test_technical_view_adds_substantially` requires at least ten
additional elements per page. Its counterpart,
`test_hr_view_stays_uncluttered`, requires that SQL and metric names stay out
of the HR view — if both showed everything, the switch would again mean
nothing.

**One constraint worth noting.** The technical panel reads metric SQL from the
semantic layer rather than holding its own copy, and a test enforces that. A
second copy would drift, and the page would end up describing something the
platform no longer does.

---

## 20 · Deterministic calculations filed as predictions

**Symptom.** A visitor cloning the repository saw 37 of 45 metrics. The Skills
tab showed a dash where the total gap should be, and "0 skills tracked".

**Diagnosis.** Three of the eight missing metrics involved no model at all:

- `skill_gap_total` — required level minus actual, weighted by criticality
- `skill_gap_by_skill` — the same, grouped
- `org_risk_by_department` — a min-max normalisation of a health score

They were computed in `ml/04_prediction_store.sql` because that is where the
code happened to sit, and were therefore marked `source="ml"`. The label
described where the code lived, not what the number was — and it made three
plain arithmetic results unavailable to anyone without BigQuery ML.

The `org_risk` case is the sharpest: an earlier entry in this log records
replacing its trained model with a rule precisely *because* it was
deterministic. It then stayed in the prediction store anyway.

**Fix.** Moved to dbt models — `fact_skill_gap_by_skill` and `fact_org_risk` —
and re-labelled as mart metrics. A fourth metric, `skill_shortfall_ratio`, came
free once the data was there: it reveals where a shortfall is most
concentrated, which total gap does not.

Local coverage went from 37/45 to **41/46**. The five that remain genuinely
need a trained model.

**Guard.** `test_deterministic_metrics_are_not_marked_ml` names the four
directly. `test_local_coverage_is_most_of_the_catalogue` requires that at least
85% of metrics work without a cloud account — so the same drift cannot happen
quietly again.

**Lesson.** A label that describes where code lives rather than what it does
will eventually mislead someone. Here it cost a visitor a quarter of the
platform.

---

## 21 · Retrieval that rejected its own answers

**Symptom.** Once policy documents were retrievable, every correctly-cited
policy answer failed validation.

**Diagnosis.** The answer validator checks that every figure in a reply appears
in the evidence. A quoted policy clause contains numbers — "0.85", "twelve
direct reports", "ninety days" — that were never evidence *values*. The
validator was reading a quotation as a claim.

The same exemption already existed for the usage-warning section. Quoted policy
text needed it for the same reason, and the section marker had not been added.

**Fix.** Extend the exempt-section markers to cover quoted policy text.

**Lesson.** Second time this exact coupling has bitten: the validator depends
on the exact wording of section headings, and every new section that quotes
rather than claims must be declared. That fragility is worth noting even though
the fix is one line.

---

## 22 · A question with a good answer and no route to it

**Symptom.** "What is our policy on promotion readiness?" was declined, while
the retrieval index held a section answering it directly.

**Diagnosis.** Intent classification ran first and gated everything. A question
matching no metric keyword was declined before retrieval was ever attempted.

**Fix.** When no intent matches, run retrieval anyway and let it decide. If BM25
finds nothing above threshold, the question really is out of scope; if it finds
something, the question is answered from documents.

Retrieval turns out to be a better relevance test than a keyword list, because
it is measuring against the actual corpus rather than against a list someone
maintained by hand.

**Lesson.** A gate placed early is a gate that has to be right about everything
downstream of it.

---

## 23 · A judgement reversed

Recorded because being wrong about a design decision is worth as much as being
right about one.

**The original position.** Multi-agent orchestration was dismissed with:
*"Evidence Engine sudah menutup sebagian besar fungsinya"* — the Evidence Engine
already covers most of what it would do. Adding an agent layer would add moving
parts without adding capability.

**Why that was wrong.** The two answer different questions. The Evidence Engine
asks *which facts are relevant here*. Orchestration asks *what question actually
needs answering*. The second runs above the first; it does not duplicate it.

Testing made the gaps concrete:

- *"Why is attrition high in IT Internal and what should we do?"* classified as
  one intent and got one collector. It is three questions.
- *"Is our pay competitive enough to keep people?"* resolved to compensation
  alone, with no way to notice retention was missing and fetch it.
- Nothing checked the reasoning — a limitation already written down in the
  README, and left open.

**What changed.** Three named roles in a fixed pipeline: plan, gap-check,
critique. Not an agent framework — control flow is ordinary code, nothing calls
itself, and the loop is bounded at two assembly rounds.

**The lesson worth keeping.** The original dismissal was a reasonable-sounding
argument made without testing the claim. "This already covers most of it" was
never checked against a question the engine handles badly. Three minutes of
testing produced three concrete counter-examples.

An architectural opinion that has not been tested against its own system is a
preference, not a judgement.

---

## 24 · A critic that flagged answers it had not read

**Symptom.** The critic warned that a fictional policy document had been quoted
without a label, on answers that quoted no policy at all.

**Diagnosis.** The check looked at the evidence *package* rather than at what
the answer *cited*. Documents are retrieved for every question, so the warning
fired whenever a policy section happened to be in the package — regardless of
whether the answer used it.

The same fault applied to the assumption check.

**Fix.** Parse the citations out of the answer, and judge only the evidence it
actually used.

**Lesson.** A check on the wrong scope produces confident, specific, wrong
findings — which is worse than no check, because it teaches the reader to
ignore the ones that are right.

---

## 25 · The same denominator mistake, one level down

**Symptom.** With department filtering in place, `voluntary_attrition` filtered
to IT Internal reported **20.0%**, while `attrition_by_department` reported
**15.7%** for the same department on the same screen.

**Diagnosis.** `fact_attrition` divided departures by `total_karyawan` —
everyone ever recorded in that department, including those who had already
left. The filtered metric divided by active headcount.

This is entry 10 in this log, at a different grain. The organisation-level
denominator was found and fixed; the departmental one, in a mart built from the
same reasoning, was not. Nothing compared the two, so the disagreement sat
there unnoticed until a filter put both figures side by side.

25 exits over 125 active is 20%. Over 159 ever-recorded it is 15.7% — which
answers "what share of everyone who ever worked here left voluntarily", a
different question that is not attrition.

**Fix.** `fact_attrition` now divides by `countif(is_active)`, and keeps
`pernah_tercatat` as a separate column for anyone who wants it.

**Guard.** `test_filtered_attrition_filters_its_denominator_too` compares the
two metrics for five departments and requires agreement.

**Lesson.** A fix applied at one grain does not travel to another by itself.
Worth checking, whenever a bug is found, whether the same reasoning exists
somewhere else at a different level of aggregation.

---

## 26 · Filters that would have quietly done nothing

Caught during design rather than in production, but recorded because the near
miss was instructive.

The first filter implementation applied a department selection to the charts
and left the KPI figures alone — scalar metrics had no way to accept one. A
reader selecting "Data & AI" would have seen departmental charts above an
organisation-wide headcount of 3,360, with nothing marking the difference.

**What changed.** Metrics declare which dimensions they support; the SQL must
contain a matching placeholder, and a test fails the build if it does not. The
application drops any filter a metric has not declared, and labels figures that
cannot respond as organisation-wide.

Values are checked against the dimension's actual contents before any SQL is
built. An unknown value falls back to unfiltered rather than producing an empty
result — which would look like a real finding.

**Lesson.** A control that silently does nothing is worse than no control. The
reader is not merely unhelped; they are actively misled, and the interface is
what misled them.

---

## 27 · A green arrow on rising attrition

**Symptom.** Adding period comparison to the KPI cards produced a green upward
arrow beside voluntary attrition.

**Diagnosis.** Streamlit colours a positive delta green and a negative one red,
which is right for revenue and exactly wrong for attrition, cost, time-to-fill
and skill gaps. The default congratulates the reader on the workforce getting
worse.

**Fix.** A set of measures where an increase is unwelcome, and
`delta_color="inverse"` for those.

**The related decision.** Comparisons are drawn only where a previous period
genuinely exists. Six headline figures have a time series behind them; five do
not, and those show no arrow at all rather than an invented one.

The mapping from a figure to its history is explicit rather than inferred. An
earlier sketch paired attrition with exits-per-month — they move together, but
they are not the same measure, and the delta would have been quietly wrong.

A department filter also suppresses the comparison for series published only at
organisation level. An organisation-wide movement beside a departmental figure
is a mismatch of scope that nothing on screen would have revealed.

**Lesson.** Two dashboard defaults were wrong here for the same underlying
reason: they assume more is better and that a comparison is always available.
Neither holds in workforce data.

---

## 28 · A guard that could not be written as a pattern

**Symptom.** `dbt build --target prod` failed on a custom test:

```
The HAVING clause only allows aggregation if GROUP BY or SELECT list
aggregation is present at [23:8]
```

Third custom test to fail on BigQuery for a portability reason. The first two
were caught by adding a pattern to the scan; this one could not be.

**Diagnosis.** DuckDB treats a result with no GROUP BY as a single group and
allows `HAVING` against it. BigQuery requires either a GROUP BY or an aggregate
in the SELECT list.

**The interesting part.** The scan works by matching regular expressions
against SQL text, which had caught eight previous categories. This rule is
conditional — HAVING is fine *unless* the preceding SELECT has no aggregate —
and the nested-quantifier expression written to capture that matched nothing at
all. It was added, it passed, and it caught nothing, which is the worst outcome
for a guard.

**Fix.** Replaced with a function that parses: find each HAVING, walk back to
its SELECT, check for a GROUP BY or an aggregate in the select list.

**A second bug inside the fix.** The parse then flagged the very file it was
written to protect. Comments explaining this rule mention the word HAVING, and
they were being read as SQL. Comments are now stripped before parsing.

**Lesson.** A guard that passes without catching anything is worse than no
guard: it is recorded as protection and provides none. Every guard added here
now has to be demonstrated failing against a deliberately broken input before
it counts — which is how both faults in this one were found.

---

## 29 · Charts that looked informative and were not

**Symptom.** Two tabs, reviewed on screen, carried four visuals that conveyed
nothing while appearing to convey something.

**Organisation health** and **Engagement** were twelve near-identical bars.
Health spans 58.6 to 61.7 — a 5% spread, invisible from a zero baseline.

**Engagement over time** showed a steep climb. The movement is 60.0 to 60.9 on
a 0–100 scale: a single point, rendered as a dramatic rise because Plotly
autoscales the axis to the data.

**Succession coverage by role** was 59 bars all at exactly 1.0. Coverage asks
whether a role has *any* ready candidate, and every role does.

**Candidates for a manager role** listed eight people, all at 100% match, all
with no missing skills. Nothing to act on.

**Diagnosis.** All four share a shape: the chart is correct, and it is
answering a question whose answer does not vary. Correctness is not the same as
informativeness, and a correct chart that says nothing is worse than a blank —
it occupies the space where a finding should be.

**Fixes, each different.**

*Narrow ranges* now plot the distance from the average with a zero line, and
the caption states the actual span. Truncating the axis instead would have
exaggerated a 5% spread into an apparent chasm.

*Small movements* keep the zoomed axis — a flat line would be worse — with a
caption stating the movement and the scale: *"Moved +0.97 in total, from 60 to
60.9 — on a 0–100 scale. The vertical axis is zoomed to the data, so a small
movement fills the chart."*

*Succession coverage* was replaced by depth. Coverage is uniform; depth is not.
VP Sales Manager has **one** ready candidate; Senior Data Scientist has **148**.
That difference was entirely hidden by the chart it replaced — and the policy
document in this same project says as much: *"Coverage alone is a weak
measure."*

*The candidate table* now shows three who are ready and six who are close, with
the specific skill each is missing. Those are the rows a development plan is
written from.

**Also found.** A KPI reading "Hierarchy Depth —" with the note *see org
relationships*. The value was 7, available from the graph, and had simply never
been wired.

**Lesson.** Reviewing a dashboard by asking "is this correct?" passes all four.
The question that catches them is "what would I do differently having seen
this?" — and for each, the answer was nothing.

---

## 30 · A control that displayed one number and passed another

**Symptom.** Moving the attrition slider left the label reading **+0.0%**,
while the results below showed attrition rising from 13.1% to 15.1% and the
arithmetic panel spelled out `+0.0200`.

**Diagnosis.** The slider held a fraction — 0.02 — with `format="%+.1f%%"`,
which formats the number and appends a per-cent sign. `%.1f` on 0.02 gives
"0.0", so the control read "+0.0%" while passing 2 percentage points to the
simulation.

The hiring slider had the same fault: 0.50 displayed as "+1%" while the
scenario correctly applied +50%.

**Why it survived review.** Every figure downstream was right. The simulation,
the arithmetic panel, the assumptions list, the JSON — all correct. Only the
label was wrong, and the label is the one part a reader cannot check against
anything else.

**Fix.** Sliders now work in percentage points and per cent directly, with the
conversion done once, immediately below them. Display and calculation read from
the same number rather than from two representations of it.

**Found alongside.** "Departures prevented: -168" — the label asserts
prevention, the sign contradicts it. The label now follows the direction and
the figure stays positive.

**Lesson.** A wrong label on a right number is harder to catch than a wrong
number: nothing downstream disagrees with it. Worth testing controls by
setting them and reading the result, not by reading the code that draws them.

---

## 31 · A default dressed as a decision

Small, but it belongs here because the reasoning generalises.

**Symptom.** The theme set `headingFont = "serif"`. It looked deliberate and
was not: "serif" is a generic keyword, resolved by whatever the framework
picks, and it produces the same appearance as every other application that
never chose.

**Fix.** A named stack — Palatino, with its three platform names and a generic
fallback. A system font, so nothing is downloaded and no external request is
made when a page opens. Warmer than Georgia, and considerably less common on
the web.

Declared twice on purpose: in the theme file, and again as CSS. How a framework
interprets a font stack is its own business, and stating it explicitly costs
one style block.

**Consequence accepted.** System fonts render slightly differently per
platform. Identical rendering everywhere would mean shipping a font file or
fetching one at load — both defensible, neither worth it here.

**Lesson.** This is the same fault as entry 18, one level finer: a default is a
decision someone else made. The theme was custom in every respect except the
one that carries the most visual weight.

---

## 32 · Figures in prose that nobody updates

**Symptom.** The application footer and the README both stated that the
engineering log documented *ten real bugs*. It held thirty-one. The clone URL
in the README also still pointed at the repository's former name, which would
have sent every visitor to a 404.

**Diagnosis.** Both are the same fault: a fact written into prose, in a place
that is not touched when the fact changes. The log grows every session; the
profile text was written once.

**Fix.** Counts removed from anywhere that ships with the application — the
profile summary and the About page now say the log records *every* fault found,
which stays true. Counts kept in the README, where they sit next to the thing
they count and are updated at release.

**Guard.**  rejects a written-out
or numeric count of bugs, faults or entries in the profile or About page.
 checks the clone URL.

**A fault inside the fix, for the third time.** The new check flagged its own
explanatory comment, which necessarily mentions the counts it forbids. Comments
are now stripped before anything is read as content — the same correction
already made twice, in the portability scan and in the answer validator.

Worth stating as a rule: **any check that reads source text must strip comments
first.** Documentation of a rule will always contain examples of what the rule
forbids.

---

## Patterns

Reading these back, four themes recur.

**Thresholds must come from the data.** Three separate bugs (§4, §5, and the
build-vs-buy guidance) came from a number chosen by intuition rather than
derived from the distribution.

**Cross-platform differences hide until production.** Line endings, SQL
dialects, HTTP headers — none of these appear when developing and testing on a
single machine.

**Guards need guards.** The portability check had a blind spot; the range check
on exchange rates was too permissive; the skip condition was too narrow. Each
was found by testing the guard itself, not the code it protects.

**A correct chart can still be useless.** Four visuals passed every
correctness check and conveyed nothing: identical bars, a zoomed flat line,
uniform coverage, a table of identical rows. Correctness and informativeness
are separate properties, and only the first has tests.

**Interfaces expose what internals hide.** Five of these bugs were invisible
until a page rendered: untranslated strings, an English question misrouted, a
validator rejecting its own output, HTML shown as source, a widget key
collision. Command-line tests passed throughout. Some failures only exist once
something is displayed.

---

## On proving the warehouse is real

A recurring question for any data project: how does a reviewer know the
application really queries a warehouse, rather than reading a static file?

Three answers were considered.

**Screenshots and badges** — worthless. As easy to fabricate as the mock data
they claim to disprove.

**Opening the dataset for public reads** — strongest, because the reviewer
queries it themselves. Often blocked by organization policy
(`constraints/iam.allowedPolicyMemberDomains`).

**Letting the warehouse describe itself** — what this project does.
`scripts/bukti_gudang.py` queries `INFORMATION_SCHEMA` for storage sizes,
physical row counts and job history, then executes a live query and reports its
job ID, bytes scanned and duration.

The reason this is credible is not the output — output can be faked. It is that
**the queries are public**. A reviewer reads
`backend/governance/warehouse_proof.py`, sees plain `INFORMATION_SCHEMA`
selects, and can run them against their own project. The claim shifts from
*trust this* to *here is the query*.

Three signals resist fabrication when taken together: job IDs change on every
run and follow BigQuery's format; bytes scanned scale with the separately
reported storage sizes; and latency is 300–2000 ms against BigQuery versus
1–50 ms on local DuckDB.

The mechanism is also constrained in the other direction. Running locally, it
reports that no warehouse execution occurred **and none is claimed** — enforced
by `test_local_backend_claims_nothing`. A proof mechanism that inflates its own
evidence is worse than having none.

---

## What is still not covered

Stated plainly, because a list of known gaps is more credible than a claim of
completeness:

- **Test coverage is 59%.** Twenty-one tables have no tests, mostly staging and
  intermediate models.
- **The answer validator checks numbers, not reasoning.** An answer can pass
  validation and still misinterpret — for instance by implying causation from
  correlation.
- **Exchange-rate fetching is not covered by tests against the live API.** The
  sandbox where this was written blocks the domain; only the surrounding logic
  is tested.
- **No RBAC.** Every metric is reachable by anyone who can run the code.
- **Cost figures rest on four stated assumptions**, none of which are measured
  in the source data.
