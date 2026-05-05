"""
RAG Tool — Vector search over indexed documents using ChromaDB.
Supports: ingest files, semantic search, list indexed docs.
"""
import json
import os
import re
from pathlib import Path
from typing import Optional, List, Dict, Any
from langchain.tools import BaseTool
from langchain_community.vectorstores import Chroma
from langchain_openai import OpenAIEmbeddings
from langchain.text_splitter import RecursiveCharacterTextSplitter
from pydantic import BaseModel, Field


def _has_openai_key() -> bool:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    return bool(key) and not key.startswith(("sk-your-", "your-", ""))


def _terms(text: str) -> set[str]:
    return {
        term for term in re.findall(r"[a-zA-Z0-9_]{3,}", text.lower())
        if term not in {"the", "and", "for", "with", "from", "that", "this", "you", "are"}
    }


class RAGSearchInput(BaseModel):
    query: str = Field(description="Semantic search query to find relevant documents")
    top_k: int = Field(default=4, description="Number of results to return")
    filter_source: Optional[str] = Field(default=None, description="Filter by filename")


class RAGTool(BaseTool):
    name: str = "document_search"
    description: str = (
        "Search through previously ingested documents using semantic similarity. "
        "Use when you need to find information from uploaded PDFs or files, including when "
        "the user asks to summarize an uploaded/current document without naming a file. "
        "Always try this before reading full files if documents have been indexed."
    )
    args_schema: type[BaseModel] = RAGSearchInput
    persist_dir: str = "./data/chroma"
    collection_name: str = "agent_memory"
    session_id: Optional[str] = None
    _vectorstore: Optional[Chroma] = None

    @property
    def _local_index_path(self) -> Path:
        return Path(self.persist_dir) / "local_document_index.json"

    def _load_local_index(self) -> List[Dict[str, Any]]:
        path = self._local_index_path
        if not path.exists():
            return []
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _save_local_index(self, entries: List[Dict[str, Any]]) -> None:
        path = self._local_index_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")

    def _scope_filter(self, filter_source: Optional[str] = None) -> Optional[dict]:
        filters = []
        if self.session_id:
            filters.append({"session_id": self.session_id})
        if filter_source:
            filters.append({"source": filter_source})

        if not filters:
            return None
        if len(filters) == 1:
            return filters[0]
        return {"$and": filters}

    def _get_store(self) -> Chroma:
        if not _has_openai_key():
            raise RuntimeError("Document semantic search requires OPENAI_API_KEY for embeddings.")

        if self._vectorstore is None:
            embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
            self._vectorstore = Chroma(
                collection_name=self.collection_name,
                embedding_function=embeddings,
                persist_directory=self.persist_dir,
            )
        return self._vectorstore

    def _run(self, query: str, top_k: int = 4, filter_source: Optional[str] = None) -> str:
        try:
            if not _has_openai_key():
                return self._run_local(query, top_k, filter_source)

            store = self._get_store()
            where = self._scope_filter(filter_source)
            docs = store.similarity_search_with_score(query, k=top_k, filter=where)

            if not docs:
                return "📭 No relevant documents found. Try ingesting files first."

            results = []
            for doc, score in docs:
                src = doc.metadata.get("source", "unknown")
                page = doc.metadata.get("page", "?")
                relevance = round((1 - score) * 100, 1)
                results.append(
                    f"📄 **{Path(src).name}** (page {page}) — {relevance}% relevant\n{doc.page_content[:600]}"
                )
            return "\n\n---\n\n".join(results)
        except Exception as e:
            return f"❌ Search error: {e}"

    def _run_local(self, query: str, top_k: int = 4, filter_source: Optional[str] = None) -> str:
        query_terms = _terms(query)
        entries = self._load_local_index()
        scoped_entries = []
        scored = []

        for entry in entries:
            if self.session_id and entry.get("session_id") != self.session_id:
                continue
            if filter_source and entry.get("source") != filter_source:
                continue
            scoped_entries.append(entry)

            content = entry.get("content", "")
            haystack = _terms(f"{entry.get('filename', '')} {content}")
            overlap = len(query_terms & haystack)
            if overlap:
                scored.append((overlap, entry))

        if not scored:
            generic_doc_terms = {
                "document", "documents", "file", "files", "uploaded", "upload",
                "pdf", "resume", "summarize", "summary", "this", "current"
            }
            if scoped_entries and (not query_terms or query_terms & generic_doc_terms):
                scoped_entries.sort(key=lambda entry: (entry.get("filename", ""), entry.get("chunk", 0)))
                limit = max(top_k, 8)
                results = []
                for entry in scoped_entries[:limit]:
                    results.append(
                        f"📄 **{entry.get('filename', 'unknown')}** (chunk {entry.get('chunk', '?')})\n"
                        f"{entry.get('content', '')[:900]}"
                    )
                return "\n\n---\n\n".join(results)

            return "📭 No relevant documents found in this chat. Try uploading or asking about the filename."

        scored.sort(key=lambda item: item[0], reverse=True)
        results = []
        for score, entry in scored[:top_k]:
            results.append(
                f"📄 **{entry.get('filename', 'unknown')}** (chunk {entry.get('chunk', '?')}) — keyword score {score}\n"
                f"{entry.get('content', '')[:900]}"
            )
        return "\n\n---\n\n".join(results)

    async def _arun(self, query: str, top_k: int = 4, filter_source: Optional[str] = None) -> str:
        return self._run(query, top_k, filter_source)

    def ingest_file(self, file_path: str, session_id: Optional[str] = None) -> str:
        """Ingest a file into the vector store."""
        from tools.file_tool import FileReaderTool

        path = Path(file_path)
        doc_session_id = session_id or self.session_id
        reader = FileReaderTool(upload_dir=str(path.parent))
        content = reader._run(file_path, max_chars=100_000)

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200,
            length_function=len,
        )
        chunks = splitter.create_documents(
            [content],
            metadatas=[{
                "source": str(path),
                "filename": path.name,
                "session_id": doc_session_id or "",
            }]
        )

        if not _has_openai_key():
            entries = self._load_local_index()
            entries = [
                entry for entry in entries
                if not (
                    entry.get("session_id") == (doc_session_id or "")
                    and entry.get("filename") == path.name
                )
            ]
            for idx, chunk in enumerate(chunks, start=1):
                entries.append({
                    "session_id": doc_session_id or "",
                    "source": str(path),
                    "filename": path.name,
                    "chunk": idx,
                    "content": chunk.page_content,
                })
            self._save_local_index(entries)
            return f"✅ Indexed {len(chunks)} chunks from {path.name} using local keyword search"

        store = self._get_store()
        store.add_documents(chunks)

        return f"✅ Indexed {len(chunks)} chunks from {path.name}"

    def list_documents(self, session_id: Optional[str] = None) -> List[str]:
        """Return list of indexed document sources."""
        if not _has_openai_key():
            doc_session_id = session_id or self.session_id
            entries = self._load_local_index()
            return sorted({
                entry.get("filename", "?")
                for entry in entries
                if not doc_session_id or entry.get("session_id") == doc_session_id
            })

        try:
            store = self._get_store()
            collection = store._collection
            doc_session_id = session_id or self.session_id
            where = {"session_id": doc_session_id} if doc_session_id else None
            results = collection.get(where=where, include=["metadatas"])
            sources = sorted({m.get("filename", "?") for m in results["metadatas"]})
            return sources
        except Exception:
            return []

    def delete_session_documents(self, session_id: Optional[str] = None) -> None:
        """Delete indexed chunks for a session."""
        doc_session_id = session_id or self.session_id
        if not doc_session_id:
            return
        if not _has_openai_key():
            entries = [
                entry for entry in self._load_local_index()
                if entry.get("session_id") != doc_session_id
            ]
            self._save_local_index(entries)
            return

        store = self._get_store()
        collection = store._collection
        results = collection.get(where={"session_id": doc_session_id})
        ids = results.get("ids", [])
        if ids:
            collection.delete(ids=ids)
