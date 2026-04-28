"""
RAG Tool — Vector search over indexed documents using ChromaDB.
Supports: ingest files, semantic search, list indexed docs.
"""
import os
from pathlib import Path
from typing import Optional, List
from langchain.tools import BaseTool
from langchain_community.vectorstores import Chroma
from langchain_openai import OpenAIEmbeddings
from langchain.text_splitter import RecursiveCharacterTextSplitter
from pydantic import BaseModel, Field


class RAGSearchInput(BaseModel):
    query: str = Field(description="Semantic search query to find relevant documents")
    top_k: int = Field(default=4, description="Number of results to return")
    filter_source: Optional[str] = Field(default=None, description="Filter by filename")


class RAGTool(BaseTool):
    name: str = "document_search"
    description: str = (
        "Search through previously ingested documents using semantic similarity. "
        "Use when you need to find information from uploaded PDFs or files. "
        "Always try this before reading full files if documents have been indexed."
    )
    args_schema: type[BaseModel] = RAGSearchInput
    persist_dir: str = "./data/chroma"
    collection_name: str = "agent_memory"
    _vectorstore: Optional[Chroma] = None

    def _get_store(self) -> Chroma:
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
            store = self._get_store()
            where = {"source": filter_source} if filter_source else None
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

    async def _arun(self, query: str, top_k: int = 4, filter_source: Optional[str] = None) -> str:
        return self._run(query, top_k, filter_source)

    def ingest_file(self, file_path: str) -> str:
        """Ingest a file into the vector store."""
        from tools.file_tool import FileReaderTool

        path = Path(file_path)
        reader = FileReaderTool()
        content = reader._run(file_path, max_chars=100_000)

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200,
            length_function=len,
        )
        chunks = splitter.create_documents(
            [content],
            metadatas=[{"source": str(path), "filename": path.name}]
        )

        store = self._get_store()
        store.add_documents(chunks)

        return f"✅ Indexed {len(chunks)} chunks from {path.name}"

    def list_documents(self) -> List[str]:
        """Return list of indexed document sources."""
        try:
            store = self._get_store()
            collection = store._collection
            results = collection.get(include=["metadatas"])
            sources = list({m.get("filename", "?") for m in results["metadatas"]})
            return sources
        except Exception:
            return []
