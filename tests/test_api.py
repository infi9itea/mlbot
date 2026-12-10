from fastapi.testclient import TestClient
from starlette.requests import Request

from app.config import settings
from app.main import app

client = TestClient(app)


def test_health_reports_index():
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["index"]["count"] >= 400


def test_calculator_answer_has_exact_schema():
    response = client.post("/ask", json={"question": "What is 15% of 240?"})
    assert response.status_code == 200
    payload = response.json()
    assert payload == {"answer": "15% of 240 is 36.", "sources": []}
    assert set(payload) == {"answer", "sources"}


def test_house_price_answer_cites_page_16():
    response = client.post(
        "/ask",
        json={
            "question": (
                "Using the fitted house-price model, what price is predicted "
                "for a 70 m2 house that is 5 years old?"
            )
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert "179,500" in payload["answer"]
    assert payload["sources"] == [
        {
            "section": "3.2 Fitting by Least Squares",
            "page": 16,
            "type": "text",
            "label": "",
        }
    ]


def test_empty_question_is_rejected():
    response = client.post("/ask", json={"question": ""})
    assert response.status_code == 422


def test_whitespace_only_question_is_rejected():
    response = client.post("/ask", json={"question": "   \n\t "})
    assert response.status_code == 422


def test_missing_index_is_a_503_not_a_500(monkeypatch):
    import app.main as main

    def missing_index(question):
        raise FileNotFoundError("data/index/faiss.index")

    monkeypatch.setattr(main, "answer", missing_index)
    response = client.post("/ask", json={"question": "What is overfitting?"})
    assert response.status_code == 503
    assert "Index unavailable" in response.json()["detail"]


def test_ask_reports_speed_and_model_in_headers():
    response = client.post("/ask", json={"question": "What is 15% of 240?"})
    assert response.status_code == 200
    assert response.json()["answer"] == "15% of 240 is 36."
    assert response.headers["X-Model"] == "python"
    assert response.headers["X-Response-Time-Ms"].isdigit()
    assert response.headers["X-Retrieval-Mode"]


def test_table_preview_returns_the_real_cells():
    response = client.get("/preview/table/Table A.1.1")
    assert response.status_code == 200
    payload = response.json()
    assert payload["label"] == "Table A.1.1"
    assert payload["page"] == 47
    assert payload["header"][0] == "Algorithm"
    slow = {
        row[0]: row[3]
        for row in payload["rows"]
        if row[0] in {"k-nearest neighbours", "Kernel SVM"}
    }
    assert slow == {"k-nearest neighbours": "slow", "Kernel SVM": "slow"}


def test_figure_preview_serves_the_cropped_png():
    response = client.get("/preview/figure/Figure 7.1.1")
    assert response.status_code == 200
    payload = response.json()
    assert payload["page"] == 33
    assert payload["image_url"] == "/figures/fig_7_1_1.png"

    image = client.get(payload["image_url"])
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    assert image.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_unknown_preview_is_404():
    assert client.get("/preview/table/Table 99.9.9").status_code == 404
    assert client.get("/preview/figure/Figure 99.9.9").status_code == 404
    assert client.get("/figures/not-a-real-figure.png").status_code == 404


def test_demo_password_protects_ui_and_api(monkeypatch):
    import base64

    from app.config import settings

    monkeypatch.setattr(settings, "demo_password", "letmein")

    assert client.get("/").status_code == 401
    assert client.get("/health").status_code == 200

    good = base64.b64encode(b"reviewer:letmein").decode()
    assert client.get("/", headers={"Authorization": f"Basic {good}"}).status_code == 200

    bad = base64.b64encode(b"reviewer:wrong").decode()
    assert client.get("/", headers={"Authorization": f"Basic {bad}"}).status_code == 401


def test_rate_limiter_hour_and_day_windows():
    from app.limits import RateLimiter

    limiter = RateLimiter()
    assert limiter.allow("a", per_hour=1, per_day=2, now=100.0) == (True, 0)

    allowed, retry = limiter.allow("a", per_hour=1, per_day=2, now=101.0)
    assert not allowed and retry == 3600

    assert limiter.allow("b", per_hour=1, per_day=2, now=102.0) == (True, 0)

    allowed, retry = limiter.allow("c", per_hour=1, per_day=2, now=103.0)
    assert not allowed and retry == 86398


def test_forged_forwarded_header_does_not_change_client_ip(monkeypatch):
    from app.main import _client_ip

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/ask",
        "headers": [(b"x-forwarded-for", b"1.2.3.4, 203.0.113.9")],
        "client": ("198.51.100.7", 12345),
    }
    request = Request(scope)

    monkeypatch.setattr(settings, "trusted_proxy_count", 0)
    assert _client_ip(request) == "198.51.100.7"

    monkeypatch.setattr(settings, "trusted_proxy_count", 1)
    assert _client_ip(request) == "203.0.113.9"


def test_generation_deadline_skips_to_groq_fallback(monkeypatch):
    import time

    import app.gemini as gemini
    import app.groq as groq

    def slow_post(path, payload, timeout=90.0):
        time.sleep(1.2)
        raise gemini.GeminiError("HTTP 503: slow")

    monkeypatch.setattr(gemini, "_post", slow_post)
    monkeypatch.setattr(gemini.settings, "generation_deadline_s", 0.05)
    monkeypatch.setattr(gemini.settings, "groq_api_key", "test-key")
    monkeypatch.setattr(
        groq,
        "generate",
        lambda prompt, temperature, max_tokens: ("Fast fallback [S1].", "groq:test"),
    )

    text, model = gemini.generate_with_model("What is overfitting?")
    assert text == "Fast fallback [S1]."
    assert model == "groq:test"


def test_query_embedding_budget_gives_up_quickly(monkeypatch):
    import time

    import httpx
    import pytest

    import app.gemini as gemini

    def failing_post(path, payload, timeout=90.0):
        raise gemini.GeminiError("HTTP 503: unavailable")

    monkeypatch.setattr(gemini, "_post", failing_post)
    monkeypatch.setattr(gemini.time, "sleep", lambda seconds: None)

    started = time.perf_counter()
    with pytest.raises((gemini.GeminiError, httpx.HTTPError)):
        gemini.embed_texts(["question"], task_type="RETRIEVAL_QUERY")
    assert time.perf_counter() - started < 8


def test_generation_deadline_without_groq_raises(monkeypatch):
    import pytest

    import app.gemini as gemini

    monkeypatch.setattr(gemini, "_candidates", lambda: ["slow-model"])
    monkeypatch.setattr(
        gemini,
        "_post",
        lambda path, payload, timeout=90.0: (_ for _ in ()).throw(
            gemini.GeminiError("HTTP 503: slow")
        ),
    )
    monkeypatch.setattr(gemini.settings, "generation_deadline_s", 0.001)
    monkeypatch.setattr(gemini.settings, "groq_api_key", "")

    with pytest.raises(gemini.GeminiError):
        gemini.generate_with_model("What is overfitting?")


def test_groq_fallback_when_gemini_has_no_candidates(monkeypatch):
    import app.gemini as gemini
    import app.groq as groq

    monkeypatch.setattr(gemini, "_candidates", lambda: [])
    monkeypatch.setattr(gemini.settings, "groq_api_key", "test-key")
    monkeypatch.setattr(
        groq,
        "generate",
        lambda prompt, temperature, max_tokens: ("Fallback answer [S1].", "groq:test"),
    )
    text, model = gemini.generate_with_model("What is overfitting?")
    assert text == "Fallback answer [S1]."
    assert model == "groq:test"
