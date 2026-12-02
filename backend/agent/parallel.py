"""
Parallel Tool Executor — runs multiple tool calls concurrently using asyncio.gather.

When the LLM requests multiple tools in one step (e.g. web_browser + github),
this executes them in parallel instead of sequentially, cutting wall-clock time.

Also implements a lightweight SubAgent pattern:
  - ResearchSubAgent  → spun up for deep-dive tasks needing focused tool use
  - SummarySubAgent   → condenses large tool outputs before returning to planner
"""
from __future__ import annotations
import asyncio
import time
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone

from langchain_core.messages import ToolMessage, AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool


# ── Parallel tool execution ───────────────────────────────────────────────────

async def _run_single_tool(tool: BaseTool, tool_call: Dict[str, Any]) -> Dict[str, Any]:
    """Run one tool call and return a structured result dict."""
    t0 = time.time()
    tool_name = tool_call["name"]
    args = tool_call.get("args", {})

    try:
        # Prefer async execution, fall back to sync in thread pool
        if asyncio.iscoroutinefunction(tool._arun):
            output = await tool._arun(**args)
        else:
            loop = asyncio.get_event_loop()
            output = await loop.run_in_executor(None, lambda: tool._run(**args))
    except Exception as e:
        output = f"❌ Tool error: {e}"

    elapsed = round(time.time() - t0, 2)
    return {
        "tool_call_id": tool_call.get("id", tool_name),
        "tool_name": tool_name,
        "output": output,
        "elapsed_s": elapsed,
        "status": "error" if str(output).startswith("❌") else "success",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


async def execute_tools_parallel(
    tools: List[BaseTool],
    tool_calls: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Execute all requested tool calls in parallel via asyncio.gather.

    Returns list of result dicts in same order as tool_calls.
    Sequential fallback if only one tool call requested.
    """
    if not tool_calls:
        return []

    # Build tool lookup map
    tool_map = {t.name: t for t in tools}

    # Single tool — no parallel overhead needed
    if len(tool_calls) == 1:
        tc = tool_calls[0]
        tool = tool_map.get(tc["name"])
        if not tool:
            return [{"tool_call_id": tc.get("id", ""), "tool_name": tc["name"],
                     "output": f"❌ Unknown tool: {tc['name']}", "status": "error",
                     "elapsed_s": 0, "timestamp": datetime.now(timezone.utc).isoformat()}]
        return [await _run_single_tool(tool, tc)]

    # Multiple tools — run in parallel
    tasks = []
    for tc in tool_calls:
        tool = tool_map.get(tc["name"])
        if tool:
            tasks.append(_run_single_tool(tool, tc))
        else:
            async def _missing(name=tc["name"], tid=tc.get("id", "")):
                return {"tool_call_id": tid, "tool_name": name,
                        "output": f"❌ Unknown tool: {name}", "status": "error",
                        "elapsed_s": 0, "timestamp": datetime.now(timezone.utc).isoformat()}
            tasks.append(_missing())

    results = await asyncio.gather(*tasks, return_exceptions=False)
    return list(results)


def results_to_tool_messages(results: List[Dict[str, Any]]) -> List[ToolMessage]:
    """Convert parallel execution results back into LangChain ToolMessages."""
    return [
        ToolMessage(
            content=str(r["output"]),
            tool_call_id=r["tool_call_id"],
            name=r["tool_name"],
        )
        for r in results
    ]


# ── SubAgent pattern ──────────────────────────────────────────────────────────

class SubAgent:
    """
    Lightweight subagent — a focused LLM call with a specific role and tool subset.

    The main planner can delegate subtasks to subagents when:
      - A task requires deep focused research (ResearchSubAgent)
      - Tool output needs condensing before it hits the context window (SummarySubAgent)

    SubAgents run independently and return a single string result to the planner.
    """

    def __init__(self, llm, tools: List[BaseTool], role: str, max_steps: int = 3):
        self.llm = llm
        self.tools = tools
        self.tool_map = {t.name: t for t in tools}
        self.role = role
        self.max_steps = max_steps

    async def run(self, task: str) -> str:
        """
        Run the subagent on a focused task.
        Loops: LLM → tools → LLM until answer found or max_steps reached.
        """
        system = SystemMessage(content=f"""You are a specialized subagent with one job: {self.role}

Complete the task using available tools. Be concise — your output goes back to a main agent.
Task: {task}""")
        messages = [system, HumanMessage(content=task)]

        for step in range(self.max_steps):
            response = await asyncio.get_event_loop().run_in_executor(
                None, lambda m=messages: self.llm.invoke(m)
            )
            messages.append(response)

            # No tool calls — subagent has its answer
            if not (hasattr(response, "tool_calls") and response.tool_calls):
                content = response.content
                if isinstance(content, list):
                    content = " ".join(
                        b.get("text", "") for b in content if isinstance(b, dict)
                    )
                return content

            # Execute tool calls (parallel)
            results = await execute_tools_parallel(self.tools, response.tool_calls)
            tool_msgs = results_to_tool_messages(results)
            messages.extend(tool_msgs)

        # Max steps hit — return whatever the last message said
        last = messages[-1]
        if isinstance(last, ToolMessage):
            return f"[SubAgent reached max steps] Last tool output: {last.content[:500]}"
        content = getattr(last, "content", str(last))
        if isinstance(content, list):
            content = " ".join(b.get("text", "") for b in content if isinstance(b, dict))
        return content


class ResearchSubAgent(SubAgent):
    """
    Subagent specialised for deep web/GitHub research.
    Delegates to this when the planner needs to research a topic in depth
    without bloating the main conversation context.
    """
    def __init__(self, llm, tools: List[BaseTool]):
        research_tools = [t for t in tools if t.name in ("web_browser", "github", "document_search")]
        super().__init__(
            llm=llm,
            tools=research_tools,
            role="deep research specialist — search thoroughly and return a structured summary",
            max_steps=4,
        )


class SummarySubAgent(SubAgent):
    """
    Subagent that condenses large tool outputs.
    Prevents context window overflow on verbose tool responses.
    """
    def __init__(self, llm):
        super().__init__(
            llm=llm,
            tools=[],  # summary agent doesn't need tools
            role="summarizer — condense the provided content into key points under 500 words",
            max_steps=1,
        )

    async def summarize(self, content: str, focus: str = "") -> str:
        prompt = f"Summarize the following content concisely"
        if focus:
            prompt += f", focusing on: {focus}"
        prompt += f"\n\nContent:\n{content[:8000]}"
        return await self.run(prompt)
