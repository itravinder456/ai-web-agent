"""API route definitions for the AI Web Agent."""

import json
import os

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.agent.graph import agent
from app.services.llm import stream_llm

router = APIRouter(prefix="/api")


class AskRequest(BaseModel):
    question: str


@router.get("/version")
def version():
    """Return the deployed build SHA and timestamp."""
    return {
        "sha": os.environ.get("BUILD_SHA", "dev"),
        "build_time": os.environ.get("BUILD_TIME", "unknown"),
    }


@router.post("/ask-stream")
def ask_stream(request: AskRequest):
    """Run the agent and stream the answer back as Server-Sent Events.

    Events emitted:
      - ``token``   – incremental LLM output chunks
      - ``sources`` – JSON array of up to 3 web sources used
    """

    def generate():
        result = agent.invoke({"question": request.question})

        for chunk in stream_llm(result["final_prompt"]):
            safe_chunk = chunk.replace("\n", "\\n")
            yield f"event: token\ndata: {safe_chunk}\n\n"

        sources = [
            {"title": r["title"], "url": r["url"], "snippet": r["snippet"]}
            for r in result.get("search_results", [])[:3]
        ]
        yield f"event: sources\ndata: {json.dumps(sources)}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")

