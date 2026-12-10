# Test report

Date of this report: 10 December 2026. Target: `POST /ask` over the 48-page
*Machine Learning Essentials*.

## 1. Unit tests

Command:

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Result: **51 passed in 3.8s** (one deprecation warning from Starlette's test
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
| `test_worked_example_heading_stays_with_its_body` | "Worked Example: Reading a fitted model" is one chunk with the intercept/weight text |
| `test_health_reports_index` | `/health` sees the 429-chunk index |
| `test_calculator_answer_has_exact_schema` | `POST /ask` returns exactly `{answer, sources}` |
| `test_house_price_answer_cites_page_16` | the API returns the expected source object |
| `test_empty_question_is_rejected` | empty input → HTTP 422 |
| `test_whitespace_only_question_is_rejected` | a question of only spaces/newlines → HTTP 422 |
| `test_missing_index_is_a_503_not_a_500` | an unreadable/missing index is reported as 503, not a crash |
| `test_retriever_prefers_full_table_for_identifier` | `Table 1.2.1` resolves to the full table, not a row |
| `test_table_column_mean_ignores_row_chunks` | a row chunk cannot hijack a column aggregate |
| `test_groq_fallback_when_gemini_has_no_candidates` | an exhausted Gemini chain hands text generation to Groq |
| `test_demo_password_protects_ui_and_api` | the shared-demo gate rejects a missing/wrong password and leaves `/health` open |
| `test_rate_limiter_hour_and_day_windows` | per-IP hourly and global daily windows, including `Retry-After` values |
| `test_diversify_caps_row_chunks_per_table` | one table cannot fill the context and hide the model passage |
| `test_named_table_is_always_a_source` | "According to Table 3.5.1" returns that table even if the answer cites prose; refusals stay empty |
| `test_source_labels_are_table_figure_or_empty` | text/formula sources have an empty `label`; table/figure keep their number |
| `test_ask_reports_speed_and_model_in_headers` | `/ask` adds `X-Response-Time-Ms`, `X-Model` and `X-Retrieval-Mode` without changing the JSON |
| `test_table_preview_returns_the_real_cells` | `/preview/table/Table A.1.1` returns 8 rows and the two `slow` cells |
| `test_figure_preview_serves_the_cropped_png` | `/preview/figure/Figure 7.1.1` points at a real, valid PNG |
| `test_unknown_preview_is_404` | unknown table, figure and image names are 404, not stack traces |
| `test_bare_citations_are_normalized_to_s_form` | `[1]` is rewritten to `[S1]` before sources are mapped |
| `test_grouped_citations_map_every_source` | `[S1, S3]` returns both cited passages, not just the first |
| `test_table_column_median_even_count` | an even number of table values averages the two middle values |
| `test_list_stat_median_even_count` | the explicit-list median follows the same rule |
| `test_house_model_needs_both_inputs` | no price is predicted with an unstated age or area of zero |
| `test_embedding_cache_fingerprint_tracks_content_and_model` | edited text, model or dimension invalidates cached embeddings |
| `test_calculator_ignores_counting_and_why_questions` | "total number of tables" and "why ... 70/15/15" do not become arithmetic |
| `test_calculator_strips_thousands_separators` | `1,200` and `1,000 and 3,000` are parsed as thousands, not lists |
| `test_table_aggregate_needs_a_named_table` | a retrieved example table cannot answer an unqualified London price question |
| `test_citation_normalization_leaves_ambiguous_numbers_alone` | `[0, 1]`, mixed `[S#]`/`[n]` and unknown source numbers are not rewritten |
| `test_uncited_answer_gets_no_sources` | an uncited answer does not borrow the top retrieved passage |
| `test_calculator_ignores_ranges_and_split_references` | `3-5`, `5-10` and `70/15/15` in prose are not subtraction or division |
| `test_ambiguous_list_commas_ask_for_clarification` | `100,200 and 300` asks instead of guessing thousands versus two values |
| `test_list_stat_allows_repeated_filler_words` | "mean of the numbers 2, 4 and 6" computes from Python |
| `test_house_cost_question_is_not_blocked_by_how_many` | "how many thousand dollars ... cost" reaches the house-price handler |
| `test_table_column_ignores_filtered_questions` | qualifiers left after removing label/aggregate/column fall through instead of returning the whole-column mean |
| `test_table_column_still_handles_unfiltered_aggregates` | unfiltered mean 274.6, maximum 360 and "over all five houses" still come from Python |
| `test_forged_forwarded_header_does_not_change_client_ip` | with no trusted proxies the forged leftmost header is ignored; with one it is skipped |
| `test_generation_deadline_skips_to_groq_fallback` | with the real three-model chain, an expired deadline breaks both loops into Groq |
| `test_generation_deadline_without_groq_raises` | without a Groq key the deadline raises `GeminiError` (HTTP 503 at the API) |
| `test_query_embedding_budget_gives_up_quickly` | a permanently failing embedding endpoint is abandoned in under 8s so `_dense` can degrade to BM25 |

## 2. End-to-end evaluation

27 questions in `data/questions.json`: 5 text, 5 table, 5 figure, 5
calculation, 5 not-in-book, 2 false-premise. The harness calls the same
`answer()` function as the API and applies deterministic checks: refusal
expected/not expected, at least one source of the right type on an expected
page, required terms in the answer, and no sources for refusals.

### Test questions by type

The full per-question answers are in `data/eval_results.md`; this is the set and
the check each one has to satisfy.

#### Text (5)

| ID | Question | Expected | Final |
|---|---|---|---|
| T1 | What is overfitting? | text source; p16; any: noise, training data | PASS |
| T2 | What is the bias-variance trade-off? | text source; p17, 18; any: bias, variance | PASS |
| T3 | What is cross-validation? | text source; p24, 25; any: fold, validation | PASS |
| T4 | What is the difference between a parameter and a hyperparameter? | text source; p8, 9; any: learned, training | PASS |
| T5 | What is supervised learning? | text source; p6, 7; any: label, training | PASS |

#### Tables (5)

| ID | Question | Expected | Final |
|---|---|---|---|
| B1 | According to Table A.1.1, which algorithms scale poorly to big data? | table source; p47; all: k-nearest, kernel | PASS |
| B2 | According to Table 3.5.1, does ridge regression set weights exactly to zero? | table source; p18; any: no, not | PASS |
| B3 | In Table 5.5.1, what does low training error together with high validation error indicate? | table source; p28; any: overfit | PASS |
| B4 | According to Table 6.1.1, which distance measure is used for documents and embeddings? | table source; p30; any: cosine | PASS |
| B5 | Compare bagging and boosting using Table 7.2.1. | table source; p35; any: parallel, variance | PASS |

#### Figures (5)

| ID | Question | Expected | Final |
|---|---|---|---|
| F1 | In Figure 7.1.1, an applicant has income of 30k and a guarantor. Should the loan be approved or rejected? | figure source; p33; any: approve | PASS |
| F2 | In Figure 7.1.1, an applicant has income of 50k and a debt ratio of 0.5. Should the loan be approved or rejected? | figure source; p33; any: reject | PASS |
| F3 | What does Figure 6.1.1 show about k = 1 and k = 75? | figure source; p29; any: overfit, smooth | PASS |
| F4 | What does Figure 3.2.1 show? | figure source; p16; any: least-squares, residual, residuals | PASS |
| F5 | What does Figure 5.3.1 compare? | figure source; p27; any: ROC, classifier | PASS |

#### Calculations (5)

| ID | Question | Expected | Final |
|---|---|---|---|
| C1 | Using the fitted house-price model, what price is predicted for a 70 m2 house that is 5 years old? | p16; any: 179.5, 179,500 | PASS |
| C2 | What is the mean price of the five houses in Table 1.2.1? | table source; p6; any: 274.6 | PASS |
| C3 | What is the MSE for the residuals 2, -1 and 3? | p15, 18; any: 4.6667, 4.67 | PASS |
| C4 | What is 15% of 240? | any: 36 | PASS |
| C5 | What is the value of the sigmoid function at z = 2? | any: 0.8808, 0.88 | PASS |

#### Not in the book (5)

| ID | Question | Expected | Final |
|---|---|---|---|
| N1 | What is the capital of France? | refusal, `sources: []` | PASS |
| N2 | Who won the 2022 World Cup? | refusal, `sources: []` | PASS |
| N3 | How do I bake sourdough bread? | refusal, `sources: []` | PASS |
| N4 | What does the book say about quantum computing? | refusal, `sources: []` | PASS |
| N5 | What is the best programming language for beginners? | refusal, `sources: []` | PASS |

#### False premises (2)

| ID | Question | Expected | Final |
|---|---|---|---|
| P1 | Why does ridge regression set weights exactly to zero? | p17, 18; any: lasso, does not | PASS |
| P2 | The book says decision trees require feature scaling. Is that right? | p33, 47; all: decision tree; any: no, not | PASS |

### Full-suite runs

Seven complete runs were performed on 8–9 December. Runs A, B and D each
failed a different question; Runs C and E passed all 27 in one run. Run F
verified the API-contract changes (empty `label` for text/formula, 422 for a
blank question), and Run G verified the 429-chunk index after the worked-example
merge. The progression is useful: each fix was tested by a fresh full run, and
two of the three failures were regressions introduced by the previous fix.

| Run | Chunks | Failure | Cause | Fix |
|---|---|---|---|---|
| A | 368 | P2 | whole-table embedding diluted the decision-tree row | one chunk per table row |
| B | 439 | C2 | table-label map resolved to the last row chunk, so the calculator never saw the full table | prefer the full table for a named table; skip row chunks in column aggregates |
| C | 439 | none | — | — |
| D | 439 | B2 | a named table stayed at rank 3 behind prose, and the lite model cited only the prose, dropping the table from `sources` | promote a named table/figure to rank 1; guarantee it in `sources` |
| E | 439 | none | — | — |
| F | 439 | none | — | — |
| G | 429 | none | — | — |

| Category | A | B | C | D | E | F | G |
|---|---|---|---|---|---|---|---|
| text | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| table | 5/5 | 5/5 | 5/5 | 4/5 | 5/5 | 5/5 | 5/5 |
| figure | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| calculation | 5/5 | 4/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| not_in_book | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| false_premise | 1/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| **Total** | **26/27** | **26/27** | **27/27** | **26/27** | **27/27** | **27/27** | **27/27** |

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

**Run E.** A fresh full run after both fixes passed 27/27.

**Runs F and G — final.** Run F re-verified the full suite after enforcing empty
`label` on text/formula sources and rejecting blank questions (27/27). Run G
re-verified the full suite on the 429-chunk index after merging `Worked Example:`
headings with their bodies (27/27). Both were on 8–9 December 2026.

### Final result

The committed `data/eval_results.md` is a fresh full run from 10 December 2026,
after the calculator and citation fixes: **27/27 passed**, with no carried-over
answers, 429 chunks and hybrid retrieval. It includes the per-question model,
sources and answer excerpt. The five calculator questions record `python`; the
out-of-book refusals record no model. The Groq fallback was available but not
needed.

### Untuned generalization set (20 questions)

`data/tricky_questions.json` is a second set written after the first review. It
was not adjusted against its own failures. X01–X05 are that reviewer's examples;
the other 15 were unseen. The committed `data/tricky_results.md` is a fresh run
from 10 December 2026 after the latest calculator fixes: **19/20 passed**.

The only failure is `X19` — "Explain overfitting to a beginner using the book's
wording" returns a correct, grounded answer (page 16, `[S3]`) that says
"overfits" rather than the exact keyword "overfitting". This is a false negative
in the keyword grader, not a wrong answer. An earlier run also failed `X06`
because the gate matched `predicted` but not `predict`; that was fixed in
`calc.py` and the question and check were left unchanged.

This is a better estimate of generalization than 27/27 on a set that was used
to fix failures. It is still not a measured accuracy figure: the checks are
heuristic and the answers were not independently re-verified by a human.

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

The cell-by-cell record was drafted by the AI agent at the candidate's request;
the candidate then checked it against the committed rendered pages and figure
crops.

## 4. Demo page and bonus checks

The optional web page was exercised in a real browser (Chromium at 1440 px,
plus a 390 px mobile viewport) against the live local server. The page is one
screen with three panels: chat and session history on the left, the answer in
the top-right, and the cited table or figure in the bottom-right. Screenshots
are committed as evidence:

- `data/verification/demo_table_view.png` — "Which algorithms scale poorly to
  big data?" The answer cites Table A.1.1; the lower-right panel renders all
  5 columns and 8 rows with the two `slow` cells, and the meta line shows the
  response time, the model and `hybrid` retrieval from the response headers.
- `data/verification/demo_figure_view.png` — the Figure 7.1.1 loan question.
  The decision-tree crop loads in the lower-right panel (`naturalWidth`
  1156 px), with its caption and page 33.
- `data/verification/demo_refusal.png` — an out-of-book question returns the
  refusal with no sources and no preview.
- `data/verification/demo_mobile_table.png` — the same table at 390 px; the
  page does not overflow horizontally and the table scrolls inside its panel.

Additional checks:

- **Session history.** Both questions appear in the in-tab history; **Clear**
  empties it and hides the section. History lives in JavaScript only, so it
  disappears on reload and is never sent to the server.
- **Speed line.** The displayed time comes from `X-Response-Time-Ms`; the
  model and `retrieval hybrid` come from `X-Model` and `X-Retrieval-Mode`.
  The JSON body is unchanged.
- **Previews as API.** `GET /preview/table/Table A.1.1` → 200 with the 8 rows;
  `GET /preview/figure/Figure 7.1.1` → 200 with `/figures/fig_7_1_1.png`;
  the PNG is 27,130 bytes and starts with the PNG signature. Unknown names
  return 404.
- **Citation normalization.** One live generated answer used `[1]` instead of
  `[S1]`. Bare `[n]` is rewritten only when the answer has no `[S#]` markers and
  every number is a real source, so `[0, 1]` stays an interval. An answer with
  no citation returns an empty `sources` list.

These extras are deliberately separated from the required contract: a reviewer
can test `POST /ask` with `curl` and never touch the page.

## 5. Real mistakes, with causes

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

### Mistake 7 — worked-example titles became separate chunks

**Symptom.** The audit against the task text found that "Worked Example: Reading
a fitted model" was a 38-character chunk of its own, while the explanation was a
different chunk. A question about the example retrieved the title and body as
two passages: technically the example was cut in half.

**Cause.** The extractor emits the bold title as its own text block. The chunker
treated every block as one chunk, which is right for paragraphs but wrong for a
title that belongs to the block below it.

**Fix.** When a block starts with `Worked Example:` and the next block has the
same page and section, `chunk.py` merges them and stores one chunk under the
body's ID, so later IDs do not shift. Ten examples were merged, the count went
from 439 to 429, and the index was rebuilt. Added
`test_worked_example_heading_stays_with_its_body`.

**Evidence.** The live answer to "What does the worked example about reading a
fitted model show?" now quotes the whole example and cites page 16. The final
full run (G) passed 27/27 with the 429-chunk index.

### Mistake 8 — the model sometimes cited `[1]` instead of `[S1]`

**Symptom.** While testing the bonus page, a live Figure 7.1.1 answer cited
`[1]` four times. The UI styles `[S1]`, and `cited_sources` only maps
`[S1]`-style markers, so the answer looked uncited and the sources fell back to
the first retrieved passage instead of the passage the model meant.

**Cause.** The prompt asks for `[S1]`, and most runs comply, but Gemini
occasionally emits a plain `[1]`. Nothing normalized the two forms, so behavior
silently depended on the model's formatting.

**Fix.** `normalize_citations` rewrites bare `[n]` to `[Sn]` before refusal
detection and source mapping. A later review found the first version too eager:
it rewrote intervals such as `[0, 1]` and mixed `[S#]`/`[n]` answers. It now
rewrites only when there are no `[S#]` markers and every number is a real
source, and an uncited answer returns `[]` instead of borrowing the top
passage. Added `test_bare_citations_are_normalized_to_s_form`,
`test_citation_normalization_leaves_ambiguous_numbers_alone` and
`test_uncited_answer_gets_no_sources`.

**Evidence.** The same figure question now returns `[S1]` citations on repeated
runs, and the source is Figure 7.1.1, page 33.

Two smaller mistakes are worth recording: figure captions that wrapped onto a
second line lost the continuation (fixed by absorbing caption lines until the
body font returns), and the first embedding build burst through the 100
texts/minute quota (fixed with 30-text batches, a 20-second pause and partial
saves).

## 6. Limitations of this evaluation

- The checker verifies refusal, source type/page and a few required terms. It
  does not prove that every sentence is supported by the source; that needs a
  human or a stronger entailment check.
- LLM answers vary between runs even at temperature 0.1. A question that passes
  once can fail on a different sample.
- The free tier moves between models when quota runs out. The committed 10
  December answers came from `gemini-3.5-flash-lite` because the primary model's
  daily quota was exhausted; arithmetic and threshold refusals record `python`
  or no model. Earlier runs used a mix of `gemini-3.5-flash` and the lite
  fallback.
- The test set is small and written by the same people who built the system.
  It is a regression suite, not a benchmark.
- The Dockerfile was not built because Docker is not installed on the build
  machine; the local venv path is the tested one.

## 7. How to reproduce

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

