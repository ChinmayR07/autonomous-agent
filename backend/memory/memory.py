"""
Memory System — dual-layer memory:
  1. ConversationBufferWindowMemory  (short-term, last N turns)
  2. ChromaDB vector store           (long-term, semantic retrieval)
"""
from __future__ import annotations
import json
import os
import uuid
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional

from langchain.memory import ConversationBufferWindowMemory
from langchain_community.vectorstores import Chroma
from langchain_openai import OpenAIEmbeddings
from langchain.schema import BaseMessage, HumanMessage, AIMessage


def _has_openai_key() -> bool:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    return bool(key) and not key.startswith(("sk-your-", "your-"))


class AgentMemory:
    """
    Two-tier memory:
    - Short-term: sliding window of recent messages
    - Long-term: ChromaDB vector store for semantic recall
    """

    def __init__(
        self,
        session_id: str,
        persist_dir: str = "./data/chroma",
        window_size: int = 10,
    ):
        self.session_id = session_id
        self.persist_dir = persist_dir

        # Short-term
        self.short_term = ConversationBufferWindowMemory(
            k=window_size,
            return_messages=True,
            memory_key="chat_history",
        )

        # Long-term vector store
        self._long_term: Optional[Chroma] = None

    def _get_long_term(self) -> Chroma:
        if self._long_term is None:
            self._long_term = Chroma(
                collection_name=f"memory_{self.session_id}",
                embedding_function=OpenAIEmbeddings(model="text-embedding-3-small"),
                persist_directory=self.persist_dir,
            )
        return self._long_term

    def add_interaction(self, human: str, ai: str) -> None:
        """Store a full turn in both memory tiers."""
        self.short_term.save_context(
            {"input": human},
            {"output": ai}
        )
        if not _has_openai_key():
            return

        # Long-term: store as combined document
        doc_text = f"User: {human}\nAssistant: {ai}"
        self._get_long_term().add_texts(
            [doc_text],
            metadatas=[{
                "session": self.session_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "type": "interaction",
            }]
        )

    def get_history(self) -> List[BaseMessage]:
        """Return recent messages for context injection."""
        return self.short_term.chat_memory.messages

    def recall(self, query: str, top_k: int = 3) -> str:
        """Semantically search long-term memory."""
        if not _has_openai_key():
            return ""

        results = self._get_long_term().similarity_search(query, k=top_k)
        if not results:
            return ""
        snippets = [f"[Memory] {d.page_content[:300]}" for d in results]
        return "\n".join(snippets)

    def get_history_dicts(self) -> List[Dict[str, str]]:
        """Return history as list of {role, content} dicts."""
        messages = self.get_history()
        result = []
        for msg in messages:
            if isinstance(msg, HumanMessage):
                result.append({"role": "user", "content": msg.content})
            elif isinstance(msg, AIMessage):
                result.append({"role": "assistant", "content": msg.content})
        return result

    def clear(self) -> None:
        self.short_term.clear()


class MemoryManager:
    """Manages per-session AgentMemory instances."""
    _sessions: Dict[str, AgentMemory] = {}

    @classmethod
    def get_or_create(cls, session_id: str, **kwargs) -> AgentMemory:
        if session_id not in cls._sessions:
            cls._sessions[session_id] = AgentMemory(session_id, **kwargs)
        return cls._sessions[session_id]

    @classmethod
    def delete(cls, session_id: str) -> None:
        cls._sessions.pop(session_id, None)

    @classmethod
    def list_sessions(cls) -> List[str]:
        return list(cls._sessions.keys())
