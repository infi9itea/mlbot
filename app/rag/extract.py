"""PDF extraction for Machine_Learning_Essentials.

The hard parts, and why this is not just `page.get_text()`:

* Tables have no drawn rules. pdfplumber therefore invents tables out of
  shaded callout boxes and misses real ones. We reconstruct tables from word
  geometry instead: header x-positions define columns, row starts are the
  y-positions where most columns have text, and wrapped cells are stitched
  back together.
* Figures are vector drawings with a real text layer. We crop the region above
  each caption and keep both the crop and the in-figure text.
* Sections come from font-size-filtered numbered headings, so running heads
  ("3.5 REGULARISATION 13") do not become fake sections.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
PDF_PATH = ROOT / "data" / "Machine_Learning_Essentials.pdf"
OUT_DIR = ROOT / "data"
FIG_DIR = OUT_DIR / "figures"
DPI = 200

CAPTION_RE = re.compile(r"^(Table|Figure)\s+((?:[A-Z]\.)?\d+(?:\.\d+)+)\.\s*(.*)$")
HEADING_RE = re.compile(r"^((?:[A-Z]\.)?\d+(?:\.\d+)*)\s+([A-Za-z][^\n]{1,90})$")
RUNNING_HEAD_RE = re.compile(r"^\d+\s+[A-Z][A-Z\s\u2013\u2014-]{4,}$")
HYPHEN_KEEP = {"high", "low", "medium", "non", "state", "self", "semi", "multi"}

BODY_MIN_SIZE = 9.5  # body text is 9.9-10.1pt; tables/captions are ~9.0pt
HEADING_MIN_SIZE = 13.0


@dataclass
class Line:
    page: int
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    size: float


@dataclass
class Heading:
    number: str
    title: str
    page: int
    y0: float

    @property
    def label(self) -> str:
        return f"{self.number} {self.title}"


@dataclass
class TextElement:
    type: str
    page: int
    section: str
    text: str
    bbox: list[float] = field(default_factory=list)


@dataclass
class TableElement:
    type: str
    page: int
    section: str
    label: str
    caption: str
    header: list[str]
    rows: list[list[str]]
    bbox: list[float]

    @property
    def text(self) -> str:
        return table_to_markdown(self.caption, self.header, self.rows)


@dataclass
class FigureElement:
    type: str
    page: int
    section: str
    label: str
    caption: str
    image: str
    figure_text: str
    bbox: list[float]
    description: str = ""


def clean_text(text: str) -> str:
    text = text.replace("\u00ad", "")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def join_lines(parts: list[str]) -> str:
    """Join wrapped lines, undoing end-of-line hyphenation."""
    out = ""
    for part in parts:
        part = clean_text(part)
        if not part:
            continue
        if not out:
            out = part
            continue
        if out.endswith("-") and part[:1].islower():
            stem = out[:-1].split()[-1].lower() if out[:-1].split() else ""
            out = out + part if stem in HYPHEN_KEEP else out[:-1] + part
        else:
            out += " " + part
    return clean_text(out)


def load_lines(doc: pymupdf.Document) -> list[Line]:
    lines: list[Line] = []
    for pno, page in enumerate(doc, start=1):
        for block in page.get_text("dict")["blocks"]:
            if block.get("type") != 0:
                continue
            for line in block["lines"]:
                text = "".join(span["text"] for span in line["spans"])
                if not text.strip():
                    continue
                sizes = [span["size"] for span in line["spans"] if span["text"].strip()]
                lines.append(
                    Line(
                        page=pno,
                        x0=line["bbox"][0],
                        y0=line["bbox"][1],
                        x1=line["bbox"][2],
                        y1=line["bbox"][3],
                        text=text,
                        size=max(sizes) if sizes else 0.0,
                    )
                )
    return lines


def is_heading(line: Line) -> bool:
    # Any display-size line is heading-like for exclusion purposes; chapter
    # titles and split section numbers are caught here too.
    return line.size >= HEADING_MIN_SIZE


def find_headings(lines: list[Line]) -> list[Heading]:
    # A heading can arrive as several Line objects on the same baseline
    # ("6.1" + "k-Nearest Neighbours"), so stitch them before matching.
    big = [ln for ln in lines if ln.size >= HEADING_MIN_SIZE]
    groups: list[list[Line]] = []
    for ln in sorted(big, key=lambda x: (x.page, x.y0, x.x0)):
        if (
            groups
            and groups[-1][0].page == ln.page
            and abs(groups[-1][0].y0 - ln.y0) <= 2.0
        ):
            groups[-1].append(ln)
        else:
            groups.append([ln])

    out: list[Heading] = []
    for group in groups:
        group.sort(key=lambda x: x.x0)
        text = join_lines([ln.text for ln in group])
        m = HEADING_RE.match(text)
        if not m:
            continue
        number, title = m.group(1), clean_text(m.group(2))
        if title.lower().startswith(("chapter summary", "exercises")):
            continue
        if out and out[-1].page == group[0].page and abs(out[-1].y0 - group[0].y0) < 2:
            continue
        out.append(Heading(number=number, title=title, page=group[0].page, y0=group[0].y0))
    out.sort(key=lambda h: (h.page, h.y0))
    return out


def section_for(headings: list[Heading], page: int, y0: float) -> str:
    current = "Front Matter"
    for h in headings:
        if (h.page, h.y0) <= (page, y0):
            current = h.label
        else:
            break
    return current


def is_caption(line: Line) -> re.Match[str] | None:
    if line.size > 9.4:
        return None
    m = CAPTION_RE.match(line.text.strip())
    if not m:
        return None
    return m


def in_rect(line: Line, rect: tuple[float, float, float, float]) -> bool:
    cx = (line.x0 + line.x1) / 2
    cy = (line.y0 + line.y1) / 2
    return rect[0] <= cx <= rect[2] and rect[1] <= cy <= rect[3]


def cluster_positions(values: list[float], tol: float = 14.0) -> list[float]:
    values = sorted(values)
    if not values:
        return []
    groups = [[values[0]]]
    for v in values[1:]:
        if v - groups[-1][-1] <= tol:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [sum(g) / len(g) for g in groups]


def table_to_markdown(caption: str, header: list[str], rows: list[list[str]]) -> str:
    def cell(value: str) -> str:
        return clean_text(value).replace("|", "\\|") or " "

    lines = [caption, ""]
    lines.append("| " + " | ".join(cell(c) for c in header) + " |")
    lines.append("|" + "|".join("---" for _ in header) + "|")
    for row in rows:
        padded = row + [""] * (len(header) - len(row))
        lines.append("| " + " | ".join(cell(c) for c in padded[: len(header)]) + " |")
    return "\n".join(lines)


def _columns_from_lines(lines: list[Line]) -> list[tuple[float, float]]:
    """Find columns as the vertical whitespace corridors in the table."""
    spans = sorted((ln.x0, ln.x1) for ln in lines)
    merged: list[list[float]] = []
    for a, b in spans:
        if merged and a <= merged[-1][1] + 2.0:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    boundaries = [
        (merged[i][1] + merged[i + 1][0]) / 2
        for i in range(len(merged) - 1)
        if merged[i + 1][0] - merged[i][1] >= 7.0
    ]
    cols: list[tuple[float, float]] = []
    left = merged[0][0] - 1.0
    for b in boundaries:
        cols.append((left, b))
        left = b
    cols.append((left, merged[-1][1] + 1.0))
    return cols


def reconstruct_table(lines: list[Line]) -> tuple[list[str], list[list[str]]] | None:
    """Rebuild a ruled-line-free table from text geometry."""
    rotated = [
        ln.text.strip()
        for ln in lines
        if (ln.y1 - ln.y0) > 1.8 * max(ln.size, 1) and ln.text.strip()
    ]
    lines = [ln for ln in lines if (ln.y1 - ln.y0) <= 1.8 * max(ln.size, 1)]
    if len(lines) < 2:
        return None

    # Group lines that share a baseline: one table row is several Line objects.
    groups: list[tuple[float, list[Line]]] = []
    for ln in sorted(lines, key=lambda x: (x.y0, x.x0)):
        if groups and abs(ln.y0 - groups[-1][0]) <= 1.5:
            groups[-1][1].append(ln)
        else:
            groups.append((ln.y0, [ln]))

    def span_count(group: list[Line]) -> int:
        return len(_columns_from_lines(group))

    merged_header = (
        len(groups) >= 3
        and span_count(groups[0][1]) <= 1
        and span_count(groups[1][1]) == 2
        and span_count(groups[2][1]) >= 3
    )

    split = len(groups)
    for i in range(1, len(groups)):
        if groups[i][0] - groups[i - 1][0] > 14.0:
            split = i
            break
    if merged_header:
        split = 2
    header_groups = groups[1:split] if merged_header else groups[:split]
    body_groups = groups[split:]
    if not header_groups or not body_groups:
        return None

    col_source = [ln for _, g in groups[1:] for ln in g] if merged_header else [ln for _, g in groups for ln in g]
    cols = _columns_from_lines(col_source)
    if len(cols) < 2:
        return None

    def col_of(line: Line) -> int:
        overlaps = [
            max(0.0, min(line.x1, hi) - max(line.x0, lo)) for lo, hi in cols
        ]
        best = max(range(len(overlaps)), key=lambda i: overlaps[i])
        if overlaps[best] <= 0:
            center = (line.x0 + line.x1) / 2
            best = min(range(len(cols)), key=lambda i: abs(center - (cols[i][0] + cols[i][1]) / 2))
        return best

    header_lines = [ln for _, g in header_groups for ln in g]
    super_text = " ".join(ln.text.strip() for ln in groups[0][1]) if merged_header else ""

    header_parts: list[list[str]] = [[] for _ in cols]
    for ln in sorted(header_lines, key=lambda x: (x.y0, x.x0)):
        header_parts[col_of(ln)].append(ln.text)
    header = [join_lines(parts) for parts in header_parts]
    if not header[0].strip():
        corner = [*rotated, super_text]
        header[0] = " / ".join(x for x in corner if x)

    def coverage(group: list[Line]) -> int:
        return len({col_of(ln) for ln in group})

    # Row starts: use the column with the fewest baselines as the anchor. It is
    # the column whose cells do not wrap, so its y-positions are true rows.
    width = len(cols)
    col_counts = []
    for c in range(width):
        ys = {round(ln.y0, 1) for _, g in body_groups for ln in g if col_of(ln) == c}
        col_counts.append(len(ys))
    anchor = min(range(width), key=lambda c: col_counts[c])
    row_starts = [
        y
        for y, g in body_groups
        if coverage(g) >= 2 and any(col_of(ln) == anchor for ln in g)
    ]
    if len(row_starts) < 2:
        row_starts = [y for y, g in body_groups if coverage(g) >= min(3, width)]
    if not row_starts:
        row_starts = [y for y, _ in body_groups]
    if not row_starts:
        return None

    cell_parts: list[list[list[str]]] = [[[] for _ in range(width)] for _ in row_starts]
    for y, g in body_groups:
        ridx = 0
        for i, start in enumerate(row_starts):
            if y >= start - 1.0:
                ridx = i
            else:
                break
        for ln in g:
            cell_parts[ridx][col_of(ln)].append(ln.text)

    rows = [[join_lines(cell) for cell in row] for row in cell_parts]
    return header, rows


def collect_table_lines(lines: list[Line], caption: Line) -> list[Line]:
    """Lines after a table caption, until body prose, a heading or a long gap."""
    same_page = [ln for ln in lines if ln.page == caption.page and ln.y0 > caption.y1 - 1]
    same_page.sort(key=lambda x: (x.y0, x.x0))
    collected: list[Line] = []
    prev_y1 = caption.y1
    first = True
    for ln in same_page:
        if is_caption(ln):
            break
        if ln.size >= 10.4 or is_heading(ln):
            break
        gap = ln.y0 - prev_y1
        if gap > (32.0 if first else 19.0):
            break
        # A full-width prose line marks the end of the table.
        if not first and (ln.x1 - ln.x0) > 300 and ln.x0 < 60:
            break
        collected.append(ln)
        prev_y1 = ln.y1
        first = False
    return collected


def figure_clip(page: pymupdf.Page, lines: list[Line], caption: Line) -> tuple[float, float, float, float] | None:
    """Region above a figure caption, bounded by the previous body line."""
    above = [
        ln
        for ln in lines
        if ln.page == caption.page
        and ln.y1 < caption.y0 - 1
        and ln.size >= BODY_MIN_SIZE
    ]
    top = 42.0
    if above:
        top = max(ln.y1 for ln in above) + 4
    bottom = caption.y0 - 2
    if bottom - top < 40:
        top = max(42.0, bottom - 220)
    if bottom - top < 20:
        return None
    return (44.0, top, page.rect.width - 44.0, bottom)


def collect_caption(lines: list[Line], caption: Line) -> str:
    """A caption may wrap onto a second small-font line at the same left edge."""
    same_page = sorted(
        (ln for ln in lines if ln.page == caption.page and ln.text.strip()),
        key=lambda x: (x.y0, x.x0),
    )
    parts = [caption.text.strip()]
    prev_y1 = caption.y1
    for ln in same_page:
        if ln.y0 <= caption.y1 - 0.5:
            continue
        if ln.size > 9.4 or is_caption(ln):
            break
        if ln.y0 - prev_y1 > 6.0 or abs(ln.x0 - caption.x0) > 12.0:
            break
        parts.append(ln.text.strip())
        prev_y1 = ln.y1
        if len(parts) >= 4:
            break
    return join_lines(parts)


def extract() -> dict:
    doc = pymupdf.open(PDF_PATH)
    lines = load_lines(doc)
    headings = find_headings(lines)
    by_page: dict[int, list[Line]] = {}
    for ln in lines:
        by_page.setdefault(ln.page, []).append(ln)

    # --- captions, tables, figures -------------------------------------
    tables: list[TableElement] = []
    figures: list[FigureElement] = []
    used_line_ids: set[int] = set()

    for ln in lines:
        m = is_caption(ln)
        if not m:
            continue
        kind, label, caption_text = m.group(1), m.group(2), clean_text(m.group(3))
        caption_full = f"{kind} {label}. {caption_text}"
        section = section_for(headings, ln.page, ln.y0)

        if kind == "Table":
            body = collect_table_lines(by_page[ln.page], ln)
            rebuilt = reconstruct_table(body)
            if not rebuilt:
                print(f"  !! table not reconstructed: {caption_full} (p{ln.page})")
                continue
            header, rows = rebuilt
            bbox = [min(x.x0 for x in body), min(x.y0 for x in body), max(x.x1 for x in body), max(x.y1 for x in body)] if body else []
            tables.append(
                TableElement(
                    type="table",
                    page=ln.page,
                    section=section,
                    label=f"Table {label}",
                    caption=caption_text,
                    header=header,
                    rows=rows,
                    bbox=bbox,
                )
            )
            for x in body:
                used_line_ids.add(id(x))

        elif kind == "Figure":
            full_caption = collect_caption(by_page[ln.page], ln)
            m_full = CAPTION_RE.match(full_caption)
            caption_text = clean_text(m_full.group(3)) if m_full else caption_text
            clip = figure_clip(doc[ln.page - 1], by_page[ln.page], ln)
            if not clip:
                print(f"  !! figure clip failed: {caption_full} (p{ln.page})")
                continue
            fig_text_lines = [
                x.text for x in by_page[ln.page] if in_rect(x, clip) and x.size < BODY_MIN_SIZE
            ]
            FIG_DIR.mkdir(parents=True, exist_ok=True)
            img_name = f"fig_{label.replace('.', '_')}.png"
            pix = doc[ln.page - 1].get_pixmap(clip=pymupdf.Rect(*clip), dpi=DPI)
            pix.save(FIG_DIR / img_name)
            figures.append(
                FigureElement(
                    type="figure",
                    page=ln.page,
                    section=section,
                    label=f"Figure {label}",
                    caption=caption_text,
                    image=str((FIG_DIR / img_name).relative_to(ROOT)).replace("\\", "/"),
                    figure_text=join_lines(fig_text_lines),
                    bbox=[round(v, 1) for v in clip],
                )
            )

    table_rects = {t.page: [] for t in tables}
    for t in tables:
        if t.bbox:
            table_rects[t.page].append(tuple(t.bbox))
    figure_rects = {f.page: [] for f in figures}
    for f in figures:
        figure_rects[f.page].append(tuple(f.bbox))

    # --- body text ------------------------------------------------------
    texts: list[TextElement] = []
    for pno in range(5, doc.page_count + 1):  # skip title/preface/contents
        page_rects = table_rects.get(pno, []) + figure_rects.get(pno, [])
        for block in doc[pno - 1].get_text("dict")["blocks"]:
            if block.get("type") != 0:
                continue
            block_lines = []
            for line in block["lines"]:
                text = "".join(span["text"] for span in line["spans"])
                if not text.strip():
                    continue
                sizes = [span["size"] for span in line["spans"] if span["text"].strip()]
                block_lines.append(
                    Line(
                        page=pno,
                        x0=line["bbox"][0],
                        y0=line["bbox"][1],
                        x1=line["bbox"][2],
                        y1=line["bbox"][3],
                        text=text,
                        size=max(sizes) if sizes else 0,
                    )
                )
            if not block_lines:
                continue
            if any(in_rect(x, r) for x in block_lines for r in page_rects):
                continue
            if all(is_heading(x) or is_caption(x) for x in block_lines):
                continue
            # drop running heads / page numbers / figure-caption leftovers
            kept = [
                x
                for x in block_lines
                if not (x.y1 < 45 or x.y0 > 700 or RUNNING_HEAD_RE.match(x.text.strip()))
                and not is_caption(x)
            ]
            if not kept:
                continue
            text = join_lines([x.text for x in kept])
            if len(text) < 25:
                continue
            section = section_for(headings, kept[0].page, kept[0].y0)
            etype = "formula" if looks_like_formula(text) else "text"
            texts.append(
                TextElement(
                    type=etype,
                    page=kept[0].page,
                    section=section,
                    text=text,
                    bbox=[round(v, 1) for v in block["bbox"]],
                )
            )

    payload = {
        "pdf": str(PDF_PATH.relative_to(ROOT)).replace("\\", "/"),
        "pages": doc.page_count,
        "headings": [asdict(h) for h in headings],
        "tables": [asdict(t) for t in tables],
        "figures": [asdict(f) for f in figures],
        "texts": [asdict(t) for t in texts],
    }
    return payload


def looks_like_formula(text: str) -> bool:
    if len(text) > 900:
        return False
    patterns = [
        r"\b(?:y|ŷ|p|P|MSE|RMSE|R2|R\u00b2|w|b|z)\s*=",
        r"\bsigmoid\b.*=",
        r"\bsoftmax\b",
        r"arg\s*max",
        r"\bw\s*←\s*w",
        r"P\([A-Za-z]\s*\|",
    ]
    return any(re.search(p, text) for p in patterns)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    payload = extract()
    (OUT_DIR / "extracted.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        f"headings={len(payload['headings'])} tables={len(payload['tables'])} "
        f"figures={len(payload['figures'])} texts={len(payload['texts'])}"
    )
    for t in payload["tables"]:
        cols = len(t["header"])
        print(f"  {t['label']:<14} p{t['page']:>2} cols={cols:<2} rows={len(t['rows']):<2} {t['caption'][:60]}")
    for f in payload["figures"]:
        print(f"  {f['label']:<14} p{f['page']:>2} {f['caption'][:60]}")


if __name__ == "__main__":
    main()
