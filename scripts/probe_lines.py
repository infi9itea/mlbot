"""Print text lines with exact geometry inside a page region."""

from __future__ import annotations

import sys

import pymupdf

PDF = "data/Machine_Learning_Essentials.pdf"


def dump(page_no: int, y0: float, y1: float) -> None:
    doc = pymupdf.open(PDF)
    page = doc[page_no - 1]
    print(f"\n=== page {page_no} y[{y0},{y1}] ===")
    for b in page.get_text("dict")["blocks"]:
        if b.get("type") != 0:
            continue
        for line in b["lines"]:
            ly0, ly1 = line["bbox"][1], line["bbox"][3]
            if ly1 < y0 or ly0 > y1:
                continue
            text = "".join(span["text"] for span in line["spans"])
            sizes = {round(span["size"], 1) for span in line["spans"]}
            print(
                f"y[{ly0:7.1f},{ly1:7.1f}] x[{line['bbox'][0]:6.1f},{line['bbox'][2]:6.1f}] "
                f"f={sorted(sizes)} :: {text!r}"
            )
    # words for the same band, to see intra-line gaps
    print("-- words --")
    words = [w for w in page.get_text("words") if not (w[3] < y0 or w[1] > y1)]
    for w in words:
        print(f"  y[{w[1]:7.1f},{w[3]:7.1f}] x[{w[0]:6.1f},{w[2]:6.1f}] {w[4]!r}")


if __name__ == "__main__":
    pno = int(sys.argv[1])
    a = float(sys.argv[2])
    b = float(sys.argv[3])
    dump(pno, a, b)
