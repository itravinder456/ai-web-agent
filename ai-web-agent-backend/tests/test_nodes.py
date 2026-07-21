from app.agent import nodes


def test_router_node_routes_to_search_when_llm_says_search(monkeypatch):
    monkeypatch.setattr(nodes, "ask_llm", lambda prompt: "search")

    result = nodes.router_node({"question": "What's the weather in Tokyo right now?"})

    assert result == {"route": "search"}


def test_router_node_routes_to_answer_when_llm_says_answer(monkeypatch):
    monkeypatch.setattr(nodes, "ask_llm", lambda prompt: "answer")

    result = nodes.router_node({"question": "What is 2 + 2?"})

    assert result == {"route": "answer"}


def test_router_node_is_case_insensitive(monkeypatch):
    monkeypatch.setattr(nodes, "ask_llm", lambda prompt: "SEARCH")

    result = nodes.router_node({"question": "Any question"})

    assert result == {"route": "search"}


def test_direct_answer_node_builds_prompt_from_question():
    result = nodes.direct_answer_node({"question": "Explain recursion."})

    assert "Explain recursion." in result["final_prompt"]


def test_search_node_returns_search_results(monkeypatch):
    fake_results = [{"title": "t", "url": "u", "snippet": "s"}]
    monkeypatch.setattr(nodes, "search_web", lambda query: fake_results)

    result = nodes.search_node({"question": "latest AI news"})

    assert result == {"search_results": fake_results}


def test_scrape_node_joins_content_from_up_to_three_results(monkeypatch):
    fetched = {
        "url1": "content one",
        "url2": "content two",
        "url3": "content three",
        "url4": "content four (should be ignored)",
    }
    monkeypatch.setattr(nodes, "fetch_page_content", lambda url: fetched[url])

    state = {
        "search_results": [
            {"url": "url1"},
            {"url": "url2"},
            {"url": "url3"},
            {"url": "url4"},
        ]
    }
    result = nodes.scrape_node(state)

    assert result["context"] == "content one\n\ncontent two\n\ncontent three"


def test_answer_node_builds_prompt_from_context_and_question():
    state = {"context": "some retrieved context", "question": "What happened?"}

    result = nodes.answer_node(state)

    assert "some retrieved context" in result["final_prompt"]
    assert "What happened?" in result["final_prompt"]
