from app.agent.prompt_engine import build_direct_prompt, build_general_prompt
from app.services.llm import ask_llm
from app.services.scraper import fetch_page_content
from app.services.search import search_web

_ROUTER_PROMPT = """\
Decide if this question requires web search.

Return ONLY one word: "search" or "answer".

search → question needs current info, news, statistics, or external knowledge
answer → question can be answered from general knowledge alone

Question:
{question}"""


def router_node(state):
    decision = ask_llm(_ROUTER_PROMPT.format(question=state["question"])).lower()
    return {"route": "search" if "search" in decision else "answer"}


def direct_answer_node(state):
    return {"final_prompt": build_direct_prompt(state["question"])}


def search_node(state):
    return {"search_results": search_web(state["question"])}


def scrape_node(state):
    context = "\n\n".join(
        fetch_page_content(r["url"]) for r in state["search_results"][:3]
    )
    return {"context": context}


def answer_node(state):
    prompt = build_general_prompt(
        context=state["context"], question=state["question"]
    )
    return {"final_prompt": prompt}