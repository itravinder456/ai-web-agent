from app.agent import nodes
from app.agent.graph import agent, route_decision


def test_route_decision_reads_route_key_from_state():
    assert route_decision({"route": "search"}) == "search"
    assert route_decision({"route": "answer"}) == "answer"


def test_agent_takes_direct_answer_path(monkeypatch):
    monkeypatch.setattr(nodes, "ask_llm", lambda prompt: "answer")

    result = agent.invoke({"question": "What is 2 + 2?"})

    assert result["route"] == "answer"
    assert "What is 2 + 2?" in result["final_prompt"]
    assert "search_results" not in result


def test_agent_takes_search_path(monkeypatch):
    monkeypatch.setattr(nodes, "ask_llm", lambda prompt: "search")
    monkeypatch.setattr(
        nodes,
        "search_web",
        lambda query: [{"title": "T", "url": "https://example.com", "snippet": "S"}],
    )
    monkeypatch.setattr(nodes, "fetch_page_content", lambda url: "page content")

    result = agent.invoke({"question": "What's the news today?"})

    assert result["route"] == "search"
    assert result["context"] == "page content"
    assert "page content" in result["final_prompt"]
    assert "What's the news today?" in result["final_prompt"]
