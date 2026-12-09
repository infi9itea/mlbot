# Test report

Date of this report: 8 December 2026. Target: `POST /ask` over the 48-page
*Machine Learning Essentials*.

## 1. Unit tests

Command:

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Result: **22 passed in 2.64s** (one deprecation warning from Starlette's test
client; timings vary by a second or so).

| Test | What it pins |
|---|---|
| `test_house_model_70m2_5years` | 70 m², 5 years → 179.5 ($179,500), weights parsed from the passage |
| `test_percent` | 15% of 240 = 36 |
| `test_mse_with_and_separator` | residuals `2, -1 and 3` → MSE 4.6667 |
| `test_sigmoid` | sigmoid(2) = 0.880797… |
| `test_plain_expression` | `2 + 3 * 4` = 14 |
| `test_table_column_mean` | mean of a table column from a retrieved table |
| `test_code_is_not_executed` | `__import__('os')` and `2 ** 100` are rejected |
| `test_hunky_extraction_counts` | exactly 15 tables and 18 figures, all pages in 1–48 |
| `test_table_a11_slow_rows` | k-NN and Kernel SVM are `slow` in Table A.1.1 |
| `test_figure_caption_is_complete` | Figure 7.1.1 keeps the "readable rule" continuation |
| `test_chunks_are_stable_and_complete` | unique IDs; 18 figure chunks; ≥3 formulas; row chunks exist |
| `test_health_reports_index` | `/health` sees the 439-chunk index |
| `test_calculator_answer_has_exact_schema` | `POST /ask` returns exactly `{answer, sources}` |
| `test_house_price_answer_cites_page_16` | the API returns the expected source object |
| `test_empty_question_is_rejected` | empty input → HTTP 422 |
| `test_retriever_prefers_full_table_for_identifier` | `Table 1.2.1` resolves to the full table, not a row |
| `test_table_column_mean_ignores_row_chunks` | a row chunk cannot hijack a column aggregate |
| `test_groq_fallback_when_gemini_has_no_candidates` | an exhausted Gemini chain hands text generation to Groq |
| `test_demo_password_protects_ui_and_api` | the shared-demo gate rejects a missing/wrong password and leaves `/health` open |
| `test_rate_limiter_hour_and_day_windows` | per-IP hourly and global daily windows, including `Retry-After` values |
| `test_diversify_caps_row_chunks_per_table` | one table cannot fill the context and hide the model passage |
| `test_named_table_is_always_a_source` | "According to Table 3.5.1" returns that table even if the answer cites prose; refusals stay empty |

## 2. End-to-end evaluation

27 questions in `data/questions.json`: 5 text, 5 table, 5 figure, 5
calculation, 5 not-in-book, 2 false-premise. The harness calls the same
`answer()` function as the API and applies deterministic checks: refusal
expected/not expected, at least one source of the right type on an expected
page, required terms in the answer, and no sources for refusals.

### Full-suite runs

Five complete runs were performed on 8–9 December. Runs A, B and D each
failed a different question; Runs C and E passed all 27 in one run. The
progression is useful: each fix was tested by a fresh full run, and two of the
three failures were regressions introduced by the previous fix.

| Run | Chunks | Failure | Cause | Fix |
|---|---|---|---|---|
| A | 368 | P2 | whole-table embedding diluted the decision-tree row | one chunk per table row |
| B | 439 | C2 | table-label map resolved to the last row chunk, so the calculator never saw the full table | prefer the full table for a named table; skip row chunks in column aggregates |
| C | 439 | none | — | — |
| D | 439 | B2 | a named table stayed at rank 3 behind prose, and the lite model cited only the prose, dropping the table from `sources` | promote a named table/figure to rank 1; guarantee it in `sources` |
| E | 439 | none | — | — |

| Category | A | B | C | D | E |
|---|---|---|---|---|---|
| text | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| table | 5/5 | 5/5 | 5/5 | 4/5 | 5/5 |
| figure | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| calculation | 5/5 | 4/5 | 5/5 | 5/5 | 5/5 |
| not_in_book | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| false_premise | 1/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| **Total** | **26/27** | **26/27** | **27/27** | **26/27** | **27/27** |

**Run A failure — P2.** "The book says decision trees require feature scaling.
Is that right?" → `FAIL (no source on pages [33, 47])`. The answer correctly
rejected the premise but cited §6.1, where scaling is discussed for k-NN (page
30). The checker wanted the decision-tree page or the algorithm table, and the
whole-table embedding averaged the tree row away.

**Fix A.** In `app/rag/chunk.py` (`CHUNK_VERSION` 3 → 4), every table row became
its own chunk with the header attached, while the full table stayed a separate
chunk. Chunks went from 368 to 439 and the index was rebuilt. P2 passed in Run B
with Table A.1.1, page 47, as its source.

**Run B failure — C2.** "What is the mean price of the five houses in Table
1.2.1?" → `FAIL (missing any of ['274.6'])`; the model answered "I cannot
compute it reliably". Row chunks share the label `Table 1.2.1`, and
`Retriever.by_label` kept the last one, so the explicit table boost inserted a
single row instead of the full table. The calculator refuses to average fewer
than two values, so it fell through to the LLM.

**Fix B.** `by_label` now prefers the canonical chunk whose ID does not end in
`-rNN`, and `table_column` ignores row chunks explicitly. Two regression tests
pin both behaviours. A targeted re-run merged the fresh C2 result with the
carried-over Run B answers and passed:

```
C2  asking: What is the mean price of the five houses in Table 1.2.1? ...
     PASS
27/27 passed; wrote data/eval_results.json and data/eval_results.md
```

Then the whole suite was run once more from scratch, with no carried-over
results — Run C. It passed 27/27.

**Run D — the demo's own question.** After Run C, the page was used the way a
reviewer would use it, and its suggested house-price question failed (Mistake 5
below). The row-chunk cap fixed that, but the next full run failed B2: the named
table was at rank 3 and the lite model cited only the prose at rank 1, so the
table vanished from `sources`. Promotion plus `ensure_named_source` fixed it
(Mistake 6).

**Run E — final.** A fresh full run after both fixes passed 27/27. The
committed `data/eval_results.md` is that single run; its header reads "Scope:
full suite".

### Final result

`data/eval_results.md` (27/27) includes the per-question model, sources and
answer excerpt. In Run E, all 20 generated answers came from
`gemini-3.5-flash-lite` because the `gemini-3.5-flash` daily quota was already
exhausted; the five calculator questions record `python`, and the two
threshold refusals record no model. The Groq fallback was configured for this
run but was not needed.

### Known-good answers from manual checks

These values were checked against the PDF and the calculator, independent of
the LLM:

| Question | Expected | Source |
|---|---|---|
| House price, 70 m², 5 years | 179.5 thousand = $179,500 | §3.2, p16 |
| Mean price, Table 1.2.1 | 274.6 thousand | Table 1.2.1, p6 |
| MSE of 2, −1, 3 | 4.6667 | §3.2 / §5.2 |
| 15% of 240 | 36 | arithmetic |
| sigmoid(2) | 0.8808 | §8.1 |
| k-NN and Kernel SVM on big data | slow | Table A.1.1, p47 |
| Ridge weights | not exactly zero; lasso can be | Table 3.5.1, p18 |
| Figure 7.1.1, income 30k + guarantor | approve | Figure 7.1.1, p33 |
| Figure 7.1.1, income 50k, debt ratio 0.5 | reject | Figure 7.1.1, p33 |

## 3. What was verified against the source

The full evidence is in [VERIFICATION.md](VERIFICATION.md), with the rendered
pages committed under `data/verification/`.

- **Tables**: all 15 extracted tables were rendered to
  `data/tables_preview.md` and compared with the page image. The three tables
  used by the evaluation (A.1.1, 3.5.1, 7.2.1) were then checked cell-by-cell
  against 150-dpi renders. Headers, row order, merged headers and the rotated
  appendix column are correct.
- **Figures**: all 18 crops exist and are readable. The descriptions were
  generated by vision. The two figures used by the evaluation (7.1.1 and 3.2.1)
  were checked against their crops, including every branch and the fitted
  equation; the other 16 were checked for existence and readability, not
  line-by-line. This remains the weakest link.
- **Pages**: a sample of citations was opened in the PDF; page numbers are the
  PDF page, not the printed page.
- **Refusals**: all five not-in-book questions return the exact refusal string
  and an empty `sources` array.

The table and figure pass was performed by the AI agent at the candidate's
request. The candidate is reviewing the committed evidence before submission
and should not describe it as personal verification until then.

## 4. Six real mistakes, with causes

### Mistake 1 — trusting `pdfplumber` on a table with no rules

**Symptom.** `find_tables()` returned zero tables on pages with obvious tables,
and several "tables" inside ordinary paragraphs.

**Cause.** The book's tables have no drawn borders. `pdfplumber` falls back to
text-alignment heuristics, which are unreliable without rules, and it treats
tightly spaced body lines as a grid.

**Fix.** Dropped `find_tables()` entirely. `extract.py` now clusters words by
baseline and x-position, reconstructs cells from coordinates, handles merged
headers, rotated labels and wrapped rows, and writes a Markdown preview for
manual checking.

**Evidence.** Table A.1.1 previously produced no usable rows; now the two
`slow` cells are asserted by `test_table_a11_slow_rows`.

### Mistake 2 — Gemini's thinking tokens truncated short answers

**Symptom.** Some answers stopped mid-sentence even though the context was
correct and the output limit was 600 tokens.

**Cause.** Gemini 3 models generate internal "thoughts" by default and bill
them as output. On a short factual question the thoughts consumed most of the
budget, so the visible answer was cut off. The API reported no error.

**Fix.** Send `thinkingConfig: {thinkingBudget: 0}` for non-lite Gemini 3
models, and retry once without the field if the API returns HTTP 400 for that
model. The visible answer now fits comfortably.

**Evidence.** The truncation disappeared on the same questions; the client
records the model that answered so a regression is visible in the eval table.

### Mistake 3 — one embedding for a whole table

**Symptom.** P2 failed: "The book says decision trees require feature scaling.
Is that right?" retrieved the k-NN section but not the decision-tree row that
contradicts the premise.

**Cause.** A table chunk embeds the caption plus every row. The vector is an
average of all the rows, so a single row (decision trees → not needed) has
little influence. The question is about one attribute, not the whole table.

**Fix.** Added one chunk per table row, with the header and a plain
`header: value.` sentence, while keeping the full-table chunk. Rebuilt the
index and re-ran P2; it now passes.

**Evidence.** Chunk count 368 → 439, `test_chunks_are_stable_and_complete`
asserts row chunks exist, and the targeted P2 run passed.

### Mistake 4 — the P2 fix broke the table calculator

**Symptom.** Run B failed C2: "What is the mean price of the five houses in
Table 1.2.1?" answered "I cannot compute it reliably", missing 274.6. P2 passed
in the same run, so the row chunks worked, but an aggregate question broke.

**Cause.** Row chunks share their table's label. `Retriever.by_label` is a
dictionary built in file order, so the last `Table 1.2.1` chunk (row 5) replaced
the full table. The explicit-identifier boost then inserted a single row, and
`table_column` refuses to average fewer than two values. The calculator quietly
declined and the LLM, correctly following "never do arithmetic", refused.

**Fix.** Build `by_label` with a preference for the canonical chunk (ID without
`-rNN`), and make `table_column` filter row chunks explicitly. Added
`test_retriever_prefers_full_table_for_identifier` and
`test_table_column_mean_ignores_row_chunks`. C2 now returns 274.6 from Python.

**Evidence.** The targeted C2 run passed, and the next full run passed 27/27
with no carried-over answers. This
is the most useful bug in the project: the fix for one retrieval problem created
a subtler one, and only a full-suite re-run caught it.

### Mistake 5 — the demo's own house-price prompt failed

**Symptom.** Clicking the page's suggested question ("A 70 m² house is 5 years
old. What price does the model predict?") returned §3.6's exercise and refused
to compute. The typed variant "House-price model: 70 m², 5 years old. Price?"
failed the same way, even though C1 passed in the suite.

**Cause.** Five row chunks of Table 1.2.1 share the table caption and header
tokens, so they took ranks 2–6 in the fused list. The §3.2 passage that defines
the weights (`intercept 40`, `2.1` on area, `−1.5` on age) ranked 7th. The API
slices the fused list to 6, so `house_linear` never saw the weights and the LLM
correctly refused to do arithmetic. The evaluation missed it because C1 says
"Using the fitted house-price model", which ranks §3.2 higher than the exercise
wording does.

**Fix.** `Retriever.diversify` now keeps at most two row chunks per table before
the top-6 slice. The full table is a separate chunk, so no facts are lost. Added
`test_diversify_caps_row_chunks_per_table`. Both wordings now return
$179,500 from Python with page 16 as the source.

**Evidence.** Live `/ask` requests through the running demo page returned 179.5;
the full suite was re-run after the change. This bug is worth telling: the suite
was green, and using the product the way a reviewer would still found a hole.

### Mistake 6 — a named table was retrieved but not returned

**Symptom.** The next full run (D) failed B2: "According to Table 3.5.1, does
ridge regression set weights exactly to zero?" returned no table source and no
page 18, even though the table was in the context at rank 3.

**Cause.** The identifier boost only *inserted* a named table when it was
absent from the fused results. Here it was present at rank 3, so it stayed
there, behind a §3.5 prose chunk at rank 1. The lite model cited the prose, and
`sources` is built from citations only, so the table disappeared from the
response. A fresh call sometimes cited the table, which made the failure look
intermittent.

**Fix.** Promotion, not insertion: remove any lower occurrence and put the
canonical named chunk at rank 1, so it is `[S1]`. `ensure_named_source` then
guarantees an explicitly named table/figure in `sources` even when the answer
leans on prose; refusals still return no sources. Added
`test_named_table_is_always_a_source`.

**Evidence.** B2 now retrieves `table-3-5-1` at rank 1 with score 1.0, answers
"[S1, S3]", and returns Table 3.5.1 page 18. The suite was re-run (Run E).

Two smaller mistakes are worth recording: figure captions that wrapped onto a
second line lost the continuation (fixed by absorbing caption lines until the
body font returns), and the first embedding build burst through the 100
texts/minute quota (fixed with 30-text batches, a 20-second pause and partial
saves).

## 5. Limitations of this evaluation

- The checker verifies refusal, source type/page and a few required terms. It
  does not prove that every sentence is supported by the source; that needs a
  human or a stronger entailment check.
- LLM answers vary between runs even at temperature 0.1. A question that passes
  once can fail on a different sample.
- The free tier moves between models when quota runs out. The committed Run E
  answers came from `gemini-3.5-flash-lite` because the primary model's daily
  quota was exhausted; arithmetic and threshold refusals record `python` or no
  model. Earlier runs used a mix of `gemini-3.5-flash` and the lite fallback.
- The test set is small and written by the same people who built the system.
  It is a regression suite, not a benchmark.
- The Dockerfile was not built because Docker is not installed on the build
  machine; the local venv path is the tested one.

## 6. How to reproduce

```powershell
# unit tests
.venv\Scripts\python.exe -m pytest -q

# full evaluation (needs a key and generation quota)
.venv\Scripts\python.exe scripts\evaluate.py --refresh

# one category, e.g. tables
.venv\Scripts\python.exe scripts\evaluate.py --refresh --only B1,B2,B3,B4,B5
```

`evaluate.py` writes `data/eval_results.json` and `data/eval_results.md`. It
caches each answer before grading, so a quota error in the middle of a run does
not discard the questions already answered.

