import os

from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import config

# Load secrets first — before any service module is imported
config.load_config()

# Import routes only after secrets are in os.environ
from app.api.routes import router  # noqa: E402

app = FastAPI(
    title="AI Web Agent",
    description="LangGraph-powered web research agent with streaming SSE responses.",
    version="1.0.0",
)

# CORS — configure via ALLOWED_ORIGINS env var (comma-separated).
# Defaults to localhost:3000 for local development.
_origins = [
    o.strip()
    for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(404)
async def not_found_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=404,
        content={"error": "Not found", "path": request.url.path},
    )


app.include_router(router)