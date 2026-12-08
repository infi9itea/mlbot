# AI usage

This project was built with AI assistance. This file records what the AI did,
what I did, and where it went wrong. It is deliberately specific: "used AI for
some parts" would not be an honest disclosure.

## Tools

| Tool | What it was used for |
|---|---|
| OpenCode coding agent (DeepSeek V4.1 Flash Free) | Drafting most of the Python, running extraction/retrieval experiments, debugging, drafting documentation |
| Gemini API — `gemini-3.5-flash` / `gemini-3.5-flash-lite` / `gemini-3-flash-preview` | Runtime answers; one-time vision descriptions for the 18 figures |
| Gemini API — `gemini-embedding-001` | Chunk and query embeddings |
| Gemini free tier / AI Studio | Creating the API key and checking quota behaviour |

No code, text or figure description was copied from another person's project.
The book itself is the only external content in the repository.

## What the AI produced

- **Most of the implementation.** The extraction heuristics, chunker, index
  builder, retriever, calculator, FastAPI layer, tests and evaluation harness
  were drafted by the coding agent from my requirements and debugged in
  conversation. I chose the architecture and accepted or rejected each change.
- **All 18 figure descriptions.** Each crop was sent once to Gemini vision with
  a prompt asking for axes, thresholds, trend and visible labels. The
  descriptions are committed in `data/figures.json`; the PNGs are committed so
  they can be checked against the source.
- **Documentation drafts.** README, ARCHITECTURE and this file were drafted by
  the agent, then corrected against the actual code.
- **The evaluation questions.** Drafted with AI help, then reviewed and kept
  only where the expected answer could be verified in the PDF.

## What I did

- Set the requirements: exact API schema, page numbers, the four source types,
  refusal behaviour, false-premise handling, arithmetic in Python.
- Decided the stack (FastAPI, PyMuPDF, Gemini free tier, FAISS + BM25) and the
  no-GPU constraint.
- Ran the pipeline, inspected every table preview and every figure crop, and
  rejected approaches that produced wrong data (see below).
- Ran the 27-question evaluation, read the failures, and chose the fixes.
- Reviewed the code module by module and can explain the retrieval and answer
  paths without the agent.
- Recorded the demo and wrote/edited the submission text.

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
   invented tables in body text. I rejected the output after comparing it with
   the rendered pages and switched to coordinate reconstruction.
2. **Thinking tokens truncated answers.** Gemini 3 models think by default. On
   short factual questions the thoughts consumed the output budget and the
   visible answer was cut off. Setting `thinkingBudget: 0` (and retrying without
   the field on HTTP 400) fixed it.
3. **Whole-table embeddings hid one-row facts.** P2 ("do decision trees need
   feature scaling?") failed because the decision-tree table chunk averaged all
   rows. Adding one chunk per row, with the header attached, fixed retrieval.
4. **Caption truncation.** Figure captions that wrapped onto a second line lost
   their continuation. The caption collector now absorbs the following lines
   until the body text font returns.
5. **Embedding quota bursts.** The first index build sent all chunks at once and
   hit the 100-texts/minute limit. Batching 30 with a 20-second pause and
   partial saves made the build resumable.

## What the AI did *not* do

- It did not decide that an answer was correct. Every expected number and page
  in `data/questions.json` was checked against the PDF.
- It did not verify the figure descriptions against the images; that is a human
  task, listed in `TASKS_FOR_YOU.md`.
- It did not make the repository private, rotate the key or record the video.

## Disclosure statement

I used an AI coding agent and the Gemini API as described above. The design
decisions, verification and final review are mine. I can explain and modify
every part of the code, and I have listed the parts I checked myself in
`TASKS_FOR_YOU.md`.
