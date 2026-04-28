"""
FastAPI Application — REST + WebSocket API for the autonomous agent.
"""
import uuid
import os
import asyncio
from pathlib import Path
from typing import Optional, List

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from config import settings
from agent.agent import AutonomousAgent
from memory.memory import MemoryManager
from tools.rag_tool import RAGTool

# ── App setup ─────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Autonomous AI Agent API",
    description="LangGraph-powered agent with browser, file, and RAG tools",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ensure data dirs exist
Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
Path(settings.chroma_persist_dir).mkdir(parents=True, exist_ok=True)


# ── Pydantic models ────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    response: str
    session_id: str
    tools_used: List[str]
    iterations: int


class SessionInfo(BaseModel):
    session_id: str
    message_count: int


# ── Helper ─────────────────────────────────────────────────────────────────────

def _get_agent(session_id: str) -> AutonomousAgent:
    memory = MemoryManager.get_or_create(
        session_id,
        persist_dir=settings.chroma_persist_dir,
    )
    return AutonomousAgent(memory=memory)


# ── Routes ─────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "llm_provider": settings.llm_provider,
        "model": settings.llm_model,
        "version": "1.0.0",
    }


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """Standard HTTP chat endpoint."""
    session_id = req.session_id or str(uuid.uuid4())
    agent = _get_agent(session_id)
    try:
        result = await agent.run(req.message)
        return ChatResponse(
            response=result["response"],
            session_id=session_id,
            tools_used=result["tools_used"],
            iterations=result["iterations"],
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.websocket("/ws/{session_id}")
async def websocket_chat(websocket: WebSocket, session_id: str):
    """
    WebSocket endpoint for streaming chat.
    Client sends: {"message": "..."}
    Server sends: {"type": "token"|"tool"|"done"|"error", "content": "..."}
    """
    await websocket.accept()
    agent = _get_agent(session_id)

    try:
        while True:
            data = await websocket.receive_json()
            user_msg = data.get("message", "")
            if not user_msg:
                continue

            await websocket.send_json({"type": "thinking", "content": "🤔 Planning..."})

            try:
                result = await agent.run(user_msg)

                # Send tool usage events
                for tool in result["tools_used"]:
                    await websocket.send_json({"type": "tool", "content": tool})

                # Send final response
                await websocket.send_json({
                    "type": "done",
                    "content": result["response"],
                    "tools_used": result["tools_used"],
                    "iterations": result["iterations"],
                })
            except Exception as e:
                await websocket.send_json({"type": "error", "content": str(e)})

    except WebSocketDisconnect:
        pass


@app.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    session_id: Optional[str] = None,
    index: bool = True,
):
    """Upload a file and optionally index it for RAG."""
    session_id = session_id or str(uuid.uuid4())
    save_path = Path(settings.upload_dir) / file.filename

    contents = await file.read()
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
        )
        msg = rag.ingest_file(str(save_path))
        result["indexed"] = True
        result["index_message"] = msg

    return result


@app.get("/documents")
async def list_documents():
    """List all indexed documents."""
    rag = RAGTool(
        persist_dir=settings.chroma_persist_dir,
        collection_name=settings.chroma_collection_name,
    )
    docs = rag.list_documents()
    return {"documents": docs, "count": len(docs)}


@app.get("/sessions")
async def list_sessions():
    sessions = MemoryManager.list_sessions()
    return {"sessions": sessions, "count": len(sessions)}


@app.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    MemoryManager.delete(session_id)
    return {"deleted": session_id}


@app.get("/sessions/{session_id}/history")
async def get_history(session_id: str):
    memory = MemoryManager.get_or_create(session_id)
    history = memory.get_history_dicts()
    return {"session_id": session_id, "history": history, "count": len(history)}
