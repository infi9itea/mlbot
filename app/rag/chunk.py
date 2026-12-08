"""Turn extracted PDF elements into retrieval chunks.

One chunk is the smallest unit that still answers a question on its own:

* a text paragraph (the PDF's own block, never split mid-sentence),
* one whole table as Markdown (splitting a table destroys its meaning),
* one whole figure: caption + vision description + in-figure text,
* a formula paragraph.

Tables and figures are atomic on purpose: an answer that cites half a table is
worse than no answer.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from app.config import settings

CHUNK_VERSION = 4


def clean(text: str) -> str:
    return re.sub(r"[ \t]+", " ", text).strip()


def table_text(table: dict) -> str:
    header = [clean(str(c)) for c in table["header"]]
    lines = [f"{table['label']}. {clean(table['caption'])}", ""]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("|" + "|".join("---" for _ in header) + "|")
    for row in table["rows"]:
        padded = [clean(str(c)) for c in row] + [""] * (len(header) - len(row))
        lines.append("| " + " | ".join(padded[: len(header)]) + " |")
    return "\n".join(lines)


def figure_text(figure: dict) -> str:
    parts = [f"{figure['label']}. {clean(figure['caption'])}"]
    if figure.get("description"):
        parts.append(clean(figure["description"]))
    if figure.get("keywords"):
        parts.append("Keywords: " + ", ".join(figure["keywords"]))
    if figure.get("figure_text"):
        parts.append("Text inside the figure: " + clean(figure["figure_text"]))
    return "\n".join(parts)


def source_label(kind: str, label: str, section: str) -> str:
    if kind in {"table", "figure"}:
        return label
    if kind == "formula":
        return f"Formula, {section}"
    return section


def build_chunks() -> list[dict]:
    extracted = json.loads(settings.extracted_path.read_text(encoding="utf-8"))
    figures = {}
    if settings.figures_path.exists():
        figures = {
            item["label"]: item
            for item in json.loads(settings.figures_path.read_text(encoding="utf-8"))
        }

    chunks: list[dict] = []
    counters = {"text": 0, "formula": 0}

    for element in extracted["texts"]:
        kind = element["type"] if element["type"] in {"text", "formula"} else "text"
        counters[kind] += 1
        chunk_id = f"{kind}-p{element['page']:03d}-{counters[kind]:02d}"
        text = clean(element["text"])
        section = element["section"]
        chunks.append(
            {
                "id": chunk_id,
                "type": kind,
                "label": source_label(kind, "", section),
                "section": section,
                "page": int(element["page"]),
                "text": text,
                "embed_text": f"{section}. {text}",
            }
        )

    for table in extracted["tables"]:
        body = table_text(table)
        base_id = table["label"].replace("Table ", "").replace(".", "-")
        chunks.append(
            {
                "id": "table-" + base_id,
                "type": "table",
                "label": table["label"],
                "section": table["section"],
                "page": int(table["page"]),
                "text": body,
                "embed_text": f"{table['section']}. {table['label']}. {body}",
            }
        )
        # A full table embeds poorly when the question asks about one row
        # ("does a decision tree need scaling?"). Each row gets its own chunk,
        # with the header attached so the values keep their meaning.
        header = [clean(str(c)) for c in table["header"]]
        for number, row in enumerate(table["rows"], start=1):
            cells = [clean(str(c)) for c in row] + [""] * (len(header) - len(row))
            filled = [(h, v) for h, v in zip(header, cells) if v]
            if len(filled) < 2:
                continue
            facts = ". ".join(f"{h}: {v}" for h, v in filled)
            markdown = "\n".join(
                [
                    f"{table['label']}. {clean(table['caption'])}",
                    "| " + " | ".join(header) + " |",
                    "|" + "|".join("---" for _ in header) + "|",
                    "| " + " | ".join(cells[: len(header)]) + " |",
                ]
            )
            chunks.append(
                {
                    "id": f"table-{base_id}-r{number:02d}",
                    "type": "table",
                    "label": table["label"],
                    "section": table["section"],
                    "page": int(table["page"]),
                    "text": f"{markdown}\nRow: {facts}.",
                    "embed_text": f"{table['section']}. {table['label']}. {facts}.",
                }
            )

    for figure in extracted["figures"]:
        described = figures.get(figure["label"], {})
        merged = {**figure, **described}
        body = figure_text(merged)
        chunks.append(
            {
                "id": "figure-" + figure["label"].replace("Figure ", "").replace(".", "-"),
                "type": "figure",
                "label": figure["label"],
                "section": figure["section"],
                "page": int(figure["page"]),
                "text": body,
                "embed_text": f"{figure['section']}. {body}",
            }
        )

    chunks.sort(key=lambda c: (c["page"], {"text": 0, "formula": 1, "table": 2, "figure": 3}[c["type"]], c["id"]))
    return chunks


def main() -> None:
    chunks = build_chunks()
    out = settings.data_dir / "chunks.json"
    out.write_text(
        json.dumps({"version": CHUNK_VERSION, "chunks": chunks}, indent=1, ensure_ascii=False),
        encoding="utf-8",
    )
    by_type: dict[str, int] = {}
    for chunk in chunks:
        by_type[chunk["type"]] = by_type.get(chunk["type"], 0) + 1
    print(f"wrote {out} ({len(chunks)} chunks: {by_type})")


if __name__ == "__main__":
    main()
