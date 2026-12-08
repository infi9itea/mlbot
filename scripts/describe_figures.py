"""Describe every figure once with Gemini vision, so figures become searchable.

Writes data/figures.json. The file is committed so a reviewer can build the
index without spending vision quota. Re-running only fills in missing figures
unless --force is passed.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.gemini import generate  # noqa: E402

PROMPT = """You are building a search index for a machine-learning textbook.

Figure: {label} (page {page})
Caption: {caption}
Text found inside the figure: {inner}

Describe this figure for retrieval. Say what it shows, name every axis, label,
number and category that matters, and state the takeaway a reader would want.
Write 60-110 words of plain prose, then 5-10 short keyword phrases.

Return JSON only:
{{"description": "...", "keywords": ["...", "..."]}}"""


def parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 2)[-1]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="redo existing descriptions")
    parser.add_argument("--only", default="", help="comma-separated labels, e.g. 7.1.1")
    args = parser.parse_args()

    extracted = json.loads(settings.extracted_path.read_text(encoding="utf-8"))
    figures = extracted["figures"]

    existing: dict[str, dict] = {}
    if settings.figures_path.exists():
        for item in json.loads(settings.figures_path.read_text(encoding="utf-8")):
            existing[item["label"]] = item

    only = {part.strip() for part in args.only.split(",") if part.strip()}
    changed = False
    for fig in figures:
        label = fig["label"]
        if only and label.replace("Figure ", "") not in only:
            continue
        if label in existing and existing[label].get("description") and not args.force:
            continue
        prompt = PROMPT.format(
            label=label,
            page=fig["page"],
            caption=fig["caption"],
            inner=fig["figure_text"] or "(none - labels are drawn as curves or pixels)",
        )
        print(f"  describing {label} (p{fig['page']}) ...", flush=True)
        raw = generate(prompt, image=ROOT / fig["image"], temperature=0.2, max_tokens=700, json_mode=True)
        try:
            parsed = parse_json(raw)
        except json.JSONDecodeError:
            print(f"    !! unparsable JSON, storing raw text: {raw[:120]!r}")
            parsed = {"description": raw, "keywords": []}
        existing[label] = {
            "label": label,
            "page": fig["page"],
            "caption": fig["caption"],
            "image": fig["image"],
            "description": parsed.get("description", "").strip(),
            "keywords": [str(k).strip() for k in parsed.get("keywords", []) if str(k).strip()],
            "model": settings.gemini_model,
        }
        changed = True
        settings.figures_path.write_text(
            json.dumps([existing[k] for k in sorted(existing)], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        time.sleep(1.2)

    if changed:
        print(f"wrote {settings.figures_path}")
    else:
        print("nothing to do")
    print(f"described: {sum(1 for v in existing.values() if v.get('description'))}/{len(figures)}")


if __name__ == "__main__":
    main()
