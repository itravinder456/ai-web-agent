from langgraph.graph import StateGraph
from app.agent.state import AgentState
from app.agent.nodes import (
    router_node,
    direct_answer_node,
    search_node,
    scrape_node,
    answer_node
)

graph = StateGraph(AgentState)

graph.add_node("router", router_node)
graph.add_node("direct_answer", direct_answer_node)
graph.add_node("search", search_node)
graph.add_node("scrape", scrape_node)
graph.add_node("answer", answer_node)

graph.set_entry_point("router")


def route_decision(state):
    return state["route"]


graph.add_conditional_edges(
    "router",
    route_decision,
    {
        "answer": "direct_answer",
        "search": "search"
    }
)

graph.add_edge("search", "scrape")
graph.add_edge("scrape", "answer")

agent = graph.compile()