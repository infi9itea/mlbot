# mlbot

A small, grounded question-answering service for the 48-page book
**Machine Learning Essentials**. It answers questions about the text, the 15
tables, the 18 figures and the formulas, does arithmetic in Python, cites the
page it used, and says *"The book does not cover this."* when the book has no
answer.

## API

`POST /ask`

```json
{"question": "According to Table A.1.1, which algorithms scale poorly to big data?"}
```

```json
{
  "answer": "k-Nearest Neighbours and Kernel SVM both scale slowly to big data [S1].",
  "sources": [
    {
      "section": "A.1 Algorithm Selection Guide",
      "page": 47,
      "type": "table",
      "label": "Table A.1.1"
    }
  ]
}
```

- `page` is the PDF page, 1–48.
- `type` is one of `text`, `table`, `figure`, `formula`.
- `label` is the table/figure number, and an empty string for `text` and
  `formula` sources.
- `sources` is `[]` for refusals and for arithmetic that needs no passage.
- `GET /health` reports whether the index is loaded; `GET /` serves a demo page.

`POST /ask` also returns optional, non-breaking headers: `X-Response-Time-Ms`,
`X-Model` (`python` for calculator answers) and `X-Retrieval-Mode`. The JSON
body is exactly the contract above.

### Optional demo helpers

The demo page uses three read-only endpoints. They are not part of the required
contract and never change `/ask`:

- `GET /preview/table/{label}` returns the reconstructed header and rows for a
  table, e.g. `/preview/table/Table A.1.1`.
- `GET /preview/figure/{label}` returns the crop URL and caption for a figure.
- `GET /figures/{filename}` serves the committed PNG crop.

## Quick start

Requires Python 3.12 and a Gemini API key ([free tier](https://aistudio.google.com/apikey)).
A Groq key is optional and only used as a text fallback when every Gemini model
is out of quota; embeddings and figure descriptions still need Gemini.

```powershell
git clone https://github.com/infi9itea/mlbot.git
cd mlbot
uv venv .venv --python 3.12
uv pip install -r requirements.txt
Copy-Item .env.example .env      # then put your key in .env
.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

On macOS/Linux use `source .venv/bin/activate` and `python -m uvicorn ...`.
Open <http://127.0.0.1:8000/> for the demo page.

The retrieval index is committed, so the first request works without rebuilding
anything. If `data/index/` is missing, rebuild it (about 429 embedding calls):

```powershell
.venv\Scripts\python.exe -m app.rag.chunk
.venv\Scripts\python.exe -m app.rag.build_index
```

The build saves after every batch and resumes after a quota error.

## Docker

```powershell
docker build -t mlbot .
docker run --rm -p 8000:8000 --env-file .env mlbot
```

The Dockerfile is a standard `python:3.12-slim` build, but Docker was not
installed on the build machine, so the image itself was not exercised. The
container reads `$PORT`, so the same image works on Render or Cloud Run.
`.dockerignore` keeps `.env`, the venv and verification artefacts out of the
image; pass secrets with `--env-file` or the host's environment.

## Shared demo deployment (optional)

The repository is public in the submitted state, so the free Render plan can
build it directly. The service is not open: when `DEMO_PASSWORD` is set, every
page and endpoint except `/health` requires HTTP Basic auth (any username, the
shared password). The URL is unlisted and is only as private as the password,
so send both only to the reviewers.

1. Create a free Render account and choose **New → Blueprint**.
2. Select this repository; Render reads `render.yaml`.
3. Enter `GEMINI_API_KEY`, optionally `GROQ_API_KEY`, and a `DEMO_PASSWORD`.
4. Deploy. Open the `onrender.com` URL; the browser asks for a username and
   password. Use any username and the password you set.

The blueprint limits `/ask` to 30 requests per IP per hour and 300 per day
across the process. The client IP comes from the direct socket peer by default;
`TRUSTED_PROXY_COUNT` is 0 locally and 1 on Render, where the platform is the
only trusted proxy and appends the real client as the rightmost
`X-Forwarded-For` entry. A forged leftmost header cannot change the limit key.
The free instance sleeps after inactivity, so the first
request can take 30–60 seconds. If the Gemini quota is exhausted, text answers
continue through Groq and retrieval falls back to BM25. The password gate is
basic auth over the host's HTTPS; it is enough for a review link, not for
production.

Local runs leave `DEMO_PASSWORD` empty and stay open on `127.0.0.1`.

## Demo page extras (bonus)

`web/index.html` is still a thin client over `POST /ask`, but it adds three
things for a reviewer:

- **Source next to the answer.** When a source is a table or figure, the page
  fetches its preview and shows the reconstructed table, or the cropped figure
  image, in the lower-right panel. The source row keeps a **View** button.
- **Session history.** Every question in the current browser tab is kept in
  memory in a collapsible list in the left panel, with a **Clear** button.
  Reloading starts a new session; nothing is stored server-side.
- **Speed and model line.** The answer panel header shows the elapsed request
  time and the answering model from the response headers, e.g.
  `2.04 s · gemini-3.5-flash`.

The page is one screen with three panels: chat and history on the left, the
answer in the top-right, and the cited source in the bottom-right.

### Screenshots

| Empty state | Table answer |
|---|---|
| ![Demo page empty state](data/verification/demo_home.png) | ![Table A.1.1 answer and preview](data/verification/demo_table_view.png) |

| Figure answer | Mobile (390 px) |
|---|---|
| ![Figure 7.1.1 answer and preview](data/verification/demo_figure_view.png) | ![Table answer at 390 px](data/verification/demo_mobile_table.png) |

The calculator and refusal states are also in
[`data/verification/`](data/verification/).

These extras are optional: the API and the required JSON contract work without
them.

## Tests

```powershell
uv pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q
```

51 unit tests cover the calculator, table reconstruction, chunk integrity,
the API contract, source previews, citation normalization, table/row resolution
and the known-good numbers. The 27-question end-to-end suite is in
`data/questions.json` and is run with:

```powershell
.venv\Scripts\python.exe scripts\evaluate.py --refresh
```

See [TEST_REPORT.md](TEST_REPORT.md) for the full results.

## How it works

![Architecture diagram](docs/architecture.png)

1. **Extraction** — PyMuPDF gives words with coordinates. Tables are rebuilt
   from baselines and x-positions because this book draws no rules; figures are
   cropped and described once by Gemini vision, and those descriptions are
   committed.
2. **Chunking** — text is split at headings, one paragraph-sized block per
   chunk (about 500 characters). Tables, figures and formulas are atomic; a
   worked-example title stays with its body. Every table row also becomes a
   small chunk with the header attached, so a question about one row is not
   diluted by the whole table.
3. **Retrieval** — Gemini embeddings + FAISS (cosine) and BM25 are fused with
   reciprocal rank fusion. An explicit `Table 3.5.1` / `Figure 7.1.1` mention
   gets a direct boost. If the embedding call fails, retrieval degrades to BM25.
4. **Answering** - a strict prompt allows only the retrieved passages, requires
   `[S1]`-style citations, refuses when the answer is absent, and must correct a
   false premise rather than agree with it. Only cited passages are returned as
   sources. If every Gemini model is out of quota, a text-only Groq fallback
   answers with the same prompt; vision and embeddings never leave Gemini.
5. **Calculation** — house-price predictions, means, MSE/RMSE, percentages,
   sigmoid and similar questions are computed by a restricted AST evaluator, not
   by the model.

More detail in [ARCHITECTURE.md](ARCHITECTURE.md).

## Repository layout

```
app/
  main.py            FastAPI: /ask, /health, demo page, optional password gate
  config.py          settings from .env
  gemini.py          retries, model fallback, vision, embeddings
  groq.py            text-only fallback when Gemini quota is exhausted
  limits.py          in-memory rate limits for a shared demo
  rag/
    extract.py       PDF -> headings, paragraphs, tables, figure captions
    chunk.py         -> data/chunks.json
    build_index.py   embeddings + FAISS + BM25 -> data/index/
    retrieve.py      hybrid search + identifier boost
    calc.py          deterministic calculator
    answer.py        grounded prompt, citations, refusal
data/
  Machine_Learning_Essentials.pdf
  extracted.json     41 headings, 15 tables, 18 figures
  figures/           rendered crops (committed)
  figures.json       vision descriptions (committed)
  verification/      rendered source pages and demo-page screenshots
  chunks.json        429 chunks
  index/             prebuilt FAISS + BM25 index
  questions.json     27-question evaluation set
  tricky_questions.json   untuned 20-question generalization set
  tricky_results.md   fresh run of that set (19/20)
docs/
  architecture.png   pipeline diagram
scripts/
  evaluate.py        end-to-end evaluation
  make_architecture_diagram.py   renders the diagram from Pillow
web/index.html       demo page
tests/               51 unit tests
Dockerfile           reads $PORT; used by Render or Cloud Run
render.yaml          free Render blueprint with secrets and limits
```

## Evaluation

The 27-question suite has been run end-to-end seven times. Runs A, B and D each
failed one question: P2, then C2, then B2. Row-level table chunks fixed P2;
preferring the whole table when a question names one fixed C2; promoting a named
table and guaranteeing it in `sources` fixed B2. Runs C, E, F and G passed 27/27.
The committed `data/eval_results.md` is a fresh 10 December 2026 run after the
calculator and citation fixes: **27/27**, no carried-over answers, 429 chunks.
The suite covers 5 text, 5 table, 5 figure, 5 calculation, 5 not-in-book and 2
false-premise questions. Details, including the mistakes made while building
this, are in [TEST_REPORT.md](TEST_REPORT.md).

A second 20-question set (`data/tricky_questions.json`) was written after the
first review and recorded in `data/tricky_results.md`. X01–X05 are that
reviewer's own examples, so they act as regression checks; the other 15 were
unseen. Its fresh 10 December run scored **19/20**; the only failure is a keyword
false negative on a correct, grounded answer. Treat this as a rough
generalization check, not a measured accuracy figure.

## Limitations

- Free-tier Gemini quotas are small (20 requests/day for the main model). The
  service walks the Gemini fallbacks, then a Groq text model if its key is set,
  and returns HTTP 503 only when all of them fail.
- Figure answers rely on one vision-generated description per figure; the PNGs
  are committed so the descriptions can be checked.
- The extraction handles this book, not arbitrary PDFs. A different layout will
  need new heuristics.
- Answers are grounded but not formally verified; the evaluation is a
  heuristic checker plus manual review.

## Reading the code

[ARCHITECTURE.md](ARCHITECTURE.md) traces one question through extraction,
chunking, retrieval, calculation and answer generation, and records the
decisions worth defending.

## AI use

AI tools wrote most of the code, all figure descriptions and the first drafts
of these documents, under human direction and review. The exact split, the
prompts used and the mistakes that were caught are in
[AI_USAGE.md](AI_USAGE.md). The table and figure checks are in
[VERIFICATION.md](VERIFICATION.md).

