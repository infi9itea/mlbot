"""Print block/word geometry for pages with tricky layout."""

from __future__ import annotations

import sys

import pymupdf

PDF = "data/Machine_Learning_Essentials.pdf"

PAGES = [int(x) for x in sys.argv[1:]] or [6, 18, 33, 47]


def main() -> None:
    doc = pymupdf.open(PDF)
    for pno in PAGES:
        page = doc[pno - 1]
        print(f"\n{'=' * 78}\nPAGE {pno}  size={page.rect}\n{'=' * 78}")
        for b in page.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            txt = " ".join(
                span["text"] for line in b["lines"] for span in line["spans"]
            ).strip()
            if not txt:
                continue
            fonts = {round(span["size"], 1) for line in b["lines"] for span in line["spans"]}
            print(f"[{b['bbox'][1]:7.1f},{b['bbox'][3]:7.1f}] x[{b['bbox'][0]:6.1f},{b['bbox'][2]:6.1f}] f={sorted(fonts)} :: {txt[:120]!r}")

        print("\n-- drawings (clustered bboxes, top 15 by area) --")
        rects = []
        for d in page.get_drawings():
            r = d["rect"]
            if r.width > 5 and r.height > 5:
                rects.append(r)
        rects.sort(key=lambda r: r.width * r.height, reverse=True)
        for r in rects[:15]:
            print(f"  [{r.x0:6.1f},{r.y0:6.1f},{r.x1:6.1f},{r.y1:6.1f}] w={r.width:6.1f} h={r.height:6.1f}")


if __name__ == "__main__":
    main()
