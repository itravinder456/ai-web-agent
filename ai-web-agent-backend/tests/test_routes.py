from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import routes


def make_client() -> TestClient:
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def test_version_endpoint_defaults(monkeypatch):
    monkeypatch.delenv("BUILD_SHA", raising=False)
    monkeypatch.delenv("BUILD_TIME", raising=False)
    client = make_client()

    response = client.get("/api/version")

    assert response.status_code == 200
    assert response.json() == {"sha": "dev", "build_time": "unknown"}


def test_version_endpoint_reads_env(monkeypatch):
    monkeypatch.setenv("BUILD_SHA", "abc1234")
    monkeypatch.setenv("BUILD_TIME", "2026-01-01T00:00:00Z")
    client = make_client()

    response = client.get("/api/version")

    assert response.json() == {"sha": "abc1234", "build_time": "2026-01-01T00:00:00Z"}


def test_ask_stream_emits_token_and_sources_events(monkeypatch):
    fake_agent = MagicMock()
    fake_agent.invoke.return_value = {
        "final_prompt": "irrelevant, stream_llm is mocked",
        "search_results": [
            {"title": "T1", "url": "https://a.com", "snippet": "S1"},
            {"title": "T2", "url": "https://b.com", "snippet": "S2"},
        ],
    }
    monkeypatch.setattr(routes, "agent", fake_agent)
    monkeypatch.setattr(routes, "stream_llm", lambda prompt: iter(["Hello ", "world"]))

    client = make_client()
    response = client.post("/api/ask-stream", json={"question": "test question?"})

    assert response.status_code == 200
    body = response.text
    assert "event: token" in body
    assert "data: Hello " in body
    assert "data: world" in body
    assert "event: sources" in body
    assert '"title": "T1"' in body
    fake_agent.invoke.assert_called_once_with({"question": "test question?"})


def test_ask_stream_limits_sources_to_three(monkeypatch):
    fake_agent = MagicMock()
    fake_agent.invoke.return_value = {
        "final_prompt": "p",
        "search_results": [
            {"title": f"T{i}", "url": f"https://{i}.com", "snippet": "s"} for i in range(5)
        ],
    }
    monkeypatch.setattr(routes, "agent", fake_agent)
    monkeypatch.setattr(routes, "stream_llm", lambda prompt: iter([]))

    client = make_client()
    response = client.post("/api/ask-stream", json={"question": "q"})

    import json

    sources_line = next(line for line in response.text.splitlines() if line.startswith("data: ["))
    sources = json.loads(sources_line[len("data: "):])
    assert len(sources) == 3


def test_ask_stream_escapes_newlines_in_tokens(monkeypatch):
    fake_agent = MagicMock()
    fake_agent.invoke.return_value = {"final_prompt": "p", "search_results": []}
    monkeypatch.setattr(routes, "agent", fake_agent)
    monkeypatch.setattr(routes, "stream_llm", lambda prompt: iter(["line one\nline two"]))

    client = make_client()
    response = client.post("/api/ask-stream", json={"question": "q"})

    assert "data: line one\\nline two" in response.text
