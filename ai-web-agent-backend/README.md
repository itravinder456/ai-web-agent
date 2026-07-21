## AI Web Agent Backend

This project implements a modular, LangGraph-based AI agent backend using FastAPI. It features web search and scraping capabilities to provide context-aware answers to user queries, powered by Groq LLMs.

### Key Features

- **Intelligent Routing**: Automatically decides whether to provide a direct answer or search the web.
- **Web Search & Scraping**: Utilizes `duckduckgo_search` and `BeautifulSoup` to retrieve and parse real-time information.
- **Streaming Responses**: Uses FastAPI `StreamingResponse` to deliver LLM-generated answers and source metadata in real-time.
- **Modular Architecture**: Built with LangGraph for state-managed agent workflows.

---

### Prerequisites

- Python 3.10+
- A [Groq API Key](https://console.groq.com/)

---

### Local Running Instructions

#### 1. Setup Environment

Clone the repository and install the dependencies:

```bash
pip install -r requirements.txt

```

#### 2. Configure Environment Variables

Create a `.env` file in the root directory and add the following keys:

```env
GROQ_SECRET_KEY=your_actual_GROQ_SECRET_KEY_here
GROQ_MODEL=llama-3.3-70b-versatile  # Or your preferred Groq-supported model

```

#### 3. Run the Application

Start the FastAPI server using `uvicorn`:

```bash
uvicorn app.main:app --reload

```

The server will start at `http://127.0.0.1:8000`.

---

### Project Structure

- `app/agent/`: Contains the agent's logic, including the state definition, routing, and graph orchestration.
- `app/services/`: Includes integration services for LLMs, web search, and page scraping.
- `app/main.py`: Entry point for the FastAPI application.

### API Endpoints

- **POST `/api/ask-stream`**: Accepts a JSON body `{"question": "your query"}` and returns a Server-Sent Events (SSE) stream containing tokenized answers and source metadata.
- **GET `/api/version`**: Returns the deployed build SHA and timestamp.

### Running tests

```bash
pip install -r requirements-dev.txt
pytest --cov=app --cov-report=term-missing
```

See the [root README](../README.md) for the full architecture overview, Docker Compose setup, and deployment guide.
