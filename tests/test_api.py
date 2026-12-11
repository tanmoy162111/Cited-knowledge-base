import dataclasses
import json
import logging

import pytest
from fastapi.testclient import TestClient

from conftest import answer_json
from kb.api import create_app
from kb.llm import ProviderError


def client_for(settings, make_answerer, responder, **over):
    a, fake = make_answerer(responder)
    app = create_app(dataclasses.replace(settings, **over), answerer=a)
    return TestClient(app, raise_server_exceptions=False), fake


def GOOD(s, u):
    return answer_json(
        True,
        "Dried at 40 to 45 degrees for 6 hours [S1].",
        [{"source": "S1", "quote": "must be dried at 40 to 45 degrees for 6 hours"}],
    )


Q = {"question": "At what temperature must widgets be dried before assembly?"}


def test_main_interaction_returns_answer_with_citation(settings, make_answerer):
    c, _ = client_for(settings, make_answerer, GOOD)
    r = c.post("/api/ask", json=Q)
    body = r.json()
    assert r.status_code == 200 and body["status"] == "answered"
    assert body["citations"][0]["page_label"].endswith("2") and body["citations"][0]["link"]
    assert "raw_model_text" not in body


def test_refusal_is_a_normal_200(settings, make_answerer):
    c, _ = client_for(settings, make_answerer, GOOD)
    r = c.post("/api/ask", json={"question": "What is the load rating of QX-9000?"})
    assert r.status_code == 200 and r.json()["status"] == "refused"


@pytest.mark.parametrize("payload", [{}, {"question": ""}, {"question": 5}, {"question": "x" * 600}, [1, 2]])
def test_invalid_input_is_400(settings, make_answerer, payload):
    c, fake = client_for(settings, make_answerer, GOOD)
    r = c.post("/api/ask", json=payload)
    assert r.status_code == 400 and r.json()["reason"] == "invalid_input" and fake.calls == []


def test_non_json_body_is_400(settings, make_answerer):
    c, _ = client_for(settings, make_answerer, GOOD)
    assert c.post("/api/ask", content=b"not json", headers={"content-type": "application/json"}).status_code == 400


def test_rate_limit_returns_429(settings, make_answerer):
    c, _ = client_for(settings, make_answerer, GOOD, rate_limit_per_minute=2)
    codes = [c.post("/api/ask", json=Q).status_code for _ in range(4)]
    assert codes == [200, 200, 429, 429]


def test_daily_cap_blocks_before_model_is_called(settings, make_answerer):
    c, fake = client_for(settings, make_answerer, GOOD, daily_request_cap=1)
    assert c.post("/api/ask", json=Q).status_code == 200
    n = len(fake.calls)
    r = c.post("/api/ask", json=Q)
    assert r.status_code == 429 and r.json()["reason"] == "daily_cap" and len(fake.calls) == n


def test_provider_error_is_503_with_friendly_message(settings, make_answerer):
    c, _ = client_for(
        settings,
        make_answerer,
        lambda s, u: ProviderError("provider_timeout", "The language model took too long to respond."),
    )
    r = c.post("/api/ask", json=Q)
    assert r.status_code == 503 and r.json()["reason"] == "provider_timeout"


def test_unexpected_exception_leaks_nothing(settings, make_answerer):
    a, _ = make_answerer(GOOD)
    a.answer = lambda q: (_ for _ in ()).throw(RuntimeError("secret path /home/x/.env key=sk-abcdef123456"))
    c = TestClient(create_app(settings, answerer=a), raise_server_exceptions=False)
    r = c.post("/api/ask", json=Q)
    assert r.status_code == 500 and "sk-abc" not in r.text and "/home" not in r.text and "Traceback" not in r.text


def test_missing_api_key_gives_setup_message_not_crash(settings, make_answerer, monkeypatch):
    s = dataclasses.replace(settings, llm_provider="anthropic", anthropic_api_key="")
    c = TestClient(create_app(s), raise_server_exceptions=False)
    r = c.post("/api/ask", json=Q)
    assert (
        r.status_code == 503
        and r.json()["reason"] == "provider_not_configured"
        and "ANTHROPIC_API_KEY" in r.json()["message"]
    )
    assert "setup_problem" in c.get("/api/collection").json()


def test_collection_endpoint_and_headers(settings, make_answerer):
    c, _ = client_for(settings, make_answerer, GOOD)
    r = c.get("/api/collection")
    body = r.json()
    assert body["name"] == "Synthetic fixture" and body["status"] == "prototype" and body["model"]["test_mode"] is True
    assert body["chunks"] > 0 and body["examples"]
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert "ANTHROPIC" not in json.dumps(body)


def test_ui_page_is_served_with_accessibility_basics(settings, make_answerer):
    c, _ = client_for(settings, make_answerer, GOOD)
    html = c.get("/").text
    assert '<html lang="en">' in html and 'for="question"' in html and "viewport" in html and "Prototype" in html
    assert c.get("/static/app.js").status_code == 200 and c.get("/static/styles.css").status_code == 200
    assert "innerHTML" not in c.get("/static/app.js").text  # server text must only be inserted as text


def test_openapi_and_docs_not_exposed(settings, make_answerer):
    c, _ = client_for(settings, make_answerer, GOOD)
    assert c.get("/openapi.json").status_code == 404 and c.get("/docs").status_code == 404


def test_auto_ingest_off_never_ingests(settings, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("ingest must not run when AUTO_INGEST=0")

    monkeypatch.setattr("kb.retrieve.ingest", boom)
    s = dataclasses.replace(settings, auto_ingest=False)
    c = TestClient(create_app(s), raise_server_exceptions=False)
    assert c.get("/api/health").json() == {"ok": False}
    r = c.post("/api/ask", json=Q)
    assert r.status_code == 503 and r.json()["reason"] == "index_unavailable"
    assert not s.index_dir.exists()


def test_auto_ingest_on_builds_missing_index(settings):
    c = TestClient(create_app(settings), raise_server_exceptions=False)
    assert c.get("/api/health").json() == {"ok": True}
    assert (settings.index_dir / "meta.json").exists()


def test_provider_setup_error_detail_is_redacted_in_logs(settings, chunks, monkeypatch, caplog):
    def boom(s):
        raise ProviderError(
            "provider_unavailable", "Model unavailable.", detail="upstream said x-api-key: sk-ant-SECRET-VALUE-12345"
        )

    monkeypatch.setattr("kb.api.make_provider", boom)
    caplog.set_level(logging.DEBUG, logger="kb")
    c = TestClient(create_app(settings), raise_server_exceptions=False)
    assert "provider_setup_failed" in caplog.text
    assert "sk-ant-SECRET-VALUE-12345" not in caplog.text
    assert "[redacted]" in caplog.text
    r = c.post("/api/ask", json=Q)
    assert r.status_code == 503 and r.json()["reason"] == "provider_unavailable"
