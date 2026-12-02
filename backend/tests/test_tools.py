"""
Basic tests for agent tools.
Run: pytest tests/ -v
"""
import pytest
import asyncio
from unittest.mock import patch, MagicMock
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


# ── File Reader ───────────────────────────────────────────────────────────────

def test_file_reader_missing():
    from tools.file_tool import FileReaderTool
    tool = FileReaderTool()
    result = tool._run("/nonexistent/file.pdf")
    assert "not found" in result.lower() or "❌" in result


def test_file_reader_text(tmp_path):
    from tools.file_tool import FileReaderTool
    p = tmp_path / "hello.txt"
    p.write_text("Hello, world!")
    tool = FileReaderTool(upload_dir=str(tmp_path))
    result = tool._run(str(p))
    assert "Hello, world!" in result


def test_file_reader_json(tmp_path):
    from tools.file_tool import FileReaderTool
    import json
    p = tmp_path / "data.json"
    p.write_text(json.dumps({"key": "value", "items": [1, 2, 3]}))
    tool = FileReaderTool(upload_dir=str(tmp_path))
    result = tool._run(str(p))
    assert "key" in result


def test_file_reader_csv(tmp_path):
    from tools.file_tool import FileReaderTool
    p = tmp_path / "data.csv"
    p.write_text("name,age\nAlice,30\nBob,25\n")
    tool = FileReaderTool(upload_dir=str(tmp_path))
    result = tool._run(str(p))
    assert "Alice" in result or "name" in result


# ── Python Executor ───────────────────────────────────────────────────────────

def test_python_basic():
    from tools.python_tool import PythonExecutorTool
    tool = PythonExecutorTool()
    result = tool._run("print(2 + 2)")
    assert "4" in result


def test_python_blocked():
    from tools.python_tool import PythonExecutorTool
    tool = PythonExecutorTool()
    result = tool._run("import os; os.system('ls')")
    assert "Blocked" in result or "❌" in result


def test_python_timeout():
    from tools.python_tool import PythonExecutorTool
    tool = PythonExecutorTool()
    result = tool._run("while True: pass", timeout=2)
    assert "Timeout" in result or "❌" in result


def test_python_error():
    from tools.python_tool import PythonExecutorTool
    tool = PythonExecutorTool()
    result = tool._run("raise ValueError('test error')")
    assert "❌" in result or "Error" in result


# ── Config ────────────────────────────────────────────────────────────────────

def test_settings_load():
    from config import settings
    assert settings.max_iterations > 0
    assert settings.api_port == 8000


# ── FastAPI health ────────────────────────────────────────────────────────────

def test_health_endpoint():
    from fastapi.testclient import TestClient
    from main import app
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert "status" in data
    assert data["status"] == "ok"
