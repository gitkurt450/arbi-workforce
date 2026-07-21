# ADR 007 — Lexical retrieval rather than embeddings

**Status:** Accepted

## Context

Policy documents answer questions the metrics cannot. "What is our policy on
promotion readiness?" has no numeric answer and a perfectly good documentary
one.

Retrieval is normally done with dense embeddings and a vector store. That is
the default expectation for anything described as RAG.

## Decision

Use **BM25 over section-level chunks**, implemented directly, with no model
download, no vector store, and no inference at query time.

## Reasoning

The corpus is ten documents and roughly fifty sections on clearly distinct
topics — compensation, promotion, recruitment, retention, privacy. Lexical
matching separates them well, because the vocabulary genuinely differs between
them.

Three properties matter more here than semantic recall:

**It explains itself.** A BM25 result can name the terms that caused the match.
A cosine similarity of 0.83 cannot. For a platform whose argument is that every
claim can be checked, a retrieval step that cannot account for itself is out of
keeping with everything around it.

**It has no runtime cost.** No model to load, no embeddings to keep in step
with the documents. Add a policy file and the next query sees it.

**It is forty lines.** The parameters — term-frequency saturation, length
normalisation — are visible and were tuned against this corpus rather than
inherited from a default.

This is the same reasoning as [ADR 001](001-networkx-over-neo4j.md): a
dependency that adds no capability at this scale adds only something to
maintain.

## Consequences accepted

**Paraphrase retrieves poorly.** A question phrased entirely in different
vocabulary from the document will miss. "What happens when someone quits" does
not match a section that only ever says "resignation" — handled by a small
synonym table, which is a patch over lexical matching rather than a substitute
for understanding.

**No cross-lingual retrieval.** The corpus and the questions must share a
language.

**Length normalisation had to be tuned.** At the standard b=0.75, two-line
sections outranked the tables that actually explained the rule. Lowered to 0.55,
and short sections are merged into the clause they qualify.

**This decision reverses at scale.** At a few hundred documents, or a corpus
where the same concept is described in many different ways, dense retrieval
becomes the right answer.

## Alternatives considered

**sentence-transformers with a local vector store** — rejected as
disproportionate: a model download and an index to rebuild, for a corpus that
fits in memory and separates cleanly on vocabulary.

**An embedding API** — rejected for the same reason, plus a per-query cost and
a dependency on a service being reachable.

**Full-text search in the warehouse** — plausible, but it would put the policy
documents behind the same connection as the metrics, and they are a different
kind of thing. Keeping retrieval in-process makes the distinction visible.
