# Architecture

## Goal

Given a question, return an answer that is supported by *Machine Learning
Essentials*, with page-level citations, or refuse if the book does not contain
the answer. Tables, figure descriptions and arithmetic must work as well as
plain prose.

The hard constraint is trust: a plausible answer with a wrong page number is
worse than a refusal.

## Pipeline

![Architecture diagram](docs/architecture.png)

```
PDF
 │  PyMuPDF words + coordinates
 ▼
extract.py ──► data/extracted.json   headings, paragraphs, 15 tables, 18 figures
 │
 ▼
chunk.py ────► data/chunks.json      429 atomic / row-level chunks
 │
 ▼
build_index.py ─► data/index/        Gemini embeddings + FAISS + BM25
 │
question
 │
 ▼
retrieve.py ──► top 6 passages       dense + sparse fused with RRF, identifier boost
 │
 ├── calc.py ──────────────────────► exact number from Python (short-circuit)
 │
 ▼
answer.py ────► Gemini, grounded prompt
 │
 ▼
FastAPI /ask ─► {answer, sources[]}
```

## 1. Extraction

PyMuPDF (`page.get_text("words")`) returns every word with a bounding box.
`extract.py` reconstructs the document from geometry instead of relying on
layout heuristics.

**Headings** are detected from font size and numbering patterns (`3.2 Fitting
by Least Squares`, `A.1 Algorithm Selection Guide`). Pages 1–5 are front matter
and are skipped for heading detection.

**Paragraphs** are grouped by block, joined across line breaks, and split at
headings. A running header (`Machine Learning Essentials`) and page numbers are
removed. Caption continuation lines are appended to the caption instead of
becoming body text.

**Tables** are the interesting part. The book draws no vertical or horizontal
rules, so `pdfplumber.find_tables()` returns nothing on real tables and
invents tables in body text. Instead:

- cluster words by baseline `y` to get rows;
- cluster by `x` midpoints to get columns, allowing a tolerance because the
  columns are not perfectly aligned;
- a header cell spanning two columns is kept as one header, and the value rows
  are aligned to the header by x-range;
- rotated appendix labels (`k-Nearest Neighbours`, vertical text) are rotated
  back and joined to their row;
- wrapped continuation rows are merged into the row above.

The result is checked by rendering every table to `data/tables_preview.md`.
Table A.1.1 is the stress case: a wide comparison matrix with a rotated first
column. It reconstructs `k-nearest neighbours … slow` and `Kernel SVM … slow`
correctly.

**Figures** are cropped from their caption's bounding box plus the area above
it, saved as PNG, and sent once to Gemini vision with a description prompt.
Descriptions are stored in `data/figures.json` and committed, so the app does
not need a vision call at query time and reviewers can run it without a key.
Each description keeps axis labels, thresholds and the direction of the
relationship, because those are what questions ask about.

## 2. Chunking

`chunk.py` is deterministic and versioned (`CHUNK_VERSION = 5`). It does not use
a fixed token window. Each extracted block (a paragraph, definition or worked
example) becomes one chunk; the longest text chunk is about 500 characters. That
suits this book: its paragraphs are already short, self-contained units with
clear heading boundaries. 500 characters is small enough to retrieve precisely
and large enough to answer from, while the stored section and page supply the
context. A fixed window would cut sentences, definitions and examples for no
gain. A "Worked Example:" title is merged with the paragraph that follows it,
because a worked example is one unit.

Each chunk stores `section`, `page`, `type`, `label` and two texts:

- `text` is what the model reads;
- `embed_text` adds the section and label for the embedding.

Tables, figures and formulas are **atomic**: splitting a table would separate a
row from its header. Every table also produces one chunk per row, containing
the header, a one-row markdown table and a plain `header: value.` sentence.
This was added after P2 failed: a whole-table embedding averages all rows
together, so "do decision trees need scaling?" could not find the single row
that answers it. Full-table chunks are kept for comparison questions.

Figure chunks use the caption plus the vision description. Formula chunks keep
the formula and its surrounding explanation.

Current counts: **429 chunks** — 322 text, 86 table (15 full + 71 rows), 18
figure, 3 formula.

## 3. Retrieval

Two retrievers run on every question:

- **Dense**: `gemini-embedding-001`, 768 dimensions, L2-normalised, searched
  with FAISS `IndexFlatIP` (inner product = cosine). Top 20 candidates.
- **Sparse**: BM25 over the same tokenised texts. Top 20 candidates with a
  positive score.

The scores are not comparable, so they are fused by **reciprocal rank fusion**:

```
score(d) = 1 / (60 + rank_dense(d) + 1) + 1 / (60 + rank_sparse(d) + 1)
```

RRF only needs ranks, so a chunk that both retrievers like wins without
tuning weights. The fused list is cut to 6, with at most two row chunks per
table.

An explicit identifier is a strong signal that rank fusion can miss: a prose
paragraph may mention "Figure 3.2.1" more often than the figure chunk itself.
A regex finds `Table X` / `Figure X` (including `A.1.1`) and, if that label
exists, promotes it to rank 1, removing any lower duplicate. Promotion matters:
if the chunk is already in the fused list, merely leaving it at rank 3 lets the
model cite the prose at rank 1 instead. For a named table the canonical
whole-table chunk wins over its row chunks; otherwise "mean price in Table
1.2.1" would resolve to a single row. As a final guard, `ensure_named_source`
adds the named table/figure to `sources` when the model cites only prose; a
refusal never gains sources.

`diversify` also caps row chunks at two per table. Five rows of Table 1.2.1
once filled ranks 2–6 for "House-price model: 70 m², 5 years old. Price?",
hiding the §3.2 passage that defines the weights; the calculator then had
nothing to compute and the model refused. The full table is a separate chunk,
so the cap loses no facts.

If the embedding request fails (quota, network), `_dense` returns nothing and
retrieval degrades to BM25; `/health` still works and the response is still
grounded. `retrieval_mode` is recorded in evaluation results.

## 4. Answering

`answer.py` builds a prompt with numbered sources `[S1]…[S6]`, each showing its
type, page, label and section. The system prompt enforces:

1. use only the sources, no outside knowledge;
2. cite every fact with `[Sn]`, never invent a number;
3. if the answer is absent, reply exactly `The book does not cover this.`;
4. if the question contains a false premise, correct it explicitly;
5. at most ~120 words, keep exact numbers and names;
6. never do arithmetic;
7. read table rows/columns carefully, rely on figure descriptions;
8. answer in the question's language, keep technical terms in English.

`temperature=0.1`, `max_tokens=600`, `thinkingBudget=0` for Gemini 3 models.
Thinking is disabled because the thoughts are billed as output and were
truncating short answers in testing.

**Sources are not "top 6".** The response parser walks the answer for `[Sn]`
markers and maps only those back to chunks, deduplicated. An answer with no
citation returns `[]` rather than borrowing a passage the model did not cite;
guessing a source is worse than an empty list. Bare `[1]` markers are rewritten
only when the answer has no `[S#]` markers and every number is a real source, so
an interval like `[0, 1]` is left alone. For refusals, sources are always `[]`.

**Refusal without a model call.** If no chunk is retrieved, or the best dense
cosine is below 0.55 *and* BM25 found nothing, the service returns the refusal
string immediately. This saves quota and prevents the model from being tempted
by irrelevant context.

## 5. Calculator

The model must never produce a number that looks computed. `calc.py` runs
before generation and handles a small set of shapes:

- the book's fitted house-price model (`price = 40 + 2.1·area − 1.5·age`,
  in $1000): the weights are parsed from the retrieved passage, not hardcoded
  into the answer text;
- mean / sum / median / min / max of an explicit list;
- mean / sum / … of a numeric column in a retrieved table (row chunks are
  ignored, so one row cannot masquerade as the whole column);
- MSE and RMSE of residuals;
- percentages;
- `sigmoid(z)`;
- safe arithmetic expressions.

The AST evaluator allows only constants, `+ - * / % **`, unary signs and
parentheses, rejects names/calls/attributes, and caps the result at `1e12`.
`__import__('os')` and `2 ** 100` are covered by tests.

A handler returns both the value and a ready sentence, plus the chunk it used
(if any). The API returns that sentence and the source, with no LLM call. The
house-price handler asks for a missing area or age instead of treating it as
zero, and both median handlers share one rule that averages the two middle
values for an even count.

Handlers run only when `is_calculation_request()` sees a clear calculation
request, so "total number of tables" and "why 70/15/15" fall through to normal
retrieval. `normalise()` strips digit-grouping commas before any handler parses
numbers, and a table aggregate requires the question to name a table so a
retrieved example cannot answer an unrelated question. A bare expression must
be the whole question (`fullmatch` on "what is <expression>?"), so a page range
or a "70/15/15 split" is not read as subtraction. List patterns accept repeated
filler words, and a list mixing `100,200` with `300` asks for clarification
instead of guessing which commas are thousands separators.

## 6. Model fallback

`gemini.py` posts to the REST API with `httpx`. Transient statuses
(`429, 500, 502, 503, 504`) are retried with exponential backoff. If the main
model still fails, the request moves to `gemini-3.5-flash-lite`, then to
`gemini-3-flash-preview`. A 400 caused by the thinking config is retried once
without it.

If every Gemini model is out of quota and the request is text-only, the client
falls back to Groq's OpenAI-compatible endpoint (`openai/gpt-oss-120b`) with the
same grounded prompt. Groq never handles embeddings, vision or figure
descriptions; those features still require Gemini. `reasoning_effort: low`
keeps the visible answer inside the completion budget, for the same reason
Gemini thinking is disabled. Every answer records which model produced it,
which is why the evaluation table has a `Model` column (`groq:...` for the
fallback).

Embeddings use a separate quota (100 texts/minute on the free tier). The index
build sends 30 texts per request, pauses 20 seconds, and saves partial vectors
after each batch, so an interrupted build resumes.

## API and validation

`app/main.py` defines Pydantic models that enforce the required contract:
`page` is an integer 1–48, `type` is one of the four literals, `question` is
1–800 characters, and a whitespace-only question is rejected with HTTP 422.
`label` follows the task exactly: the table/figure number for those two types,
and an empty string for text and formula sources. `run_in_threadpool` keeps the
event loop free during the synchronous Gemini call. `GeminiError` becomes HTTP
503 with a readable detail, and a missing or unreadable index raises `OSError`,
which is also returned as 503 instead of a stack trace.

The demo page (`web/index.html`) is served from `/` and calls `/ask` with the
same JSON; it is not a second implementation.

### Demo page extras

The page also has three optional features, all outside the required contract:

- `GET /preview/table/{label}` and `GET /preview/figure/{label}` read
  `data/extracted.json` through a small in-process cache and return the header,
  rows, caption and page. `GET /figures/{filename}` serves a crop only after the
  path is resolved and confirmed to be inside `data/figures/`, so a crafted name
  cannot read another file.
- `POST /ask` adds `X-Response-Time-Ms`, `X-Model` and `X-Retrieval-Mode`
  headers. The body is unchanged, so a strict client still sees only
  `{answer, sources}`.
- Session history is a JavaScript array in `web/index.html`. Nothing is stored
  server-side and a reload clears it.

The previews use the same extracted objects that produced the chunks, so the
table shown beside an answer is the table retrieval actually used.

## Shared demo protection

`DEMO_PASSWORD` is optional and empty locally. When set, an HTTP middleware in
`app/main.py` requires Basic auth (any username, that password) on every route
except `/health`, so a host health check still works. `app/limits.py` adds a
process-local sliding window: 30 `/ask` calls per IP per hour and 300 per day
by default in `render.yaml`. The daily cap is the backstop if the link leaks.
Neither feature is a substitute for real access control; they protect a review
link and the API quota, not sensitive data. The Docker image reads `$PORT`, so
the same build runs under Render, Cloud Run or local Compose.

## Trade-offs

| Decision | Why | Cost |
|---|---|---|
| Coordinate table reconstruction | no rules in the PDF; pdfplumber lied | tied to this book's layout |
| Row-level table chunks | single-row questions were failing | more chunks, slightly slower build |
| Committed figure descriptions | no vision key needed at runtime | descriptions can be wrong; PNGs are kept for checking |
| Committed index | reviewers can run immediately | ~3 MB in git |
| RRF instead of weighted score fusion | no calibration between cosine and BM25 | ignores score magnitude |
| Python calculator | exact, auditable numbers | only known question shapes |
| Strict refusal threshold | avoid confident answers from noise | may refuse a poorly worded but answerable question |

## What I would do next

- Learn a small reranker on the 27 questions plus paraphrases.
- Add a second vision pass for figures whose descriptions omit axis ranges.
- Replace the regex table detector with a layout model if the book changes.
- Cache query embeddings to avoid paying for repeated demo questions.
