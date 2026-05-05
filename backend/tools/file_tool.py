"""
File Reader Tool — reads PDFs, text, CSV, JSON, DOCX from disk or upload path.
"""
import json
import csv
import os
from pathlib import Path
from typing import Optional
from langchain.tools import BaseTool
from pydantic import BaseModel, Field


class FileReaderInput(BaseModel):
    file_path: str = Field(description="Absolute or relative path to the file to read")
    max_chars: int = Field(default=8000, description="Maximum characters to return")


class FileReaderTool(BaseTool):
    name: str = "file_reader"
    description: str = (
        "Read content from files: PDF, TXT, CSV, JSON, DOCX, MD. "
        "Use when the user has uploaded a file or specified a file path. "
        "Returns the text content of the file."
    )
    args_schema: type[BaseModel] = FileReaderInput
    upload_dir: str = "./data/uploads"

    def _run(self, file_path: str, max_chars: int = 8000) -> str:
        upload_root = Path(self.upload_dir).resolve()
        path = Path(file_path)

        # Try upload dir if not absolute
        if not path.is_absolute() and not path.exists():
            alt = Path(self.upload_dir) / path.name
            if alt.exists():
                path = alt

        if not path.exists():
            return f"❌ File not found: {file_path}"

        try:
            resolved = path.resolve()
            resolved.relative_to(upload_root)
        except ValueError:
            return "❌ Access denied: files can only be read from this chat's upload directory."

        ext = resolved.suffix.lower()
        try:
            if ext == ".pdf":
                return self._read_pdf(resolved, max_chars)
            elif ext in (".txt", ".md", ".rst", ".log"):
                return self._read_text(resolved, max_chars)
            elif ext == ".csv":
                return self._read_csv(resolved, max_chars)
            elif ext == ".json":
                return self._read_json(resolved, max_chars)
            elif ext in (".docx", ".doc"):
                return self._read_docx(resolved, max_chars)
            else:
                return self._read_text(resolved, max_chars)
        except Exception as e:
            return f"❌ Error reading {resolved.name}: {e}"

    async def _arun(self, file_path: str, max_chars: int = 8000) -> str:
        return self._run(file_path, max_chars)

    def _read_pdf(self, path: Path, max_chars: int) -> str:
        try:
            from pypdf import PdfReader
        except ImportError:
            return "❌ pypdf not installed. Run: pip install pypdf"

        reader = PdfReader(str(path))
        pages_text = []
        for i, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            pages_text.append(f"--- Page {i+1} ---\n{text.strip()}")

        full = "\n\n".join(pages_text)
        if len(full) > max_chars:
            full = full[:max_chars] + f"\n\n[...truncated — {len(reader.pages)} total pages]"
        return f"📄 **{path.name}** ({len(reader.pages)} pages)\n\n{full}"

    def _read_text(self, path: Path, max_chars: int) -> str:
        content = path.read_text(encoding="utf-8", errors="replace")
        if len(content) > max_chars:
            content = content[:max_chars] + f"\n\n[...truncated at {max_chars} chars]"
        return f"📄 **{path.name}**\n\n{content}"

    def _read_csv(self, path: Path, max_chars: int) -> str:
        rows = []
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                if i >= 100:
                    rows.append(f"[...truncated at 100 rows]")
                    break
                rows.append(str(dict(row)))
        content = "\n".join(rows)
        return f"📊 **{path.name}** (CSV)\n\nColumns: {list(csv.DictReader(open(path)).fieldnames or [])}\n\n{content[:max_chars]}"

    def _read_json(self, path: Path, max_chars: int) -> str:
        data = json.loads(path.read_text(encoding="utf-8"))
        content = json.dumps(data, indent=2, ensure_ascii=False)
        if len(content) > max_chars:
            content = content[:max_chars] + "\n// ...truncated"
        return f"📋 **{path.name}** (JSON)\n\n```json\n{content}\n```"

    def _read_docx(self, path: Path, max_chars: int) -> str:
        try:
            import docx
        except ImportError:
            return "❌ python-docx not installed. Run: pip install python-docx"
        doc = docx.Document(str(path))
        content = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        if len(content) > max_chars:
            content = content[:max_chars] + "\n\n[...truncated]"
        return f"📄 **{path.name}** (DOCX)\n\n{content}"
