"""Grounded answer generation.

The model is given a small set of retrieved passages and strict instructions:
answer only from them, cite them, refuse when they do not contain the answer,
and correct a false premise instead of playing along. Sources returned by the
API are exactly the passages the model cited, mapped back to page/section/label.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.gemini import generate_with_model
from app.rag.calc import calculate
from app.rag.retrieve import Retrieved, get_retriever

REFUSAL = "The book does not cover this."
CITATION_RE = re.compile(r"\[(S\d+(?:\s*,\s*S\d+)*)\]")
CITATION_NUMBER_RE = re.compile(r"S(\d+)")
# Some model runs cite as [1] instead of [S1]. Normalize before mapping, so a
# citation always resolves to the passage the model actually used.
BARE_CITATION_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")

SYSTEM = """You are the question-answering engine for the book "Machine Learning Essentials".

Follow these rules exactly:
1. Use ONLY the numbered sources below. Do not use outside knowledge, even if you know the answer.
2. Cite the sources you use with [S1], [S2], ... after each fact. Never invent a source number.
3. If the sources do not contain the answer, reply with exactly: "The book does not cover this."
4. If the question contains a false premise (it attributes to the book something the sources
   contradict, or asks why the book says something it does not say), correct the premise
   explicitly using the sources. For example: "The book does not say X; it says Y [S2]."
5. Be concise and precise: at most about 120 words. Keep exact numbers, thresholds and names.
6. Never do arithmetic yourself. If the question needs a calculation that is not already
   computed for you, say you cannot compute it reliably.
7. Tables: read the row and column carefully. Figures: rely on the figure description.
8. Answer in the same language as the question, but keep technical terms in English.
"""


@dataclass
class AnswerResult:
    answer: str
    sources: list[dict] = field(default_factory=list)
    retrieval_mode: str = "hybrid"
    used_calculator: bool = False
    model: str = ""

    def as_response(self) -> dict:
        return {"answer": self.answer, "sources": self.sources}


def source_dict(chunk: dict) -> dict:
    # The task's schema says label is the table/figure number, or empty. Text
    # and formula passages are identified by their section and page instead.
    label = chunk["label"] if chunk["type"] in {"table", "figure"} else ""
    return {
        "section": chunk["section"],
        "page": chunk["page"],
        "type": chunk["type"],
        "label": label,
    }


def build_context(hits: list[Retrieved]) -> tuple[str, dict[str, dict]]:
    blocks: list[str] = []
    mapping: dict[str, dict] = {}
    for number, hit in enumerate(hits, start=1):
        chunk = hit.chunk
        mapping[f"S{number}"] = chunk
        blocks.append(
            f"[S{number}] type={chunk['type']} | page={chunk['page']} | "
            f"label={chunk['label']} | section={chunk['section']}\n{chunk['text']}"
        )
    return "\n\n".join(blocks), mapping


def cited_sources(answer: str, mapping: dict[str, dict], hits: list[Retrieved]) -> list[dict]:
    sources: list[dict] = []
    seen: set[tuple] = set()
    for match in CITATION_RE.finditer(answer):
        for number in CITATION_NUMBER_RE.findall(match.group(1)):
            key = f"S{number}"
            chunk = mapping.get(key)
            if not chunk:
                continue
            marker = (chunk["section"], chunk["page"], chunk["type"], chunk["label"])
            if marker in seen:
                continue
            seen.add(marker)
            sources.append(source_dict(chunk))
    return sources


def is_refusal(text: str) -> bool:
    cleaned = CITATION_RE.sub("", text).strip().strip('"').strip()
    return cleaned.rstrip(".") == REFUSAL.rstrip(".")


def normalize_citations(text: str, valid_numbers: set[int] | None = None) -> str:
    """Rewrite bare ``[1]`` citations only when they are unambiguous.

    An answer that already uses ``[S#]`` is left untouched. So is an interval
    like ``[0, 1]``, or a number that is not one of the chunks in context.
    """

    if valid_numbers is None or CITATION_RE.search(text):
        return text

    def repl(match: re.Match[str]) -> str:
        numbers = [int(part.strip()) for part in match.group(1).split(",")]
        if any(number not in valid_numbers for number in numbers):
            return match.group(0)
        return "[" + ", ".join(f"S{number}" for number in numbers) + "]"

    return BARE_CITATION_RE.sub(repl, text)


IDENTIFIER_RE = re.compile(
    r"\b(table|figure)\s+((?:[A-Za-z]\.)?\d+(?:\.\d+)+)", re.I
)


def ensure_named_source(
    question: str, text: str, sources: list[dict], hits: list[Retrieved]
) -> list[dict]:
    """An explicitly named table or figure is always returned as a source.

    The model usually cites it, but citation choice varies by model. When the
    user says "According to Table 3.5.1", that table belongs in `sources` even
    if the answer also leans on the surrounding prose.
    """

    match = IDENTIFIER_RE.search(question)
    if not match or is_refusal(text):
        return sources
    wanted = f"{match.group(1).title()} {match.group(2)}".lower()
    named = next(
        (hit.chunk for hit in hits if hit.chunk["label"].lower() == wanted), None
    )
    if named is None:
        return sources
    marker = source_dict(named)
    if marker not in sources:
        sources.insert(0, marker)
    return sources


def answer(question: str, k: int = 6) -> AnswerResult:
    question = question.strip()
    retriever = get_retriever()
    hits = retriever.search(question, k=k)
    chunks = [hit.chunk for hit in hits]

    # Calculations are handled by Python before the model sees the question.
    calculation = calculate(question, chunks)
    if calculation is not None:
        sources = [source_dict(calculation.chunk)] if calculation.chunk else []
        return AnswerResult(
            answer=calculation.answer,
            sources=sources,
            retrieval_mode=retriever.last_mode,
            used_calculator=True,
            model="python",
        )

    if not hits:
        return AnswerResult(answer=REFUSAL, retrieval_mode=retriever.last_mode)
    strongest_dense = max(hit.cosine for hit in hits)
    strongest_lexical = max(hit.bm25 for hit in hits)
    if strongest_dense < 0.55 and strongest_lexical <= 0.0:
        return AnswerResult(answer=REFUSAL, retrieval_mode=retriever.last_mode)

    context, mapping = build_context(hits)
    prompt = f"Sources:\n\n{context}\n\nQuestion: {question}\n\nAnswer:"
    text, model = generate_with_model(
        SYSTEM + "\n\n" + prompt,
        temperature=0.1,
        max_tokens=600,
    )
    text = normalize_citations(text.strip(), set(range(1, len(hits) + 1)))

    if is_refusal(text):
        return AnswerResult(answer=REFUSAL, retrieval_mode=retriever.last_mode, model=model)
    sources = cited_sources(text, mapping, hits)
    sources = ensure_named_source(question, text, sources, hits)
    return AnswerResult(
        answer=text,
        sources=sources,
        retrieval_mode=retriever.last_mode,
        model=model,
    )
