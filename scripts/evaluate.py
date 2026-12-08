"""Run the question set through the same pipeline as POST /ask and grade it.

Usage:
    python scripts/evaluate.py            # uses cache, answers only what is missing
    python scripts/evaluate.py --refresh  # re-answers everything
    python scripts/evaluate.py --only C1,C2

Writes data/eval_results.json (machine readable) and data/eval_results.md
(a table for TEST_REPORT.md). Results are cached after every answer, so a quota
error does not throw away the questions already answered.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.rag.answer import REFUSAL, answer, is_refusal  # noqa: E402

CACHE_PATH = settings.data_dir / "eval_cache.json"
RESULTS_PATH = settings.data_dir / "eval_results.json"
REPORT_PATH = settings.data_dir / "eval_results.md"


def load_cache() -> dict:
    if CACHE_PATH.exists():
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    return {}


def grade(item: dict, checks: dict) -> tuple[bool, list[str]]:
    if item.get("error"):
        return False, [f"error: {item['error']}"]
    answer_text = item.get("answer", "")
    sources = item.get("sources", [])
    refusal = is_refusal(answer_text)
    notes: list[str] = []
    ok = True

    want_refusal = checks.get("refusal")
    if want_refusal is True:
        if not refusal:
            ok = False
            notes.append("expected a refusal")
        if sources:
            ok = False
            notes.append("refusal must have no sources")
        return ok, notes
    if refusal:
        return False, ["unexpected refusal"]

    wanted_type = checks.get("type")
    if wanted_type and not any(s["type"] == wanted_type for s in sources):
        ok = False
        notes.append(f"no source of type {wanted_type}")

    pages = checks.get("pages")
    if pages and not any(s["page"] in pages for s in sources):
        ok = False
        notes.append(f"no source on pages {pages}")

    text = answer_text.lower()
    any_terms = checks.get("any", [])
    if any_terms and not any(term.lower() in text for term in any_terms):
        ok = False
        notes.append(f"missing any of {any_terms}")

    all_terms = checks.get("all", [])
    if all_terms and not all(term.lower() in text for term in all_terms):
        ok = False
        notes.append(f"missing one of {all_terms}")

    return ok, notes


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--only", default="")
    args = parser.parse_args()

    payload = json.loads((settings.data_dir / "questions.json").read_text(encoding="utf-8"))
    questions = payload["questions"]
    only = {part.strip() for part in args.only.split(",") if part.strip()}
    if only:
        questions = [q for q in questions if q["id"] in only]

    previous: dict[str, dict] = {}
    if only and RESULTS_PATH.exists():
        previous = {
            item["id"]: item
            for item in json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
        }

    cache = load_cache()
    if args.refresh and not only:
        cache = {}
    fresh: dict[str, dict] = {}

    for question in questions:
        cached = cache.get(question["id"])
        if (
            cached
            and not args.refresh
            and cached.get("question") == question["question"]
        ):
            item = cached
            print(f"{question['id']:<3} cached")
        else:
            print(f"{question['id']:<3} asking: {question['question'][:70]} ...", flush=True)
            started = time.perf_counter()
            try:
                result = answer(question["question"])
                item = {
                    "id": question["id"],
                    "category": question["category"],
                    "question": question["question"],
                    "answer": result.answer,
                    "sources": result.sources,
                    "model": result.model,
                    "retrieval_mode": result.retrieval_mode,
                    "used_calculator": result.used_calculator,
                    "latency_s": round(time.perf_counter() - started, 2),
                }
            except Exception as exc:  # keep going; the cache resumes later
                item = {
                    "id": question["id"],
                    "category": question["category"],
                    "question": question["question"],
                    "answer": "",
                    "sources": [],
                    "error": f"{type(exc).__name__}: {str(exc)[:300]}",
                    "latency_s": round(time.perf_counter() - started, 2),
                }
            cache[question["id"]] = item
            CACHE_PATH.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")

        passed, notes = grade(item, question["checks"])
        fresh[question["id"]] = {**item, "passed": passed, "notes": notes}
        mark = "PASS" if passed else "FAIL"
        print(f"     {mark}" + (f" ({'; '.join(notes)})" if notes else ""))

    merged = {**previous, **fresh}
    results = [merged[q["id"]] for q in payload["questions"] if q["id"] in merged]

    RESULTS_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    by_category: dict[str, list[bool]] = {}
    for item in results:
        by_category.setdefault(item["category"], []).append(item["passed"])

    scope = "full suite"
    if only:
        scope = "partial re-run of " + ", ".join(sorted(fresh))
    lines = [
        "# Evaluation run",
        "",
        f"- Date: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        f"- Scope: {scope}" + (f" ({total - len(fresh)} results carried over from the last full run)" if only else ""),
        f"- Model configured: `{settings.gemini_model}` (fallback `{settings.gemini_fallback_model}`)",
        f"- Chunks: {json.loads((settings.index_dir / 'meta.json').read_text(encoding='utf-8'))['count'] if (settings.index_dir / 'meta.json').exists() else 'unknown'}",
        f"- Result: **{passed}/{total} passed**",
        "",
        "| Category | Passed | Total |",
        "|---|---|---|",
    ]
    for category, values in by_category.items():
        lines.append(f"| {category} | {sum(values)} | {len(values)} |")
    lines += [
        "",
        "| ID | Category | Result | Model | Sources | Answer |",
        "|---|---|---|---|---|---|",
    ]
    for item in results:
        sources = "; ".join(
            f"{s['label']} p{s['page']} ({s['type']})" for s in item.get("sources", [])
        ) or "none"
        answer_text = (item.get("answer") or item.get("error") or "").replace("|", "\\|").replace("\n", " ")
        if len(answer_text) > 180:
            answer_text = answer_text[:177] + "..."
        result = "PASS" if item["passed"] else "FAIL"
        model = item.get("model") or "-"
        lines.append(
            f"| {item['id']} | {item['category']} | {result} | {model} | {sources} | {answer_text} |"
        )
    lines += ["", "## Failures", ""]
    failures = [item for item in results if not item["passed"]]
    if not failures:
        lines.append("None.")
    else:
        for item in failures:
            lines.append(
                f"- **{item['id']}** ({item['category']}): {item['question']}  \n"
                f"  answer: {item.get('answer') or item.get('error')}  \n"
                f"  notes: {', '.join(item['notes'])}"
            )
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n{passed}/{total} passed; wrote {RESULTS_PATH} and {REPORT_PATH}")
    if passed < total:
        print(f"refusals: {sum(1 for r in results if is_refusal(r.get('answer','')))}")


if __name__ == "__main__":
    main()
