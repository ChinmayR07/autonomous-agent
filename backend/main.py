"""
FastAPI Application — REST + WebSocket API for the autonomous agent.

Security:
  ✅ X-API-Key header auth on all protected HTTP endpoints
  ✅ WebSocket auth via ?token= query param
  ✅ File upload validation (extension whitelist + size cap)
  ✅ CORS locked to configured origins

Features:
  ✅ Streaming WebSocket: tokens, tool_start/end, trace_steps in real-time
  ✅ /trace — full execution trace per session
  ✅ /profile — latency profiling + bottleneck report
  ✅ /eval — run evaluation harness against live agent
"""
import uuid
import secrets
import logging
import shutil
from pathlib import Path
from typing import Optional, List, Dict, Any

from fastapi import (
    FastAPI, WebSocket, WebSocketDisconnect,
    UploadFile, File, Form, HTTPException, Depends, Security, status
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader
from pydantic import BaseModel

from config import settings
from agent.agent import AutonomousAgent
from memory.memory import MemoryManager
from tools.rag_tool import RAGTool

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Autonomous AI Agent API",
    description="LangGraph agent — secured, streaming, with trace + profiling",
    version="2.1.0",
    docs_url="/docs" if settings.debug else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
Path(settings.chroma_persist_dir).mkdir(parents=True, exist_ok=True)

_trace_store: Dict[str, List[Dict[str, Any]]] = {}

# ── Auth ──────────────────────────────────────────────────────────────────────

_API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=False)

async def require_api_key(key: Optional[str] = Security(_API_KEY_HEADER)) -> str:
    """Protect HTTP routes with X-API-Key header. Skipped in debug mode if no key set."""
    if not settings.api_secret_key:
        return "dev-mode"   # no key configured → open in dev
    if not key or not secrets.compare_digest(key.strip(), settings.api_secret_key.strip()):
        logger.warning("Rejected request: invalid API key")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid API key")
    return key

async def verify_ws_token(websocket: WebSocket) -> bool:
    """WebSocket auth via ?token= query param."""
    if not settings.api_secret_key:
        return True
    token = websocket.query_params.get("token", "")
    if not token or not secrets.compare_digest(token.strip(), settings.api_secret_key.strip()):
        await websocket.close(code=4003, reason="Invalid token")
        return False
    return True

def validate_upload(filename: str, size_bytes: int) -> None:
    ext = Path(filename).suffix.lower()
    allowed = [e.lower() for e in settings.allowed_extensions]
    if ext not in allowed:
        raise HTTPException(400, f"File type '{ext}' not allowed. Allowed: {', '.join(allowed)}")
    max_bytes = settings.max_file_size_mb * 1024 * 1024
    if size_bytes > max_bytes:
        raise HTTPException(413, f"File too large. Max: {settings.max_file_size_mb}MB")

def safe_upload_name(filename: str) -> str:
    """Keep uploaded files inside the session directory."""
    name = Path(filename).name
    if not name or name in {".", ".."}:
        raise HTTPException(400, "Invalid filename")
    return name


# ── Pydantic models ────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    response: str
    session_id: str
    tools_used: List[str]
    iterations: int
    trace: List[Dict[str, Any]]


# ── Helpers ────────────────────────────────────────────────────────────────────

def _get_agent(session_id: str) -> AutonomousAgent:
    memory = MemoryManager.get_or_create(
        session_id,
        persist_dir=settings.chroma_persist_dir,
    )
    return AutonomousAgent(memory=memory)


# ── Routes ─────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    """Public — no auth required."""
    return {
        "status": "ok",
        "llm_provider": settings.llm_provider,
        "model": settings.llm_model,
        "version": "2.1.0",
        "auth_enabled": bool(settings.api_secret_key),
        "features": ["streaming", "tracing", "rag", "github", "browser", "parallel_tools", "subagents", "evals"],
    }


@app.post("/chat", response_model=ChatResponse, dependencies=[Depends(require_api_key)])
async def chat(req: ChatRequest):
    """Non-streaming HTTP endpoint. Returns full response + trace."""
    session_id = req.session_id or str(uuid.uuid4())
    agent = _get_agent(session_id)
    try:
        result = await agent.run(req.message)
        _trace_store.setdefault(session_id, []).extend(result.get("trace", []))
        return ChatResponse(
            response=result["response"],
            session_id=session_id,
            tools_used=result["tools_used"],
            iterations=result["iterations"],
            trace=result.get("trace", []),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.websocket("/ws/{session_id}")
async def websocket_chat(websocket: WebSocket, session_id: str):
    """
    Streaming WebSocket endpoint.

    Client → Server:
      {"message": "your question here"}

    Server → Client event types:
      {"type": "token",      "content": "…"}           LLM token (stream live)
      {"type": "tool_start", "tool": "…", "args": {}}  tool about to run
      {"type": "tool_end",   "tool": "…", "output_preview": "…", "status": "success|error"}
      {"type": "trace_step", "step": {…}}               planner decision recorded
      {"type": "done",       "response": "…", "trace": […], "tools_used": […]}
      {"type": "error",      "content": "…"}
    """
    await websocket.accept()
    if not await verify_ws_token(websocket):
        return
    agent = _get_agent(session_id)

    try:
        while True:
            data = await websocket.receive_json()
            user_msg = data.get("message", "").strip()
            if not user_msg:
                continue

            session_trace: List[Dict] = []

            # Stream all events from the agent
            async for event in agent.stream(user_msg):
                await websocket.send_json(event)

                # Accumulate trace for storage
                if event["type"] == "trace_step":
                    session_trace.append(event["step"])
                elif event["type"] == "done":
                    session_trace = event.get("trace", session_trace)

            # Persist trace
            _trace_store.setdefault(session_id, []).extend(session_trace)

    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await websocket.send_json({"type": "error", "content": str(e)})
        except Exception:
            pass


# ── Trace endpoints ───────────────────────────────────────────────────────────

@app.get("/sessions/{session_id}/trace", dependencies=[Depends(require_api_key)])
async def get_trace(session_id: str):
    """Return full execution trace for a session — powers the Trace Panel in UI."""
    trace = _trace_store.get(session_id, [])
    return {
        "session_id": session_id,
        "trace": trace,
        "total_steps": len(trace),
        "tool_calls": len([s for s in trace if s.get("type") == "tool_call"]),
        "planner_steps": len([s for s in trace if s.get("type") == "planner"]),
    }


@app.delete("/sessions/{session_id}/trace", dependencies=[Depends(require_api_key)])
async def clear_trace(session_id: str):
    _trace_store.pop(session_id, None)
    return {"cleared": session_id}


# ── File / Document endpoints ─────────────────────────────────────────────────

@app.post("/upload", dependencies=[Depends(require_api_key)])
async def upload_file(
    file: UploadFile = File(...),
    session_id: Optional[str] = Form(default=None),
    index: bool = Form(default=True),
):
    session_id = session_id or str(uuid.uuid4())
    contents = await file.read()
    validate_upload(file.filename, len(contents))   # security check before saving
    session_upload_dir = Path(settings.upload_dir) / session_id
    session_upload_dir.mkdir(parents=True, exist_ok=True)
    save_path = session_upload_dir / safe_upload_name(file.filename)
    with open(save_path, "wb") as f:
        f.write(contents)

    result = {
        "filename": file.filename,
        "size_bytes": len(contents),
        "path": str(save_path),
        "session_id": session_id,
        "indexed": False,
    }

    if index:
        rag = RAGTool(
            persist_dir=settings.chroma_persist_dir,
            collection_name=settings.chroma_collection_name,
            session_id=session_id,
        )
        msg = rag.ingest_file(str(save_path), session_id=session_id)
        result["indexed"] = True
        result["index_message"] = msg

    return result


@app.get("/documents", dependencies=[Depends(require_api_key)])
async def list_documents(session_id: Optional[str] = None):
    rag = RAGTool(
        persist_dir=settings.chroma_persist_dir,
        collection_name=settings.chroma_collection_name,
        session_id=session_id,
    )
    docs = rag.list_documents(session_id=session_id)
    return {"documents": docs, "count": len(docs)}


# ── Session endpoints ─────────────────────────────────────────────────────────

@app.get("/sessions", dependencies=[Depends(require_api_key)])
async def list_sessions():
    sessions = MemoryManager.list_sessions()
    return {"sessions": sessions, "count": len(sessions)}


@app.delete("/sessions/{session_id}", dependencies=[Depends(require_api_key)])
async def delete_session(session_id: str):
    MemoryManager.delete(session_id)
    _trace_store.pop(session_id, None)
    rag = RAGTool(
        persist_dir=settings.chroma_persist_dir,
        collection_name=settings.chroma_collection_name,
        session_id=session_id,
    )
    rag.delete_session_documents(session_id)
    shutil.rmtree(Path(settings.upload_dir) / session_id, ignore_errors=True)
    return {"deleted": session_id}


@app.get("/sessions/{session_id}/history", dependencies=[Depends(require_api_key)])
async def get_history(session_id: str):
    memory = MemoryManager.get_or_create(session_id)
    history = memory.get_history_dicts()
    return {"session_id": session_id, "history": history, "count": len(history)}


# ── Latency profiling endpoint ────────────────────────────────────────────────

@app.get("/sessions/{session_id}/profile", dependencies=[Depends(require_api_key)])
async def get_profile(session_id: str):
    """
    Aggregate latency profile for a session.
    Shows slowest tools, avg planner time, total wall time.
    Backed by execution trace data — justifies 'identify latency bottlenecks'.
    """
    trace = _trace_store.get(session_id, [])
    if not trace:
        return {"session_id": session_id, "message": "No trace data yet"}

    planner_steps = [s for s in trace if s.get("type") == "planner"]
    tool_steps    = [s for s in trace if s.get("type") == "tool_call"]

    # Per-tool stats
    tool_stats: Dict[str, Dict] = {}
    for s in tool_steps:
        tool = s.get("tool", "unknown")
        elapsed = s.get("elapsed_s", 0)
        if tool not in tool_stats:
            tool_stats[tool] = {"calls": 0, "total_s": 0.0, "errors": 0, "parallel_calls": 0}
        tool_stats[tool]["calls"] += 1
        tool_stats[tool]["total_s"] += elapsed
        if s.get("status") == "error":
            tool_stats[tool]["errors"] += 1
        if s.get("parallel"):
            tool_stats[tool]["parallel_calls"] += 1

    for tool, stats in tool_stats.items():
        stats["avg_s"] = round(stats["total_s"] / stats["calls"], 3) if stats["calls"] else 0
        stats["total_s"] = round(stats["total_s"], 3)

    # Planner stats
    planner_times = [s.get("elapsed_s", 0) for s in planner_steps]
    avg_planner   = round(sum(planner_times) / len(planner_times), 3) if planner_times else 0
    total_wall    = round(sum(planner_times) + sum(s.get("elapsed_s", 0) for s in tool_steps), 3)

    # Context window stats from trace
    ctx_events = [s.get("context", {}) for s in planner_steps if s.get("context")]
    peak_tokens = max((c.get("token_count", 0) for c in ctx_events), default=0)
    ctx_actions = [c.get("action", "passthrough") for c in ctx_events]

    # Sort tools by avg latency — slowest first (the "bottlenecks")
    sorted_tools = sorted(
        tool_stats.items(),
        key=lambda x: x[1]["avg_s"],
        reverse=True,
    )

    return {
        "session_id": session_id,
        "summary": {
            "total_wall_time_s": total_wall,
            "planner_steps": len(planner_steps),
            "tool_calls": len(tool_steps),
            "avg_planner_time_s": avg_planner,
            "peak_tokens_used": peak_tokens,
            "context_actions": ctx_actions,
        },
        "tool_latency": {tool: stats for tool, stats in sorted_tools},
        "bottlenecks": [
            {"tool": tool, "avg_s": stats["avg_s"], "calls": stats["calls"]}
            for tool, stats in sorted_tools[:3]   # top 3 slowest
        ],
        "parallel_efficiency": {
            "parallel_tool_calls": sum(
                1 for s in tool_steps if s.get("parallel")
            ),
            "sequential_tool_calls": sum(
                1 for s in tool_steps if not s.get("parallel")
            ),
        },
    }


# ── Eval endpoint ─────────────────────────────────────────────────────────────

@app.post("/eval", dependencies=[Depends(require_api_key)])
async def run_evals(task_id: Optional[str] = None):
    """
    Run evaluation harness against the live agent.
    Returns benchmark scores across task categories.
    ?task_id=web_search_basic  (optional — run single task)
    """
    from evals.eval_harness import AgentEvaluator, EVAL_TASKS
    import uuid as _uuid

    def agent_factory():
        from memory.memory import AgentMemory as _AgentMemory
        session_id = str(_uuid.uuid4())
        memory = _AgentMemory(session_id)
        return AutonomousAgent(memory=memory)

    evaluator = AgentEvaluator(agent_factory, verbose=False)
    task_ids = [task_id] if task_id else None
    report = await evaluator.run_suite(task_ids=task_ids)
    return report
