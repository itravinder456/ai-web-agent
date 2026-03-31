from groq import Groq
from app import config

_client: Groq | None = None


def _get_client() -> Groq:
    """Return the Groq client, creating it on first call after load_config()."""
    global _client
    if _client is None:
        _client = Groq(api_key=config.get("GROQ_SECRET_KEY"))
    return _client


def ask_llm(prompt: str) -> str:
    response = _get_client().chat.completions.create(
        model=config.get("GROQ_MODEL"),
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content


def stream_llm(prompt: str):
    stream = _get_client().chat.completions.create(
        model=config.get("GROQ_MODEL"),
        messages=[{"role": "user", "content": prompt}],
        stream=True,
    )

    buffer = ""
    for chunk in stream:
        token = chunk.choices[0].delta.content
        if not token:
            continue
        buffer += token
        if len(buffer) > 20:
            yield buffer
            buffer = ""

    if buffer:
        yield buffer