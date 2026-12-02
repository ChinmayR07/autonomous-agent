"""
Evaluation Harness — measures agent task completion quality.

Structure:
  EvalTask     — a single benchmark task with expected tool usage + answer criteria
  EvalResult   — scored outcome for one task run
  EvalSuite    — collection of tasks with aggregate scoring
  AgentEvaluator — runs suite against live agent, produces report

Run:
  python -m evals.eval_harness                    # run all tasks
  python -m evals.eval_harness --task web_search  # run one task
  python -m evals.eval_harness --output report.json

Scoring:
  Each task is scored 0–100 across four dimensions:
    tool_usage      (25pts) — did it use the expected tools?
    answer_quality  (25pts) — does output contain expected keywords?
    completion      (25pts) — did it produce a non-empty, non-error answer?
    efficiency      (25pts) — did it complete within expected iterations?
"""
from __future__ import annotations
import asyncio
import json
import time
import argparse
import sys
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from pathlib import Path


# ── Task definition ────────────────────────────────────────────────────────────

@dataclass
class EvalTask:
    id: str
    category: str                      # "web_search" | "rag" | "github" | "multi_step" | "code"
    prompt: str                        # what we ask the agent
    expected_tools: List[str]          # tools that SHOULD be used
    expected_keywords: List[str]       # words/phrases that should appear in answer
    max_iterations: int = 5            # fail if agent takes more than this
    timeout_s: int = 60                # fail if takes longer than this
    description: str = ""


@dataclass
class EvalResult:
    task_id: str
    category: str
    prompt: str
    passed: bool
    score: int                         # 0–100
    breakdown: Dict[str, int]          # dimension → points
    tools_used: List[str]
    iterations: int
    elapsed_s: float
    response_preview: str
    error: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


# ── Benchmark task suite ───────────────────────────────────────────────────────

EVAL_TASKS: List[EvalTask] = [

    # ── Web search tasks ──────────────────────────────────────────────────────
    EvalTask(
        id="web_search_basic",
        category="web_search",
        prompt="Search the web and tell me what Python version was released most recently.",
        expected_tools=["web_browser"],
        expected_keywords=["python", "3."],
        max_iterations=4,
        description="Basic web search — retrieves current factual info",
    ),
    EvalTask(
        id="web_search_comparison",
        category="web_search",
        prompt="Search for the key differences between LangChain and LlamaIndex for building RAG systems.",
        expected_tools=["web_browser"],
        expected_keywords=["langchain", "llamaindex", "rag"],
        max_iterations=5,
        description="Comparative web research — synthesises multiple sources",
    ),

    # ── GitHub tasks ──────────────────────────────────────────────────────────
    EvalTask(
        id="github_repo_stats",
        category="github",
        prompt="Find the GitHub repository for LangChain and tell me its star count and main programming language.",
        expected_tools=["github"],
        expected_keywords=["langchain", "star", "python"],
        max_iterations=3,
        description="GitHub API — repo lookup and stats extraction",
    ),
    EvalTask(
        id="github_search",
        category="github",
        prompt="Search GitHub for the top 3 most starred Python agent frameworks released in the last year.",
        expected_tools=["github"],
        expected_keywords=["star", "python", "agent"],
        max_iterations=4,
        description="GitHub search — ranking and filtering repos",
    ),

    # ── Code execution tasks ──────────────────────────────────────────────────
    EvalTask(
        id="code_math",
        category="code",
        prompt="Calculate the compound interest on $10,000 at 5% annual rate over 10 years, compounded monthly. Show the Python code.",
        expected_tools=["python_executor"],
        expected_keywords=["16", "$", "compound"],   # answer ~$16,470
        max_iterations=3,
        description="Python execution — numerical calculation with code",
    ),
    EvalTask(
        id="code_data_processing",
        category="code",
        prompt="Write and run Python code to generate the first 15 Fibonacci numbers and return them as a list.",
        expected_tools=["python_executor"],
        expected_keywords=["1", "2", "3", "5", "8", "13", "21"],
        max_iterations=3,
        description="Python execution — algorithmic code generation and execution",
    ),

    # ── Multi-step tasks ──────────────────────────────────────────────────────
    EvalTask(
        id="multi_step_research",
        category="multi_step",
        prompt=(
            "Do the following two things: "
            "1) Search GitHub for the langchain-ai/langgraph repo and get its star count. "
            "2) Search the web for what LangGraph is used for. "
            "Then give me a combined summary."
        ),
        expected_tools=["github", "web_browser"],
        expected_keywords=["langgraph", "star", "agent"],
        max_iterations=6,
        description="Multi-step — combines GitHub + web search in one run",
    ),
    EvalTask(
        id="multi_step_code_and_search",
        category="multi_step",
        prompt=(
            "Search the web for the current price of Bitcoin, "
            "then write Python code to calculate how much $500 would buy at that price."
        ),
        expected_tools=["web_browser", "python_executor"],
        expected_keywords=["bitcoin", "btc", "$", "0.00"],
        max_iterations=6,
        description="Multi-step — web lookup feeds into code execution",
    ),
]


# ── Scorer ─────────────────────────────────────────────────────────────────────

def score_result(
    task: EvalTask,
    response: str,
    tools_used: List[str],
    iterations: int,
    error: Optional[str],
) -> tuple[int, Dict[str, int]]:
    """
    Score a task result across four dimensions, each worth 25 points.
    Returns (total_score, breakdown_dict).
    """
    breakdown: Dict[str, int] = {}

    # 1. Completion — did it produce a real answer?
    if error:
        breakdown["completion"] = 0
    elif not response or len(response.strip()) < 20:
        breakdown["completion"] = 5
    elif response.strip().startswith("❌") or "error" in response.lower()[:50]:
        breakdown["completion"] = 10
    else:
        breakdown["completion"] = 25

    # 2. Tool usage — did it use the expected tools?
    if not task.expected_tools:
        breakdown["tool_usage"] = 25
    else:
        tools_lower = [t.lower() for t in tools_used]
        expected_lower = [t.lower() for t in task.expected_tools]
        hits = sum(1 for t in expected_lower if any(t in u for u in tools_lower))
        ratio = hits / len(task.expected_tools)
        breakdown["tool_usage"] = round(ratio * 25)

    # 3. Answer quality — do expected keywords appear in the response?
    if not task.expected_keywords:
        breakdown["answer_quality"] = 25
    else:
        resp_lower = response.lower()
        hits = sum(1 for kw in task.expected_keywords if kw.lower() in resp_lower)
        ratio = hits / len(task.expected_keywords)
        breakdown["answer_quality"] = round(ratio * 25)

    # 4. Efficiency — did it stay within expected iterations?
    if iterations == 0:
        breakdown["efficiency"] = 0
    elif iterations <= task.max_iterations:
        breakdown["efficiency"] = 25
    elif iterations <= task.max_iterations * 1.5:
        breakdown["efficiency"] = 15
    else:
        breakdown["efficiency"] = 5

    total = sum(breakdown.values())
    return total, breakdown


# ── Runner ─────────────────────────────────────────────────────────────────────

class AgentEvaluator:
    """
    Runs the benchmark suite against a live AutonomousAgent instance.
    Produces per-task EvalResult and aggregate report.
    """

    def __init__(self, agent_factory, verbose: bool = True):
        """
        agent_factory: callable() → AutonomousAgent
        (factory so each task gets a fresh agent with clean memory)
        """
        self.agent_factory = agent_factory
        self.verbose = verbose

    async def run_task(self, task: EvalTask) -> EvalResult:
        agent = self.agent_factory()
        t0 = time.time()
        response = ""
        tools_used: List[str] = []
        iterations = 0
        error = None

        try:
            result = await asyncio.wait_for(
                agent.run(task.prompt),
                timeout=task.timeout_s,
            )
            response   = result.get("response", "")
            tools_used = result.get("tools_used", [])
            iterations = result.get("iterations", 0)

        except asyncio.TimeoutError:
            error = f"Timeout after {task.timeout_s}s"
        except Exception as e:
            error = str(e)

        elapsed = round(time.time() - t0, 2)
        score, breakdown = score_result(task, response, tools_used, iterations, error)
        passed = score >= 60  # ≥60 is a pass

        result = EvalResult(
            task_id=task.id,
            category=task.category,
            prompt=task.prompt,
            passed=passed,
            score=score,
            breakdown=breakdown,
            tools_used=tools_used,
            iterations=iterations,
            elapsed_s=elapsed,
            response_preview=(response[:300] + "…") if len(response) > 300 else response,
            error=error,
        )

        if self.verbose:
            status = "✅ PASS" if passed else "❌ FAIL"
            print(f"  {status} [{task.id}] score={score}/100 "
                  f"tools={tools_used} iters={iterations} time={elapsed}s")
            if error:
                print(f"       Error: {error}")

        return result

    async def run_suite(
        self,
        task_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Run all tasks (or a subset) and return aggregate report."""
        tasks = EVAL_TASKS
        if task_ids:
            tasks = [t for t in EVAL_TASKS if t.id in task_ids or t.category in task_ids]

        if self.verbose:
            print(f"\n{'='*60}")
            print(f"  AutoAgent Evaluation Suite — {len(tasks)} tasks")
            print(f"  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
            print(f"{'='*60}\n")

        results: List[EvalResult] = []
        for task in tasks:
            if self.verbose:
                print(f"Running: {task.id} ({task.category})")
                print(f"  Prompt: {task.prompt[:80]}…")
            r = await self.run_task(task)
            results.append(r)
            if self.verbose:
                print()

        return self._build_report(results)

    def _build_report(self, results: List[EvalResult]) -> Dict[str, Any]:
        if not results:
            return {"error": "No results"}

        total    = len(results)
        passed   = sum(1 for r in results if r.passed)
        avg_score = round(sum(r.score for r in results) / total, 1)

        by_category: Dict[str, Dict] = {}
        for r in results:
            cat = r.category
            if cat not in by_category:
                by_category[cat] = {"tasks": 0, "passed": 0, "total_score": 0}
            by_category[cat]["tasks"] += 1
            by_category[cat]["passed"] += int(r.passed)
            by_category[cat]["total_score"] += r.score
        for cat, stats in by_category.items():
            stats["avg_score"] = round(stats["total_score"] / stats["tasks"], 1)
            stats["pass_rate"] = f"{round(stats['passed']/stats['tasks']*100)}%"

        report = {
            "summary": {
                "total_tasks": total,
                "passed": passed,
                "failed": total - passed,
                "pass_rate": f"{round(passed/total*100)}%",
                "avg_score": avg_score,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            "by_category": by_category,
            "tasks": [asdict(r) for r in results],
        }

        if self.verbose:
            print(f"{'='*60}")
            print(f"  RESULTS: {passed}/{total} passed ({report['summary']['pass_rate']})")
            print(f"  Avg score: {avg_score}/100")
            print(f"\n  By category:")
            for cat, stats in by_category.items():
                print(f"    {cat}: {stats['passed']}/{stats['tasks']} "
                      f"(avg {stats['avg_score']}/100)")
            print(f"{'='*60}\n")

        return report


# ── CLI entry point ────────────────────────────────────────────────────────────

async def _main():
    parser = argparse.ArgumentParser(description="AutoAgent Evaluation Harness")
    parser.add_argument("--task", help="Run specific task ID or category")
    parser.add_argument("--output", help="Save JSON report to file")
    parser.add_argument("--quiet", action="store_true", help="Suppress verbose output")
    args = parser.parse_args()

    # Import here to avoid circular imports when used as module
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

    from agent.agent import AutonomousAgent
    from memory.memory import AgentMemory
    import uuid

    def agent_factory():
        session_id = str(uuid.uuid4())
        memory = AgentMemory(session_id)
        return AutonomousAgent(memory=memory)

    evaluator = AgentEvaluator(agent_factory, verbose=not args.quiet)
    task_filter = [args.task] if args.task else None
    report = await evaluator.run_suite(task_ids=task_filter)

    if args.output:
        Path(args.output).write_text(json.dumps(report, indent=2))
        print(f"Report saved to {args.output}")
    else:
        print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    asyncio.run(_main())
