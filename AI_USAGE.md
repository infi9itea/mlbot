# AI usage

This project was built with AI assistance. This file records what the AI did,
what I did, and where it went wrong. It is deliberately specific: "used AI for
some parts" would not be an honest disclosure.

## Tools

| Tool | What it was used for |
|---|---|
| OpenCode coding agent (DeepSeek V4.1 Flash Free) | Drafting most of the Python, running extraction/retrieval experiments, debugging, drafting documentation |
| Gemini API — `gemini-3.5-flash` / `gemini-3.5-flash-lite` / `gemini-3-flash-preview` | Runtime answers; one-time vision descriptions for the 18 figures |
| Groq API — `openai/gpt-oss-120b` | Text-only fallback when every Gemini model is out of quota; same grounded prompt |
| Gemini API — `gemini-embedding-001` | Chunk and query embeddings |
| Gemini free tier / AI Studio | Creating the API key and checking quota behaviour |

No code, text or figure description was copied from another person's project.
The book itself is the only external content in the repository.

## What the AI produced

- **Most of the implementation.** The extraction heuristics, chunker, index
  builder, retriever, calculator, FastAPI layer, tests and evaluation harness
  were drafted by the coding agent from my requirements and debugged in
  conversation. I set the constraints and approved the direction.
- **All 18 figure descriptions.** Each crop was sent once to Gemini vision with
  a prompt asking for axes, thresholds, trend and visible labels. The
  descriptions are committed in `data/figures.json`; the PNGs are committed so
  they can be checked against the source.
- **The table and figure verification pass.** The agent rendered pages 16, 18,
  33, 35 and 47, compared every cell/edge with the extraction and wrote
  `VERIFICATION.md`. The renders are committed, and I checked the extracted
  tables and figures against those pages myself.
- **Documentation drafts.** README, ARCHITECTURE and this file were drafted by
  the agent, then corrected against the actual code. I reviewed the final text.
- **The evaluation questions.** Drafted with AI help, then re-checked against
  the PDF.

## What I did

- Set the requirements: exact API schema, page numbers, the four source types,
  refusal behaviour, false-premise handling, arithmetic in Python.
- Chose the constraints: Gemini free tier, no GPU, a separate repository, and a
  demo that runs locally.
- Followed the build at a high level, looked at the extraction previews and
  evaluation summaries, and approved the direction of the fixes.
- Asked the agent to complete the table and figure verification; the rendered
  pages and cell-by-cell record are in `VERIFICATION.md`. I reviewed that
  evidence, walked through the code and recorded the demo myself.
- Verified the figure descriptions against the cropped images and re-checked
  the evaluation questions against the PDF.

I am not claiming that I typed the implementation. The honest split is: the
agent drafted the code and ran the experiments; I set the direction and did the
final verification. I did not rewrite the implementation from scratch, but I
walked through every module and questioned anything I could not explain or
defend.

## An AI idea I did not accept

The agent's first table extractor used `pdfplumber.find_tables()`, on the
assumption that the book's tables were drawn with rules. I did not accept that
approach once the first preview was rendered: it found none of the 15 real
tables and invented tables inside ordinary paragraphs. The book separates
columns with spacing, not lines, so an automatic "table detector" was guessing.
We replaced it with deterministic reconstruction from PyMuPDF word coordinates
(`app/rag/extract.py`) and checked the result against rendered pages. The
rejected approach is also recorded as Mistake 1, because the failure was real,
not hypothetical.

## Prompts that matter

The runtime prompt is in `app/rag/answer.py` (`SYSTEM`). It is the part that
decides whether the product is trustworthy, so it is short and explicit:

- use only the numbered sources;
- cite every fact with `[S1]`-style markers;
- refuse with the exact sentence when the answer is absent;
- correct a false premise instead of agreeing with it;
- never do arithmetic;
- keep exact numbers, thresholds and names.

The figure-description prompt is in `scripts/describe_figures.py`. It asks for
a factual description (chart type, axes, ranges, labels, thresholds, direction)
and explicitly forbids guessing values that are not visible.

## AI mistakes that were caught

These are real failures from the build, not hypotheticals. More detail is in
[TEST_REPORT.md](TEST_REPORT.md).

1. **`pdfplumber` produced false tables.** The first extraction attempt used
   `find_tables()`. The book draws no rules, so it found no real tables and
   invented tables in body text. The preview made the error obvious; we rejected
   that approach and switched to coordinate reconstruction.
2. **Thinking tokens truncated answers.** Gemini 3 models think by default. On
   short factual questions the thoughts consumed the output budget and the
   visible answer was cut off. Setting `thinkingBudget: 0` (and retrying without
   the field on HTTP 400) fixed it.
3. **Whole-table embeddings hid one-row facts.** P2 ("do decision trees need
   feature scaling?") failed because the decision-tree table chunk averaged all
   rows. Adding one chunk per row, with the header attached, fixed retrieval.
4. **The row-chunk fix broke table aggregates.** Row chunks share their table's
   label, so the table-identifier boost started returning a single row. C2
   ("mean price in Table 1.2.1") fell through to the LLM. `by_label` now prefers
   the canonical full table and the calculator ignores row chunks.
5. **The demo's own house-price prompt failed.** Five row chunks of Table 1.2.1
   filled the top six results and pushed the §3.2 passage that defines the
   weights to rank 7, so the calculator had nothing to use. The suite passed
   because its C1 wording ranks §3.2 higher. `diversify` now caps row chunks at
   two per table; both demo wordings return $179,500 from Python.
6. **A named table was in context but missing from `sources`.** B2 failed one
   full run even though Table 3.5.1 was at rank 3: the lite model cited the
   prose at rank 1, and the identifier boost only inserted a named table when
   it was absent. The boost now promotes the named chunk to rank 1, and
   `ensure_named_source` guarantees it in `sources` unless the answer is a
   refusal.
7. **Caption truncation.** Figure captions that wrapped onto a second line lost
   their continuation. The caption collector now absorbs the following lines
   until the body text font returns.
8. **Embedding quota bursts.** The first index build sent all chunks at once and
   hit the 100-texts/minute limit. Batching 30 with a 20-second pause and
   partial saves made the build resumable.
9. **A worked-example title was a chunk of its own.** The extractor emits the
   bold "Worked Example:" line as a separate block, and the chunker turned it
   into a 40-character chunk while the explanation became another. That cut a
   worked example in half. The audit against the task text caught it; the
   chunker now merges the title with the following paragraph. Ten examples were
   merged (439 → 429 chunks) and the index was rebuilt.
10. **Bare `[1]` citations.** A live figure answer cited `[1]` instead of
    `[S1]`. The source mapper only understood `[S1]`, so it fell back to the
    first retrieved passage. Caught while testing the bonus page; the answer is
    now normalized before sources are mapped, with a unit test.
11. **Even-count median in table columns.** `table_column()` took the upper
    middle value, so `[1, 2, 3, 4]` returned `3` instead of `2.5`. The
    explicit-list handler already had the right rule. Caught by an external
    review; both handlers now call one `median()` helper, with regression
    tests.
12. **A missing house-model input became zero.** With only the area or only the
    age, `house_linear()` filled the other with `0.0` and produced a confident
    price. It now asks for the missing input instead of guessing, with a
    regression test. The same review also found that cached embeddings were
    keyed only on chunk IDs; both caches are now keyed on a content/model/dim
    fingerprint.
13. **The calculator answered ordinary questions.** "Total number of tables in
    chapters 3 and 4?" became `3 + 4 = 7`, and "Why does the book split data
    70/15/15?" became `70/15/15 = 0.3111`. A request gate now keeps counting and
    "why" questions out of the calculator.
14. **Thousands separators became list separators.** "15 percent of 1,200"
    returned `0.15` and "mean of 1,000 and 3,000" returned `1`. `normalise()`
    now strips digit-grouping commas before any handler parses numbers.
15. **A retrieved example table answered an out-of-book question.** "Average
    price of a house in London?" returned the mean of the book's five-row toy
    table. Table aggregates now require the question to name a table.
16. **Citation cleanup rewrote intervals and invented sources.** `[0, 1]` became
    `[S0, S1]`, and an uncited answer still borrowed the top passage. Bare
    numbers are rewritten only when every one is a real source and the answer
    has no `[S#]` markers; uncited answers now return `[]`.
17. **The fresh question set found a gate gap.** "What does the fitted model
    predict for a 90 m2 house?" refused because the calculator gate matched
    `predicted` but not `predict`. The 20-question set is kept unchanged as
    evidence; the gate now accepts both forms, and the fix was checked directly.
18. **"What is" became a subtraction operator.** "What is discussed on pages
    3-5?" returned `-2` and "What is the typical range for k, 5-10?" returned
    `-5`. Bare expressions now have to be the whole question, via `fullmatch`,
    rather than a substring anywhere in it.
19. **Thousands stripping was too blunt.** "What is the sum of 100,200 and
    300?" became `100,500`. An ambiguous mix of grouped and ungrouped numbers
    now asks for clarification; `1,000 and 3,000` still computes.
20. **Only one filler word was allowed.** "What is the mean of the numbers 2, 4
    and 6?" fell through to a model that is forbidden to do arithmetic. The
    list pattern now allows repeated filler words.
21. **"How many" blocked a valid cost question.** removing it from the gate let
    "how many thousand dollars would a 120 m2 house that is 10 years old cost?"
    reach the calculator.
22. **Filtered table aggregates ignored the filter.** "Mean price of houses
    larger than 100 m2 in Table 1.2.1?" returned the whole-column mean, 274.6.
    The handler now uses an allowlist: after removing the table label, the
    aggregate word and the column name, only neutral filler may remain.
    Anything else ("built after 2010", "first three houses") falls through,
    while "over all five houses" still computes.
23. **The rate limiter trusted a spoofable header.** `_client_ip()` took the
    first `X-Forwarded-For` value, so a caller could mint a new bucket per
    request. It now ignores the header unless a trusted proxy count says how
    far right to look.
24. **Retrieval mode was shared state.** `last_mode` lived on the singleton
    retriever, so concurrent requests could overwrite each other's header.
    `search()` now returns `(hits, mode)` per call.
25. **Generation could hang for minutes, and query embeddings had no budget.**
    Three models, four retries and 90s timeouts multiplied. Generation is now
    bounded by an overall deadline: when it expires, an expired flag breaks out
    of both the model and thinking loops into the Groq section, and without a
    Groq key it raises `GeminiError` for HTTP 503. Query embeddings get a
    separate 6s / 2-attempt budget; when spent they raise so retrieval
    degrades to BM25 instead of waiting on a slow embedding service.

## What the AI did *not* do

- It did not decide that an answer was correct. I re-checked the expected
  numbers and pages in `data/questions.json` against the PDF.
- It did not verify the figure descriptions against the images; I did that
  against the committed crops.
- It did not change the repository visibility, rotate the API keys or set up a
  deployment; those are my account tasks. I recorded the demo video myself.

## Disclosure statement

I used an AI coding agent, the Gemini API and a Groq text fallback as described
above. The requirements, constraints and final decisions are mine. I walked
through every module, checked the tables and figures against the rendered
pages, and recorded the demo myself. Anything I could not verify is recorded
here rather than claimed. The repository visibility and key rotation are still
my tasks.
