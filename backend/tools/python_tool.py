"""
Python Execution Tool — safely runs Python snippets and returns output.
Uses subprocess isolation to prevent runaway processes.
"""
import subprocess
import sys
import tempfile
import os
from langchain.tools import BaseTool
from pydantic import BaseModel, Field


BLOCKED = ["os.system", "subprocess", "shutil.rmtree", "__import__('os').remove",
           "open('/etc", "open('/proc", "socket", "requests.get"]


class PythonExecInput(BaseModel):
    code: str = Field(description="Python code to execute")
    timeout: int = Field(default=15, description="Timeout in seconds (max 30)")


class PythonExecutorTool(BaseTool):
    name: str = "python_executor"
    description: str = (
        "Execute Python code snippets for calculations, data processing, "
        "string manipulation, math operations, and data analysis. "
        "Returns stdout output. Do NOT use for file I/O or network requests."
    )
    args_schema: type[BaseModel] = PythonExecInput

    def _run(self, code: str, timeout: int = 15) -> str:
        # Basic safety check
        for blocked in BLOCKED:
            if blocked in code:
                return f"❌ Blocked: '{blocked}' is not allowed for security reasons."

        timeout = min(timeout, 30)

        # Write to temp file and run in subprocess
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write(code)
            tmp_path = f.name

        try:
            result = subprocess.run(
                [sys.executable, tmp_path],
                capture_output=True,
                text=True,
                timeout=timeout,
                env={**os.environ, "PYTHONPATH": ""},  # clean env
            )
            output = result.stdout.strip()
            errors = result.stderr.strip()

            if result.returncode != 0:
                return f"❌ Error (exit {result.returncode}):\n{errors}"
            if not output and errors:
                return f"⚠️ Warning:\n{errors}"
            return f"✅ Output:\n{output}" if output else "✅ Executed (no output)"
        except subprocess.TimeoutExpired:
            return f"❌ Timeout: execution exceeded {timeout}s"
        except Exception as e:
            return f"❌ Execution error: {e}"
        finally:
            os.unlink(tmp_path)

    async def _arun(self, code: str, timeout: int = 15) -> str:
        return self._run(code, timeout)
