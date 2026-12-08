"""Render a human-readable preview of extracted tables for manual checking."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
data = json.loads((ROOT / "data" / "extracted.json").read_text(encoding="utf-8"))

out = ["# Table extraction preview", ""]
for t in data["tables"]:
    out.append(f"## {t['label']} - page {t['page']} - {t['section']}")
    out.append(f"*{t['caption']}*")
    out.append("")
    out.append("| " + " | ".join(t["header"]) + " |")
    out.append("|" + "|".join("---" for _ in t["header"]) + "|")
    for row in t["rows"]:
        out.append("| " + " | ".join(c.replace("|", "\\|") for c in row) + " |")
    out.append("")

(ROOT / "data" / "tables_preview.md").write_text("\n".join(out), encoding="utf-8")
print(f"wrote preview for {len(data['tables'])} tables")
