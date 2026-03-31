from typing import TypedDict, List, Dict

class AgentState(TypedDict):
    question: str
    route: str
    search_results: List[Dict]
    context: str
    final_prompt: str