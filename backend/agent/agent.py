"""
LangGraph Agent — the autonomous planner + executor.

Graph structure:
  START → planner → tool_router → [tools] → response_generator → END
                          ↑__________________________|  (loop if needed)
"""
from __future__ import annotations
import json
from typing import TypedDict, Annotated, List, Any, Optional, Dict
from datetime import datetime

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, ToolMessage, SystemMessage
from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI
from langchain_core.tools import BaseTool
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode

from config import settings
from tools.browser_tool import WebBrowserTool
from tools.file_tool import FileReaderTool
from tools.python_tool import PythonExecutorTool
from tools.rag_tool import RAGTool
from memory.memory import AgentMemory


# ── State definition ──────────────────────────────────────────────────────────

class AgentState(TypedDict):
    messages: List[BaseMessage]
    session_id: str
    iteration: int
    tool_calls_made: List[str]
    final_answer: Optional[str]


# ── LLM factory ───────────────────────────────────────────────────────────────

def _build_llm(tools: List[BaseTool]):
    if settings.llm_provider == "anthropic":
        llm = ChatAnthropic(
            model=settings.llm_model,
            anthropic_api_key=settings.anthropic_api_key,
            max_tokens=settings.max_tokens,
        )
    else:
        llm = ChatOpenAI(
            model=settings.llm_model,
            openai_api_key=settings.openai_api_key,
            max_tokens=settings.max_tokens,
        )
    return llm.bind_tools(tools)


# ── System prompt ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are an autonomous AI agent with access to powerful tools.

## Your Capabilities
- **web_browser**: Browse websites, search Google, extract page content
- **file_reader**: Read PDFs, text files, CSVs, JSON, DOCX
- **document_search**: Semantic search over indexed documents (RAG)
- **python_executor**: Run Python code for calculations and data processing

## Rules
1. **Think step-by-step** before acting. Break complex tasks into subtasks.
2. **Use tools proactively** — don't just guess when you can look things up.
3. **Cite sources** — include URLs or filenames when referencing information.
4. **Be thorough** — for multi-part questions, address every part.
5. **Format nicely** — use markdown for structured responses.
6. **Handle errors** — if a tool fails, try an alternative approach.

## Current date/time: {datetime}
"""


# ── Agent class ───────────────────────────────────────────────────────────────

class AutonomousAgent:
    def __init__(self, memory: AgentMemory):
        self.memory = memory
        self.rag_tool = RAGTool(
            persist_dir=settings.chroma_persist_dir,
            collection_name=settings.chroma_collection_name,
        )
        self.tools: List[BaseTool] = [
            WebBrowserTool(),
            FileReaderTool(upload_dir=settings.upload_dir),
            PythonExecutorTool(),
            self.rag_tool,
        ]
        self.llm = _build_llm(self.tools)
        self.graph = self._build_graph()

    def _build_graph(self) -> Any:
        tool_node = ToolNode(self.tools)

        def planner(state: AgentState) -> AgentState:
            """LLM decides what to do next."""
            system = SystemMessage(content=SYSTEM_PROMPT.format(
                datetime=datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
            ))
            messages = [system] + state["messages"]
            response = self.llm.invoke(messages)
            return {
                **state,
                "messages": state["messages"] + [response],
                "iteration": state["iteration"] + 1,
            }

        def should_continue(state: AgentState) -> str:
            """Route: use tools, or end?"""
            last = state["messages"][-1]
            if state["iteration"] >= settings.max_iterations:
                return "end"
            if hasattr(last, "tool_calls") and last.tool_calls:
                return "tools"
            return "end"

        def after_tools(state: AgentState) -> str:
            """Always go back to planner after tools."""
            return "planner"

        builder = StateGraph(AgentState)
        builder.add_node("planner", planner)
        builder.add_node("tools", tool_node)
        builder.set_entry_point("planner")
        builder.add_conditional_edges("planner", should_continue, {
            "tools": "tools",
            "end": END,
        })
        builder.add_edge("tools", "planner")

        return builder.compile()

    async def run(self, user_message: str) -> Dict[str, Any]:
        """Run the agent on a user message and return response + metadata."""
        # Build initial state with history
        history = self.memory.get_history()
        messages = history + [HumanMessage(content=user_message)]

        initial_state: AgentState = {
            "messages": messages,
            "session_id": self.memory.session_id,
            "iteration": 0,
            "tool_calls_made": [],
            "final_answer": None,
        }

        result = await self.graph.ainvoke(initial_state)

        # Extract final answer
        final_msg = result["messages"][-1]
        final_text = final_msg.content if hasattr(final_msg, "content") else str(final_msg)

        # Collect tool usage
        tools_used = []
        for msg in result["messages"]:
            if hasattr(msg, "tool_calls") and msg.tool_calls:
                tools_used.extend([tc["name"] for tc in msg.tool_calls])

        # Persist to memory
        self.memory.add_interaction(user_message, final_text)

        return {
            "response": final_text,
            "tools_used": list(set(tools_used)),
            "iterations": result["iteration"],
            "session_id": self.memory.session_id,
        }
