"""Reconnaissance: how are tables/figures/captions actually laid out?

Prints a per-page summary so we can design the extractor from evidence,
not assumptions.
"""

from __future__ import annotations

import re
from collections import Counter

import pymupdf
import pdfplumber

PDF = "data/Machine_Learning_Essentials.pdf"

CAPTION_RE = re.compile(r"^(Table|Figure)\s+([A-Z]?\d+(?:\.\d+)*)\.")
HEADING_RE = re.compile(r"^(\d+(?:\.\d+)*)\s+([A-Z][^\n]{1,80})$")


def main() -> None:
    doc = pymupdf.open(PDF)
    print(f"pages={doc.page_count}")
    total_tables = 0
    total_figs = 0
    total_images = 0

    with pdfplumber.open(PDF) as plumber:
        for i, page in enumerate(doc, start=1):
            text = page.get_text("text")
            drawings = page.get_drawings()
            images = page.get_images(full=True)
            blocks = page.get_text("dict")["blocks"]
            text_blocks = [b for b in blocks if b.get("type") == 0]

            # font sizes present
            sizes: Counter[float] = Counter()
            for b in text_blocks:
                for line in b["lines"]:
                    for span in line["spans"]:
                        sizes[round(span["size"], 1)] += len(span["text"].strip())

            caps = [ln.strip() for ln in text.splitlines() if CAPTION_RE.match(ln.strip())]
            headings = [ln.strip() for ln in text.splitlines() if HEADING_RE.match(ln.strip())]

            ptable = plumber.pages[i - 1]
            t_lines = ptable.find_tables(table_settings={"vertical_strategy": "lines", "horizontal_strategy": "lines"})
            t_text = ptable.find_tables(table_settings={"vertical_strategy": "text", "horizontal_strategy": "text"})

            total_tables += len(t_lines)
            total_figs += sum(1 for c in caps if c.startswith("Figure"))
            total_images += len(images)

            flag = "T" if t_lines else ("t" if t_text else " ")
            print(
                f"p{i:02d} {flag} blocks={len(text_blocks):3d} draw={len(drawings):4d} "
                f"img={len(images):2d} tl={len(t_lines):2d} tt={len(t_text):2d} "
                f"caps={len(caps)} head={len(headings)} maxfont={max(sizes) if sizes else 0}"
            )
            for c in caps:
                print("     CAP:", c[:100])
            for h in headings:
                print("     HEAD:", h[:80])
            if t_lines:
                for t in t_lines:
                    try:
                        print("     TL bbox=", [round(x) for x in t.bbox], "rows=", len(t.rows), "extract=", t.extract()[:2])
                    except Exception as exc:  # noqa: BLE001
                        print("     TL extract failed:", exc)

    print(f"\nTOTAL lines-tables={total_tables} figure-captions={total_figs} embedded-images={total_images}")


if __name__ == "__main__":
    main()
