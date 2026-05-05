# AutoAgent — Autonomous AI Agent Platform

> An AI agent that thinks, plans, and acts autonomously — browsing the web, reading documents, writing code, and querying GitHub to complete multi-step tasks in real time.

![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi)
![LangGraph](https://img.shields.io/badge/LangGraph-0.2-orange)
![React](https://img.shields.io/badge/React-18-61dafb?logo=react)
![Docker](https://img.shields.io/badge/Docker-ready-2496ed?logo=docker)
![License](https://img.shields.io/badge/license-MIT-green)

---

## What it does

Give AutoAgent a goal. It figures out the steps, picks the right tools, runs them — some in parallel — and delivers a reasoned answer with full visibility into every decision it made.

**Example tasks it handles autonomously:**

```
"Find the top 5 trending Python AI repos on GitHub and summarise what each one does."

"Read these 3 uploaded PDFs and write a comparison report across them."

"Search the web for the latest AWS S3 pricing, then calculate my monthly cost for 2TB."

"What are the open issues in the langchain-ai/langgraph repo? Group them by theme."
```

No hand-holding. No pre-scripted flows. The agent plans and executes on its own.

---

## Why this is interesting (technical highlights)

| What | How |
|---|---|
| **Parallel tool execution** | Multiple tools fire concurrently via `asyncio.gather` — web search + GitHub API in the same step |
| **SubAgent pattern** | `ResearchSubAgent` and `SummarySubAgent` handle focused subtasks and large output compression independently |
| **Context window management** | Token counter (tiktoken) monitors history length; auto-summarises at 70% of limit, hard-truncates at 90% |
| **RAG retrieval** | ChromaDB vector store with OpenAI embeddings — upload PDFs, ask questions, get cited answers |
| **Dual-layer memory** | Sliding window for short-term recency + vector store for long-term semantic recall |
| **Live execution trace** | Every planner decision, tool call, input/output, and latency is recorded and shown in the UI in real time |
| **Eval harness** | 8 benchmark tasks across 4 categories scored on tool usage, answer quality, completion, and efficiency |
| **Latency profiling** | `/profile` endpoint aggregates per-tool timing, flags bottlenecks, tracks parallel vs sequential call ratio |

---

## Architecture

```
User (React UI)
      │  WebSocket (token streaming)
      ▼
FastAPI Backend
      │
      ▼
LangGraph Agent
  ┌───────────────────────────────────────┐
  │  Planner (LLM)                        │
  │    ↓ decides tools + runs in parallel │
  │  Tool Router                          │
  │    ├── 🌐 Web Browser  (Playwright)   │
  │    ├── 📄 File Reader  (PDF/DOCX/CSV) │
  │    ├── 🔍 RAG Search   (ChromaDB)     │
  │    ├── 🐍 Python Exec  (sandboxed)    │
  │    └── 🐙 GitHub API                  │
  │    ↓ results feed back to planner     │
  │  SubAgents (Research / Summary)       │
  └───────────────────────────────────────┘
      │
      ▼
Memory System
  ├── Short-term: sliding window (last N turns)
  └── Long-term:  ChromaDB vector store (semantic recall)
```

---

## Stack

**Backend** — Python 3.12, FastAPI, LangGraph, LangChain, Anthropic/OpenAI APIs

**Agent** — LangGraph state machine, parallel tool execution (`asyncio.gather`), subagent delegation, tiktoken context management

**Tools** — Playwright (browser), pypdf (files), ChromaDB + OpenAI embeddings (RAG), GitHub REST API, sandboxed Python subprocess

**Frontend** — React 18, Vite, Tailwind CSS, WebSocket streaming, live trace panel

**Infra** — Docker Compose (backend + frontend + Redis), Nginx, API key auth, per-IP rate limiting

---

## Getting started

**Prerequisites:** Docker + Docker Compose, an Anthropic or OpenAI API key.

```bash
git clone https://github.com/yourusername/autonomous-agent
cd autonomous-agent

# Configure
cp backend/.env.example backend/.env
# → Add your ANTHROPIC_API_KEY (or OPENAI_API_KEY) to backend/.env

# Generate a secret key for API auth
python -c "import secrets; print(secrets.token_urlsafe(32))"
# → Paste output as API_SECRET_KEY in backend/.env

# Run everything
docker-compose up --build
```

Open **http://localhost:3000** — the agent is ready.

---

## Local dev (without Docker)

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
cp .env.example .env        # fill in your keys
uvicorn main:app --reload --port 8000

# Frontend (separate terminal)
cd frontend
npm install
npm run dev
```

---

## Running evals

```bash
# Run the full benchmark suite
make eval

# Run a single task category
cd backend && python -m evals.eval_harness --task web_search

# Save a JSON report
make eval-json
```

The harness scores the live agent across 8 tasks in 4 categories: `web_search`, `github`, `code`, `multi_step`. Each task is scored 0–100 on tool usage, answer quality, completion, and efficiency.

---

## Key API endpoints

| Endpoint | Description |
|---|---|
| `GET  /health` | Public health check |
| `POST /chat` | Non-streaming chat (returns full response + trace) |
| `WS   /ws/{session_id}` | Streaming WebSocket — tokens arrive live |
| `POST /upload` | Upload + auto-index a file into ChromaDB |
| `GET  /sessions/{id}/trace` | Full execution trace for a session |
| `GET  /sessions/{id}/profile` | Latency profile — slowest tools, bottlenecks |
| `POST /eval` | Run eval harness against live agent |

All endpoints (except `/health`) require `X-API-Key` header. WebSocket uses `?token=` query param.

---

## Project structure

```
autonomous-agent/
├── backend/
│   ├── agent/
│   │   ├── agent.py            # LangGraph graph, streaming, run loop
│   │   ├── parallel.py         # Parallel tool execution + SubAgent classes
│   │   └── context_manager.py  # Token counting + history summarisation
│   ├── tools/
│   │   ├── browser_tool.py     # Playwright web browser
│   │   ├── file_tool.py        # PDF / DOCX / CSV / JSON reader
│   │   ├── rag_tool.py         # ChromaDB vector store + ingestion
│   │   ├── python_tool.py      # Sandboxed Python executor
│   │   └── github_tool.py      # GitHub REST API (search, stats, files)
│   ├── evals/
│   │   └── eval_harness.py     # Benchmark tasks + scorer + CLI runner
│   ├── memory/
│   │   └── memory.py           # Dual-layer memory (window + vector)
│   ├── main.py                 # FastAPI app, auth, rate limiting, all routes
│   └── config.py               # Pydantic settings
├── frontend/
│   └── src/
│       ├── App.jsx             # Chat state, WebSocket orchestration
│       ├── components/
│       │   ├── ChatMessage.jsx # Streaming markdown renderer
│       │   ├── TracePanel.jsx  # Live execution trace UI
│       │   └── ...
│       └── hooks/useAgent.js   # WS connection + auth header injection
└── docker-compose.yml
```

---

## License

MIT
