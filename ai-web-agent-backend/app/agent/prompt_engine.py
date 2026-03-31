"""Prompt templates and builders for the AI Web Agent."""

GENERAL_PROMPT_TEMPLATE = """Answer the question using the context below. Use markdown formatting.

Context:
{context}

Question:
{question}
"""

DIRECT_ANSWER_PROMPT_TEMPLATE = """Answer the question clearly using markdown formatting.

Question:
{question}
"""


def build_general_prompt(context: str, question: str) -> str:
    """Build a grounded-answer prompt from retrieved web context."""
    return GENERAL_PROMPT_TEMPLATE.format(context=context, question=question)


def build_direct_prompt(question: str) -> str:
    """Build a direct-answer prompt for questions that need no web search."""
    return DIRECT_ANSWER_PROMPT_TEMPLATE.format(question=question)
