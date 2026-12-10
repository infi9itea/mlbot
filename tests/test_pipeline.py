from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.config import settings
from app.rag.answer import (
    REFUSAL,
    cited_sources,
    ensure_named_source,
    normalize_citations,
    source_dict,
)
from app.rag.calc import calculate, evaluate
from app.rag.chunk import build_chunks
from app.rag.retrieve import Retrieved, diversify, get_retriever, is_row_chunk

TABLE_121_CHUNK = {
    "type": "table",
    "label": "Table 1.2.1",
    "page": 6,
    "section": "1.2",
    "text": (
        "Table 1.2.1. Toy data.\n"
        "| House | Area (m2) | Bedrooms | Age (years) | Distance (km) | Price ($1000) |\n"
        "|---|---|---|---|---|---|\n"
        "| 1 | 82 | 2 | 15 | 6.5 | 210 |\n"
        "| 2 | 120 | 3 | 4 | 9.0 | 345 |\n"
        "| 3 | 65 | 1 | 32 | 2.1 | 190 |\n"
        "| 4 | 150 | 4 | 10 | 14.2 | 360 |\n"
        "| 5 | 98 | 3 | 22 | 4.8 | 268 |\n"
    ),
}


def test_house_model_70m2_5years():
    chunk = {
        "type": "text",
        "label": "3.2 Fitting by Least Squares",
        "page": 16,
        "section": "3.2 Fitting by Least Squares",
        "text": (
            "It learns an intercept of 40, a weight of 2.1 on area in square metres, "
            "and a weight of \u22121.5 on age in years."
        ),
    }
    result = calculate(
        "Using the fitted house-price model, what price is predicted for a 70 m2 house that is 5 years old?",
        [chunk],
    )
    assert result is not None
    assert abs(result.value - 179.5) < 1e-9
    assert "179,500" in result.answer


def test_percent():
    result = calculate("What is 15% of 240?", [])
    assert result is not None
    assert abs(result.value - 36.0) < 1e-9


def test_mse_with_and_separator():
    result = calculate("What is the MSE for the residuals 2, -1 and 3?", [])
    assert result is not None
    assert abs(result.value - 14 / 3) < 1e-9
    assert "4.6667" in result.answer


def test_sigmoid():
    result = calculate("What is the value of the sigmoid function at z = 2?", [])
    assert result is not None
    assert abs(result.value - 0.8807970779778823) < 1e-9


def test_plain_expression():
    result = calculate("Calculate 2 + 3 * 4", [])
    assert result is not None
    assert result.value == 14


def test_table_column_mean():
    chunk = {
        "type": "table",
        "label": "Table 1.2.1",
        "page": 6,
        "section": "1.2",
        "text": (
            "Table 1.2.1. Toy data.\n"
            "| House | Area (m2) | Price ($1000) |\n"
            "|---|---|---|\n"
            "| 1 | 82 | 210 |\n"
            "| 2 | 120 | 345 |\n"
        ),
    }
    result = calculate("What is the mean price of the houses in Table 1.2.1?", [chunk])
    assert result is not None
    assert abs(result.value - 277.5) < 1e-9


def test_table_column_ignores_filtered_questions():
    for question in (
        "What is the mean price of houses larger than 100 m2 in Table 1.2.1?",
        "What is the mean price of houses older than 10 years in Table 1.2.1?",
        "What is the mean price of houses built after 2010 in Table 1.2.1?",
        "What is the mean price of the first three houses in Table 1.2.1?",
    ):
        assert calculate(question, [TABLE_121_CHUNK]) is None


def test_table_column_still_handles_unfiltered_aggregates():
    mean = calculate(
        "What is the mean price of the five houses in Table 1.2.1?",
        [TABLE_121_CHUNK],
    )
    assert mean is not None and abs(mean.value - 274.6) < 1e-9
    maximum = calculate("What is the maximum price in Table 1.2.1?", [TABLE_121_CHUNK])
    assert maximum is not None and maximum.value == 360
    over_all = calculate(
        "What is the mean price over all five houses in Table 1.2.1?",
        [TABLE_121_CHUNK],
    )
    assert over_all is not None and abs(over_all.value - 274.6) < 1e-9


def test_table_column_median_even_count():
    chunk = {
        "type": "table",
        "label": "Table 1.2.1",
        "page": 6,
        "section": "1.2",
        "text": (
            "Table 1.2.1. Toy data.\n"
            "| House | Price ($1000) |\n"
            "|---|---|\n"
            "| 1 | 1 |\n"
            "| 2 | 2 |\n"
            "| 3 | 3 |\n"
            "| 4 | 4 |\n"
        ),
    }
    result = calculate("What is the median price of the houses in Table 1.2.1?", [chunk])
    assert result is not None
    assert result.value == 2.5
    assert "2.5" in result.answer


def test_list_stat_median_even_count():
    result = calculate("What is the median of 1, 2, 3 and 4?", [])
    assert result is not None
    assert result.value == 2.5


def test_house_model_needs_both_inputs():
    chunk = {
        "type": "text",
        "label": "3.2 Fitting by Least Squares",
        "page": 16,
        "section": "3.2 Fitting by Least Squares",
        "text": (
            "It learns an intercept of 40, a weight of 2.1 on area in square metres, "
            "and a weight of \u22121.5 on age in years."
        ),
    }
    area_only = calculate(
        "Using the fitted model, what price is predicted for a 70 m2 house?", [chunk]
    )
    assert area_only is not None
    assert area_only.value is None
    assert "provide the age" in area_only.answer
    assert "179" not in area_only.answer

    age_only = calculate(
        "Using the fitted model, what price is predicted for a house that is 5 years old?",
        [chunk],
    )
    assert age_only is not None
    assert age_only.value is None
    assert "provide the area" in age_only.answer
    assert "179" not in age_only.answer


def test_calculator_ignores_counting_and_why_questions():
    assert calculate("Total number of tables in chapters 3 and 4?", []) is None
    assert calculate("Why does the book split data 70/15/15?", []) is None


def test_calculator_ignores_ranges_and_split_references():
    assert calculate("What is discussed on pages 3-5?", []) is None
    assert calculate("What is the typical range for k, 5-10?", []) is None
    assert calculate("What is the 70/15/15 split used for?", []) is None


def test_ambiguous_list_commas_ask_for_clarification():
    result = calculate("What is the sum of 100,200 and 300?", [])
    assert result is not None and result.value is None
    assert "ambiguous" in result.answer


def test_list_stat_allows_repeated_filler_words():
    result = calculate("What is the mean of the numbers 2, 4 and 6?", [])
    assert result is not None and result.value == 4


def test_house_cost_question_is_not_blocked_by_how_many():
    chunk = {
        "type": "text",
        "label": "3.2 Fitting by Least Squares",
        "page": 16,
        "section": "3.2 Fitting by Least Squares",
        "text": (
            "It learns an intercept of 40, a weight of 2.1 on area in square metres, "
            "and a weight of \u22121.5 on age in years."
        ),
    }
    result = calculate(
        "How many thousand dollars would a 120 m2 house that is 10 years old cost?",
        [chunk],
    )
    assert result is not None and abs(result.value - 277) < 1e-9


def test_calculator_strips_thousands_separators():
    result = calculate("What is 15 percent of 1,200?", [])
    assert result is not None and abs(result.value - 180) < 1e-9
    result = calculate("What is the mean of 1,000 and 3,000?", [])
    assert result is not None and abs(result.value - 2000) < 1e-9


def test_table_aggregate_needs_a_named_table():
    chunk = {
        "type": "table",
        "label": "Table 1.2.1",
        "page": 6,
        "section": "1.2",
        "text": (
            "Table 1.2.1. Toy data.\n"
            "| House | Price ($1000) |\n"
            "|---|---|\n"
            "| 1 | 210 |\n"
            "| 2 | 345 |\n"
        ),
    }
    assert calculate("Average price of a house in London?", [chunk]) is None
    assert calculate("What is the mean price in Table 1.2.1?", [chunk]) is not None


def test_embedding_cache_fingerprint_tracks_content_and_model():
    from app.rag.build_index import fingerprint

    chunk = {"id": "text-p001-0", "embed_text": "original passage"}
    base = fingerprint([chunk], "embedding-model", 768)
    changed_text = fingerprint(
        [{"id": chunk["id"], "embed_text": "edited passage"}], "embedding-model", 768
    )
    changed_model = fingerprint([chunk], "other-model", 768)
    changed_dim = fingerprint([chunk], "embedding-model", 512)

    assert len({base, changed_text, changed_model, changed_dim}) == 4
    assert fingerprint([chunk], "embedding-model", 768) == base


def test_code_is_not_executed():
    with pytest.raises(ValueError):
        evaluate("__import__('os').system('echo pwned')")
    with pytest.raises(ValueError):
        evaluate("2 ** 100")


def test_hunky_extraction_counts():
    data = json.loads(Path(settings.extracted_path).read_text(encoding="utf-8"))
    assert len(data["tables"]) == 15
    assert len(data["figures"]) == 18
    assert all(1 <= t["page"] <= 48 for t in data["tables"] + data["figures"])


def test_table_a11_slow_rows():
    data = json.loads(Path(settings.extracted_path).read_text(encoding="utf-8"))
    table = next(t for t in data["tables"] if t["label"] == "Table A.1.1")
    header = [h.lower() for h in table["header"]]
    slow = header.index("scales to big data")
    knn = next(row for row in table["rows"] if row[0].lower().startswith("k-nearest"))
    svm = next(row for row in table["rows"] if row[0].lower().startswith("kernel svm"))
    assert knn[slow].strip().lower() == "slow"
    assert svm[slow].strip().lower() == "slow"


def test_figure_caption_is_complete():
    data = json.loads(Path(settings.extracted_path).read_text(encoding="utf-8"))
    figure = next(f for f in data["figures"] if f["label"] == "Figure 7.1.1")
    assert "readable rule" in figure["caption"]


def test_chunks_are_stable_and_complete():
    chunks = build_chunks()
    ids = [chunk["id"] for chunk in chunks]
    assert len(ids) == len(set(ids))
    assert sum(1 for c in chunks if c["type"] == "table") >= 15
    assert sum(1 for c in chunks if c["type"] == "figure") == 18
    assert sum(1 for c in chunks if c["type"] == "formula") >= 3
    assert any(c["id"].startswith("table-A-1-1-r") for c in chunks)


def test_worked_example_heading_stays_with_its_body():
    chunks = build_chunks()
    example = next(
        c
        for c in chunks
        if c["text"].startswith("Worked Example: Reading a fitted model")
    )
    assert "intercept of 40" in example["text"]
    assert "weight of 2.1" in example["text"]


def test_retriever_prefers_full_table_for_identifier():
    retriever = get_retriever()
    canonical = retriever.by_label["table 1.2.1"]
    assert canonical["id"] == "table-1-2-1"
    assert not is_row_chunk(canonical)
    assert any(
        is_row_chunk(c) for c in retriever.chunks if c["label"] == "Table 1.2.1"
    )


def test_table_column_mean_ignores_row_chunks():
    chunks = json.loads(
        (settings.data_dir / "chunks.json").read_text(encoding="utf-8")
    )["chunks"]
    full = next(c for c in chunks if c["id"] == "table-1-2-1")
    row = next(c for c in chunks if c["id"] == "table-1-2-1-r01")
    result = calculate(
        "What is the mean price of the five houses in Table 1.2.1?",
        [row, full],
    )
    assert result is not None
    assert abs(result.value - 274.6) < 1e-9
    assert result.chunk is not None and result.chunk["id"] == "table-1-2-1"


def test_diversify_caps_row_chunks_per_table():
    rows = [
        {
            "id": f"table-1-2-1-r{number:02d}",
            "label": "Table 1.2.1",
            "type": "table",
        }
        for number in range(1, 6)
    ]
    model = {"id": "text-p016-89", "label": "3.2", "type": "text"}
    fused = [
        Retrieved(chunk=chunk, score=1.0, cosine=0.0, bm25=0.0) for chunk in rows
    ]
    fused.append(Retrieved(chunk=model, score=0.5, cosine=0.0, bm25=0.0))

    results = diversify(fused, k=6)

    kept_rows = [item for item in results if is_row_chunk(item.chunk)]
    assert len(kept_rows) == 2
    assert results[-1].chunk["id"] == "text-p016-89"


def test_source_labels_are_table_figure_or_empty():
    base = {"section": "3.5 Regularisation", "page": 18}
    text = source_dict({**base, "type": "text", "label": "3.5 Regularisation"})
    table = source_dict({**base, "type": "table", "label": "Table 3.5.1"})
    figure = source_dict({**base, "type": "figure", "label": "Figure 3.5.1"})
    formula = source_dict({**base, "type": "formula", "label": "Formula, 4.1"})

    assert text["label"] == "" and formula["label"] == ""
    assert table["label"] == "Table 3.5.1"
    assert figure["label"] == "Figure 3.5.1"


def test_bare_citations_are_normalized_to_s_form():
    valid = {1, 2, 3}
    assert normalize_citations("Reject the loan [1].", valid) == "Reject the loan [S1]."
    assert normalize_citations("No citation here.", valid) == "No citation here."
    assert normalize_citations("[1][2]", valid) == "[S1][S2]"
    assert normalize_citations("Both apply [1, 3].", valid) == "Both apply [S1, S3]."


def test_citation_normalization_leaves_ambiguous_numbers_alone():
    valid = {1, 2, 3}
    # An interval is not a citation.
    assert normalize_citations("A range [0, 1].", valid) == "A range [0, 1]."
    # An answer that already uses [S#] is left untouched.
    assert normalize_citations("See [S1] and [2].", valid) == "See [S1] and [2]."
    # A number outside the retrieved chunks is not a real source.
    assert normalize_citations("See [9].", valid) == "See [9]."


def test_uncited_answer_gets_no_sources():
    chunk = {"section": "1.2", "page": 6, "type": "text", "label": ""}
    hits = [Retrieved(chunk=chunk, score=1.0, cosine=0.0, bm25=0.0)]
    assert cited_sources("I cannot compute it reliably.", {}, hits) == []


def test_grouped_citations_map_every_source():
    mapping = {
        "S1": {"section": "A.1 Guide", "page": 47, "type": "table", "label": "Table A.1.1"},
        "S3": {"section": "A.1 Guide", "page": 47, "type": "text", "label": ""},
    }

    sources = cited_sources("Kernel SVM and k-NN are slow [S1, S3].", mapping, [])

    assert [(source["type"], source["label"]) for source in sources] == [
        ("table", "Table A.1.1"),
        ("text", ""),
    ]


def test_named_table_is_always_a_source():
    prose = {
        "id": "text-p017-100",
        "section": "3.5 Regularisation",
        "page": 17,
        "type": "text",
        "label": "3.5 Regularisation",
    }
    table = {
        "id": "table-3-5-1",
        "section": "3.5 Regularisation",
        "page": 18,
        "type": "table",
        "label": "Table 3.5.1",
    }
    hits = [
        Retrieved(chunk=prose, score=1.0, cosine=0.0, bm25=0.0),
        Retrieved(chunk=table, score=0.9, cosine=0.0, bm25=0.0),
    ]
    answer_text = "No, ridge regression does not set weights exactly to zero [S1]."

    sources = ensure_named_source(
        "According to Table 3.5.1, does ridge regression set weights exactly to zero?",
        answer_text,
        [dict(prose)],
        hits,
    )
    assert sources[0]["label"] == "Table 3.5.1"
    assert sources[0]["type"] == "table"

    refusal_sources = ensure_named_source(
        "According to Table 3.5.1, does ridge regression set weights exactly to zero?",
        REFUSAL,
        [dict(prose)],
        hits,
    )
    assert refusal_sources == [dict(prose)]
