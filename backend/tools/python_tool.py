"""
Python Execution Tool: runs model-written Python snippets in a restricted subprocess.

Threat model: the code comes from the LLM, and the LLM reads untrusted input
(web pages, uploaded files, GitHub content). Treat the code as hostile.

Layers of defense (each one is checked by tests/test_security.py):
  1. Static check: parse the code with `ast` and reject imports of modules that
     reach the OS, the network, or the interpreter internals, plus dangerous
     builtins like open/exec/eval/__import__. This catches aliasing tricks
     (`import os as o`) that a substring blocklist misses.
  2. Clean environment: the child process gets an empty environment, so API keys
     and other secrets in the server's env are never visible to the snippet.
  3. Isolated interpreter: `python -I` ignores PYTHON* env vars and user site-packages.
  4. Resource limits (POSIX): CPU time, memory, output file size, and process count.
  5. Throwaway working directory and a wall-clock timeout.

Honest limit: an in-process static check can be bypassed by a determined attacker.
For untrusted multi-user deployments, also run this tool inside a container with
no network (see README, "Security model").
"""
import ast
import os
import subprocess
import sys
import tempfile
from typing import Optional

from langchain.tools import BaseTool
from pydantic import BaseModel, Field

try:
    import resource  # POSIX only
except ImportError:  # pragma: no cover - Windows
    resource = None


# Modules that give access to the OS, filesystem, network, or interpreter internals.
BLOCKED_MODULES = {
    "os", "sys", "subprocess", "shutil", "pathlib", "glob", "tempfile", "io",
    "socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp",
    "ftplib", "smtplib", "telnetlib", "asyncio", "multiprocessing", "threading",
    "ctypes", "cffi", "importlib", "imp", "pkgutil", "runpy", "builtins",
    "inspect", "gc", "pickle", "marshal", "shelve", "dbm", "sqlite3",
    "signal", "pty", "fcntl", "resource", "mmap", "code", "codeop",
    "webbrowser", "platform", "getpass", "pwd", "grp", "posix", "nt",
}

# Builtins that let code escape the static check or touch the filesystem.
BLOCKED_CALLS = {
    "open", "exec", "eval", "compile", "__import__", "breakpoint",
    "input", "globals", "locals", "vars", "getattr", "setattr", "delattr",
}

# Attribute names commonly used to climb from any object to the interpreter.
BLOCKED_ATTRS = {
    "__globals__", "__builtins__", "__subclasses__", "__bases__", "__mro__",
    "__code__", "__closure__", "__getattribute__", "__dict__", "__class__",
    "__loader__", "__spec__", "f_globals", "f_locals", "f_back", "gi_frame",
}

MAX_TIMEOUT_S = 30
MAX_OUTPUT_CHARS = 10_000
MEMORY_LIMIT_BYTES = 512 * 1024 * 1024   # 512 MB
FILE_SIZE_LIMIT_BYTES = 10 * 1024 * 1024  # 10 MB


def check_code(code: str) -> Optional[str]:
    """Return a reason string if the code is not allowed, else None."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return f"Syntax error: {e.msg} (line {e.lineno})"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in BLOCKED_MODULES:
                    return f"import of '{alias.name}' is not allowed"
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if node.level or root in BLOCKED_MODULES:
                return f"import from '{node.module or '.'}' is not allowed"
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in BLOCKED_CALLS:
                return f"call to '{node.func.id}()' is not allowed"
        elif isinstance(node, ast.Name) and node.id in BLOCKED_CALLS | {"__builtins__"}:
            return f"use of '{node.id}' is not allowed"
        elif isinstance(node, ast.Attribute) and node.attr in BLOCKED_ATTRS:
            return f"access to '.{node.attr}' is not allowed"
    return None


def _limit_resources() -> None:  # pragma: no cover - runs in the child process
    """Applied in the child just before exec (POSIX only)."""
    if resource is None:
        return
    limits = [
        (resource.RLIMIT_CPU, (MAX_TIMEOUT_S, MAX_TIMEOUT_S)),
        (resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES)),
        (resource.RLIMIT_FSIZE, (FILE_SIZE_LIMIT_BYTES, FILE_SIZE_LIMIT_BYTES)),
        (resource.RLIMIT_NPROC, (64, 64)),
    ]
    for res, value in limits:
        try:
            resource.setrlimit(res, value)
        except (ValueError, OSError):
            pass  # some limits are unavailable on some platforms


class PythonExecInput(BaseModel):
    code: str = Field(description="Python code to execute")
    timeout: int = Field(default=15, description="Timeout in seconds (max 30)")


class PythonExecutorTool(BaseTool):
    name: str = "python_executor"
    description: str = (
        "Execute Python code snippets for calculations, data processing, "
        "string manipulation, math, and data analysis. Returns stdout. "
        "No file I/O, network access, or OS modules are available; "
        "pure-computation libraries like math, statistics, json, re, datetime are fine."
    )
    args_schema: type[BaseModel] = PythonExecInput

    def _run(self, code: str, timeout: int = 15) -> str:
        reason = check_code(code)
        if reason:
            return f"❌ Blocked: {reason} (sandbox policy)."

        timeout = max(1, min(timeout, MAX_TIMEOUT_S))

        with tempfile.TemporaryDirectory(prefix="agent_py_") as workdir:
            script = os.path.join(workdir, "snippet.py")
            with open(script, "w", encoding="utf-8") as f:
                f.write(code)

            try:
                result = subprocess.run(
                    [sys.executable, "-I", script],
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    cwd=workdir,
                    env={},  # no secrets, no PATH, nothing inherited
                    preexec_fn=_limit_resources if resource is not None else None,
                )
            except subprocess.TimeoutExpired:
                return f"❌ Timeout: execution exceeded {timeout}s"
            except Exception as e:
                return f"❌ Execution error: {e}"

        output = result.stdout.strip()[:MAX_OUTPUT_CHARS]
        errors = result.stderr.strip()[:MAX_OUTPUT_CHARS]

        if result.returncode != 0:
            return f"❌ Error (exit {result.returncode}):\n{errors}"
        if not output and errors:
            return f"⚠️ Warning:\n{errors}"
        return f"✅ Output:\n{output}" if output else "✅ Executed (no output)"

    async def _arun(self, code: str, timeout: int = 15) -> str:
        return self._run(code, timeout)
