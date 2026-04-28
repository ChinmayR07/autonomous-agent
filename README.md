# 🤖 AutoAgent — Autonomous AI Agent

> A production-grade autonomous AI agent that can browse the web, read files, search documents, and complete multi-step tasks — powered by LangGraph, FastAPI, and React.

![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi)
![LangGraph](https://img.shields.io/badge/LangGraph-0.2-orange)
![React](https://img.shields.io/badge/React-18-61dafb?logo=react)
![Docker](https://img.shields.io/badge/Docker-ready-2496ed?logo=docker)

---

## ✨ Features

| Capability | Details |
|---|---|
| 🌐 **Web Browsing** | Playwright-powered headless browser for real URL scraping |
| 📄 **File Reading** | PDF, DOCX, CSV, JSON, TXT extraction |
| 🔍 **RAG Search** | ChromaDB vector store with semantic similarity search |
| 🐍 **Code Execution** | Sandboxed Python execution for data processing |
| 🧠 **Memory** | Dual-layer: sliding window (short-term) + vector store (long-term) |
| 📡 **Real-time** | WebSocket streaming with live tool activity indicators |
| 🔄 **Multi-step** | LangGraph loop: plan → tools → reflect → respond |

---

## 🏗️ Architecture

```
User Input (React UI)
       │
       ▼  WebSocket
FastAPI Backend
       │
       ▼
LangGraph Agent (Planner)
       │
  ┌────▼────────────────────────────────┐
  │           Tool Router               │
  └──┬──────┬──────────┬───────────────┘
     │      │          │          │
     ▼      ▼          ▼          ▼
  Browser  File     Python    RAG Search
(Playwright) Reader  Executor  (ChromaDB)
     │      │          │          │
     └──────┴──────────┴──────────┘
                   │
                   ▼
          Response Generator
                   │
                   ▼
            Memory System
         (Short + Long term)
```

---

## 🚀 Quick Start

### Prerequisites
- Docker & Docker Compose
- An Anthropic or OpenAI API key

### 1. Clone & Configure

```bash
git clone https://github.com/yourusername/autonomous-agent
cd autonomous-agent

# Copy and fill in your API keys
cp backend/.env.example backend/.env
nano backend/.env   # Add your ANTHROPIC_API_KEY or OPENAI_API_KEY
```

### 2. Run with Docker

```bash
docker-compose up --build
```

Then open **http://localhost:3000** 🎉

---

## 🛠️ Local Development

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python -m playwright install chromium

cp .env.example .env           # Add your API keys

uvicorn main:app --reload --port 8000
```

API docs at **http://localhost:8000/docs**

### Frontend

```bash
cd frontend
npm install
npm run dev
```

UI at **http://localhost:3000**

---

## 🔌 API Reference

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health check + config info |
| `/chat` | POST | HTTP chat (non-streaming) |
| `/ws/{session_id}` | WS | WebSocket streaming chat |
| `/upload` | POST | Upload + index a file |
| `/documents` | GET | List indexed documents |
| `/sessions/{id}/history` | GET | Conversation history |
| `/sessions/{id}` | DELETE | Clear a session |

### WebSocket Protocol

**Client → Server:**
```json
{ "message": "Find the latest S3 pricing" }
```

**Server → Client events:**
```json
{ "type": "thinking", "content": "Planning..." }
{ "type": "tool",     "content": "web_browser" }
{ "type": "done",     "content": "...", "tools_used": ["web_browser"], "iterations": 3 }
{ "type": "error",    "content": "..." }
```

---

## 🧰 Tools

### `web_browser`
Playwright-powered headless Chromium. Actions: `read`, `links`, `screenshot`, `search_google`.

### `file_reader`
Reads PDF (pypdf), DOCX (python-docx), CSV, JSON, TXT from the upload directory.

### `document_search`
Semantic search over indexed files using ChromaDB + OpenAI embeddings. Auto-splits documents into 1000-char chunks with 200-char overlap.

### `python_executor`
Subprocess-isolated Python execution with timeout and basic security checks.

---

## 🧠 Agent Loop (LangGraph)

```
START
  │
  ▼
planner ──── uses LLM to decide action
  │
  ├── has tool_calls? → tools node → back to planner
  │
  └── no tool_calls? → END
```

The agent iterates up to `MAX_ITERATIONS` (default: 10) times before forcing a response.

---

## 📁 Project Structure

```
autonomous-agent/
├── backend/
│   ├── main.py              # FastAPI app + routes
│   ├── config.py            # Pydantic settings
│   ├── agent/
│   │   └── agent.py         # LangGraph agent + state machine
│   ├── tools/
│   │   ├── browser_tool.py  # Playwright web browser
│   │   ├── file_tool.py     # File reader
│   │   ├── python_tool.py   # Code executor
│   │   └── rag_tool.py      # ChromaDB RAG
│   ├── memory/
│   │   └── memory.py        # Dual-layer memory system
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── App.jsx           # Main app + chat state
│   │   ├── components/
│   │   │   ├── ChatMessage.jsx
│   │   │   ├── ChatInput.jsx
│   │   │   ├── Sidebar.jsx
│   │   │   ├── FileUpload.jsx
│   │   │   └── ToolBadge.jsx
│   │   └── hooks/
│   │       └── useAgent.js   # WS + API hooks
│   └── Dockerfile
├── docker-compose.yml
└── README.md
```

---

## ⚙️ Configuration

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `anthropic` | `anthropic` or `openai` |
| `LLM_MODEL` | `claude-opus-4-5` | Model name |
| `MAX_ITERATIONS` | `10` | Max agent loop iterations |
| `AGENT_TIMEOUT` | `120` | Timeout in seconds |
| `CHROMA_PERSIST_DIR` | `./data/chroma` | Vector DB path |
| `UPLOAD_DIR` | `./data/uploads` | File upload directory |

---

## 🗺️ Roadmap

- [ ] Streaming token output (SSE)
- [ ] Agent memory summarization
- [ ] Multi-agent collaboration
- [ ] Tool plugin system
- [ ] Auth / multi-user sessions
- [ ] Pinecone support

---

## 📄 License

MIT — use freely, build great things.
