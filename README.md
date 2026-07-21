# AI Web Agent

[![Tests](https://github.com/itravinder456/ai-web-agent/actions/workflows/test.yml/badge.svg)](https://github.com/itravinder456/ai-web-agent/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

An AI-powered research assistant that decides whether a question can be answered from general knowledge or needs live web search, then streams a grounded markdown answer back to the user in real time.

---

## How it works

```
User question
      │
      ▼
 ┌─────────┐   "search" / "answer"
 │ Router  │──────────────────────────────────────┐
 │  (LLM)  │                                      │
 └────┬────┘                                      │
      │ search                                    │ answer
      ▼                                           ▼
 ┌──────────┐      ┌──────────┐          ┌──────────────┐
 │  Search  │─────▶│  Scrape  │          │ Direct Answer│
 │DuckDuckGo│      │  (BS4)   │          │    Node      │
 └──────────┘      └────┬─────┘          └──────┬───────┘
                        │ context                │ prompt
                        ▼                        │
                 ┌─────────────┐                 │
                 │ Answer Node │─────────────────┘
                 │(builds prompt)
                 └──────┬──────┘
                        │ final_prompt
                        ▼
               ┌─────────────────┐
               │  Groq LLM SSE   │ ──▶ HTTP Server-Sent Events ──▶ UI
               │ (llama-3.1-8b)  │
               └─────────────────┘
```

The agent is built with **LangGraph** — each box is a node in a compiled `StateGraph`. Routing is a conditional edge decided by a single LLM call.

---

## Tech stack

| Layer               | Technology                                             |
| ------------------- | ------------------------------------------------------ |
| Agent orchestration | [LangGraph](https://github.com/langchain-ai/langgraph) |
| LLM                 | [Groq](https://groq.com/) — `llama-3.1-8b-instant`     |
| Web search          | DuckDuckGo Search (no API key required)                |
| Page scraping       | `requests` + BeautifulSoup4                            |
| Backend API         | FastAPI + Uvicorn, SSE streaming                       |
| Frontend            | Next.js 16 (App Router), React 19, Tailwind CSS 4      |
| Markdown rendering  | `react-markdown` + `remark-gfm`                        |
| Secrets             | AWS Secrets Manager (IAM role or AssumeRole)           |
| Containers          | Docker — multi-stage frontend, slim backend            |
| Cloud               | AWS ECS (Fargate), ALB                                 |

---

## Quick start — Docker Compose

```bash
# 1. Copy the example env and fill in your values
cp ai-web-agent-backend/.env.example ai-web-agent-backend/.env

# 2. Start both services
docker compose up --build
```

| Service     | URL                        |
| ----------- | -------------------------- |
| Frontend    | http://localhost:3000      |
| Backend API | http://localhost:8000      |
| API docs    | http://localhost:8000/docs |

---

## Manual dev setup

### Backend

```bash
cd ai-web-agent-backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env             # fill in GROQ_SECRET_KEY
uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd ai-web-agent-frontend
npm install
# create .env.local if the backend is not on localhost:8000
echo "NEXT_PUBLIC_BACKEND_URL=http://localhost:8000" > .env.local
npm run dev
```

---

## Environment variables

### Backend (`ai-web-agent-backend/.env`)

| Variable          | Required | Description                                                                                       |
| ----------------- | -------- | ------------------------------------------------------------------------------------------------- |
| `GROQ_SECRET_KEY` | Yes      | Groq API key — loaded from AWS Secrets Manager (set `LOCAL_DEV=true` to read from `.env` instead) |
| `GROQ_MODEL`      | No       | Model ID, defaults to `llama-3.1-8b-instant`                                                      |
| `AWS_SECRET_NAME` | AWS only | ARN of the Secrets Manager secret                                                                 |
| `AWS_ROLE_ARN`    | AWS only | IAM role to assume for Secrets Manager access (local dev)                                         |
| `AWS_REGION`      | No       | AWS region, defaults to `ap-south-2`                                                              |
| `ALLOWED_ORIGINS` | No       | Comma-separated CORS origins, defaults to `http://localhost:3000`                                 |
| `LOCAL_DEV`       | Dev      | Set to `true` to skip AWS and read `GROQ_SECRET_KEY` directly from `.env`                         |

### Frontend (`ai-web-agent-frontend/.env.local`)

| Variable                  | Description                                           |
| ------------------------- | ----------------------------------------------------- |
| `NEXT_PUBLIC_BACKEND_URL` | Full URL of the backend, e.g. `http://localhost:8000` |

---

## Project structure

```
ai-web-agent/
├── ai-web-agent-backend/
│   ├── app/
│   │   ├── main.py             # FastAPI app + CORS setup
│   │   ├── config.py           # Secret loader (AWS / .env)
│   │   ├── agent/
│   │   │   ├── graph.py        # LangGraph StateGraph definition
│   │   │   ├── nodes.py        # Router, search, scrape, answer nodes
│   │   │   ├── prompt_engine.py# Prompt templates
│   │   │   └── state.py        # AgentState TypedDict
│   │   ├── api/
│   │   │   └── routes.py       # POST /api/ask-stream, GET /api/version
│   │   ├── aws/
│   │   │   └── assume_role.py  # STS AssumeRole helper
│   │   └── services/
│   │       ├── llm.py          # Groq client (ask + stream)
│   │       ├── scraper.py      # HTML page content extractor
│   │       └── search.py       # DuckDuckGo search wrapper
│   ├── Dockerfile
│   └── requirements.txt
├── ai-web-agent-frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── page.tsx        # Root page
│   │   │   └── layout.tsx
│   │   ├── components/
│   │   │   └── ChatUI.tsx      # Main chat interface
│   │   └── services/
│   │       └── api.ts          # SSE streaming client
│   ├── Dockerfile              # Multi-stage build
│   └── package.json
├── deploy/
│   ├── DEPLOYMENT.md           # ECS Fargate deployment guide (tracked)
│   ├── deploy.ps1              # Deploy script (gitignored — account-specific)
│   └── *.json                  # ECS task definitions (gitignored — account-specific)
└── docker-compose.yml          # Local dev orchestration
```

---

## API reference

### `POST /api/ask-stream`

Runs the agent and streams the answer as [Server-Sent Events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events).

**Request body**

```json
{ "question": "What are the latest features in Python 3.13?" }
```

**SSE events**

| Event     | Payload    | Description                           |
| --------- | ---------- | ------------------------------------- |
| `token`   | `string`   | Incremental LLM output chunk          |
| `sources` | `Source[]` | Up to 3 web sources used (JSON array) |

### `GET /api/version`

Returns the deployed build SHA and timestamp.

```json
{ "sha": "a1b2c3d", "build_time": "2026-03-31T12:00:00Z" }
```

---

## Testing

```bash
cd ai-web-agent-backend
pip install -r requirements-dev.txt
pytest --cov=app --cov-report=term-missing
```

The suite covers the router/search/scrape/answer nodes, the full LangGraph agent flow (both routing paths), the SSE API routes, the scraper/search services, and the config/secrets loader — all with the LLM, search, and HTTP calls mocked out, so no API keys or network access are required to run it. Frontend checks (`eslint`, `tsc --noEmit`, production build) run in the same CI workflow.

---

## Deployment

Deployed on AWS ECS Fargate behind an Application Load Balancer (path-based routing: `/api/*` → backend, `/*` → frontend). See [deploy/DEPLOYMENT.md](deploy/DEPLOYMENT.md) for the full guide, including the architecture diagram and a "lessons learned" section covering real issues hit along the way (AZ mismatches, security group rules, IAM role-chaining on ECS).

---

## License

[MIT](LICENSE)
