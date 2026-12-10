"""Render docs/architecture.png from the pipeline description in ARCHITECTURE.md.

Run with the project venv: .venv\\Scripts\\python.exe scripts\\make_architecture_diagram.py
Only Pillow is needed. The diagram is committed so reviewers do not have to run it.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "architecture.png"
FONTS = Path("C:/Windows/Fonts")
FONT_DIRS = [
    FONTS,
    Path("/usr/share/fonts/truetype/msttcorefonts"),
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/Library/Fonts"),
]

INK = "#0A1F14"
FOREST = "#245535"
CREAM = "#F2F0E6"
PAPER = "#FBF9F1"
LIME = "#C6FF3A"
MUTED = "#5F6B60"
LINE = "#C9C7B8"

W, H = 1800, 1400


def font(name, size):
    for directory in FONT_DIRS:
        path = directory / name
        if path.exists():
            return ImageFont.truetype(str(path), size)
    # The PNG is committed, so a fallback is enough if someone regenerates it
    # on a machine without these fonts.
    return ImageFont.load_default(size)


DISPLAY = font("bahnschrift.ttf", 34)
MONO = font("consola.ttf", 17)
MONO_BOLD = font("consolab.ttf", 18)
MONO_SMALL = font("consola.ttf", 14)
HEAD_DISPLAY = font("bahnschrift.ttf", 62)
HEAD_MONO = font("consolab.ttf", 17)


def wrap(draw, text, fnt, max_width):
    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=fnt) <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def arrow(draw, points, color=FOREST, width=3, head=11):
    """Draw a polyline with an arrowhead at the final point."""
    draw.line(points, fill=color, width=width, joint="curve")
    (x1, y1), (x2, y2) = points[-2], points[-1]
    dx, dy = x2 - x1, y2 - y1
    length = max((dx * dx + dy * dy) ** 0.5, 1)
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    back = (x2 - ux * head, y2 - uy * head)
    tri = [
        (x2, y2),
        (back[0] + px * head * 0.55, back[1] + py * head * 0.55),
        (back[0] - px * head * 0.55, back[1] - py * head * 0.55),
    ]
    draw.polygon(tri, fill=color)


def box(draw, coords, number, title, subtitle, accent=FOREST):
    x0, y0, x1, y1 = coords
    draw.rectangle(coords, fill=PAPER, outline=INK, width=3)
    draw.rectangle((x0, y0, x0 + 9, y1), fill=accent)
    draw.text((x0 + 26, y0 + 14), number, font=MONO_BOLD, fill=accent)
    draw.text((x0 + 26, y0 + 40), title, font=DISPLAY, fill=INK)
    for index, line in enumerate(wrap(draw, subtitle, MONO, x1 - x0 - 60)):
        draw.text((x0 + 26, y0 + 86 + index * 22), line, font=MONO, fill=MUTED)


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (W, H), CREAM)
    d = ImageDraw.Draw(image)

    # Top checker band, echoing the demo page.
    for x in range(0, W, 12):
        d.rectangle((x, 0, x + 11, 8), fill=INK if (x // 12) % 2 == 0 else LIME)

    # Header.
    d.rectangle((0, 8, W, 116), fill=INK)
    d.text((56, 28), "ARCHITECTURE", font=HEAD_DISPLAY, fill=CREAM)
    d.text((W - 56, 60), "MLBOT  /  QUESTION-ANSWERING PIPELINE", font=HEAD_MONO,
           fill=LIME, anchor="ra")

    # Lane headings.
    d.text((100, 144), "01 / BUILD ONCE", font=MONO_BOLD, fill=FOREST)
    d.text((960, 144), "02 / PER QUESTION", font=MONO_BOLD, fill=FOREST)

    left = [
        ("1", "Machine Learning Essentials.pdf", "48 pages, text, tables and figures", LIME),
        ("2", "extract.py", "PyMuPDF words + coordinates; tables rebuilt by baseline and x-position", FOREST),
        ("3", "data/extracted.json", "41 headings, 15 tables, 18 figure crops, vision descriptions", FOREST),
        ("4", "chunk.py", "deterministic v5; one block per chunk, plus one chunk per table row", FOREST),
        ("5", "data/chunks.json", "429 chunks: 322 text, 86 table, 18 figure, 3 formula", FOREST),
        ("6", "build_index.py", "gemini-embedding-001, 768-d, 30 texts per batch, resumable", FOREST),
        ("7", "data/index/", "FAISS inner product (cosine) + BM25, committed to the repo", LIME),
    ]
    right = [
        ("1", "Question", "1-800 characters; blank input is 422", LIME),
        ("2", "POST /ask", "FastAPI validation, optional Basic auth and rate limits", FOREST),
        ("3", "retrieve.py", "dense + sparse fused by RRF, top 6, identifier boost, row cap", FOREST),
        ("4", "calc.py", "restricted AST; exact numbers, no model call on a match", LIME),
        ("5", "answer.py", "strict [S1] prompt; Gemini chain, then Groq text fallback", FOREST),
        ("6", "cited_sources()", "map [Sn] back to chunks; refusals keep sources empty", FOREST),
        ("7", "JSON + headers", "{answer, sources}; X-Model, X-Response-Time-Ms, X-Retrieval-Mode", LIME),
    ]

    ys = [190, 346, 502, 658, 814, 970, 1126]
    h = 110
    for i, y in enumerate(ys):
        number, title, subtitle, accent = left[i]
        box(d, (100, y, 840, y + h), number, title, subtitle, accent)
        number, title, subtitle, accent = right[i]
        box(d, (960, y, 1700, y + h), number, title, subtitle, accent)
        if i < len(ys) - 1:
            arrow(d, [(470, y + h + 6), (470, ys[i + 1] - 6)], width=3)
            arrow(d, [(1330, y + h + 6), (1330, ys[i + 1] - 6)], width=3)

    # The committed index feeds retrieval. Route it through the column gap.
    arrow(d, [(840, 1181), (900, 1181), (900, 557), (960, 557)], color=FOREST, width=4)
    d.text((908, 900), "index", font=MONO_SMALL, fill=FOREST)

    # Calculator short-circuits the model call.
    arrow(d, [(1700, 713), (1740, 713), (1740, 1025), (1700, 1025)], color=LIME, width=3)
    d.text((1746, 850), "exact", font=MONO_SMALL, fill=FOREST)

    # Footer band: the demo client.
    d.rectangle((0, 1272, W, H), fill=INK)
    d.rectangle((0, 1272, W, 1278), fill=LIME)
    d.text((100, 1302), "GET /", font=MONO_BOLD, fill=LIME)
    d.text((190, 1298), "Three-panel demo page", font=DISPLAY, fill=CREAM)
    d.text((190, 1340),
           "chat + session history    /    grounded answer    /    cited tables, figures and sources",
           font=MONO, fill="#C9D4CB")
    d.text((1700, 1320), "web/index.html", font=MONO_SMALL,
           fill="#C9D4CB", anchor="ra")

    image.save(OUT, optimize=True)
    print(f"wrote {OUT} ({OUT.stat().st_size:,} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
