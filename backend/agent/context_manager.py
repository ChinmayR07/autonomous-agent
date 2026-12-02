"""
Context Window Manager — keeps agent history within LLM token limits.

Strategy (applied before every LLM call):
  1. Count tokens in current message history using tiktoken
  2. If under 70% of limit → pass through unchanged
  3. If 70–90% of limit   → summarize oldest half of history
  4. If over 90% of limit  → hard truncate to most recent N messages

This prevents silent context overflow which causes:
  - Lost task state mid-run
  - Truncated tool outputs
  - Higher latency + cost from bloated prompts
"""
from __future__ import annotations
import logging
from typing import List, Tuple, Optional

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage

logger = logging.getLogger(__name__)

# Token limits per model family (conservative — actual limits are higher)
MODEL_TOKEN_LIMITS = {
    "claude":  180_000,   # claude-opus-4-5, sonnet etc
    "gpt-4o":   120_000,
    "gpt-4":     30_000,
    "gpt-3.5":   14_000,
    "default":   30_000,
}

SUMMARIZE_AT   = 0.70   # start summarizing at 70% of limit
HARD_TRUNCATE  = 0.90   # hard cut at 90%
MIN_KEEP_TURNS = 4      # always keep at least this many recent turns


def _get_token_limit(model_name: str) -> int:
    model_lower = model_name.lower()
    for key, limit in MODEL_TOKEN_LIMITS.items():
        if key in model_lower:
            return limit
    return MODEL_TOKEN_LIMITS["default"]


def _count_tokens(messages: List[BaseMessage], model: str = "gpt-4o") -> int:
    """
    Estimate token count using tiktoken.
    Falls back to character-based estimate if tiktoken unavailable.
    """
    try:
        import tiktoken
        try:
            enc = tiktoken.encoding_for_model(model)
        except KeyError:
            enc = tiktoken.get_encoding("cl100k_base")  # default for claude/gpt-4

        total = 0
        for msg in messages:
            content = msg.content
            if isinstance(content, list):
                content = " ".join(
                    b.get("text", "") for b in content if isinstance(b, dict)
                )
            total += len(enc.encode(str(content))) + 4  # 4 overhead per message
        return total

    except Exception:
        # tiktoken missing, or its encoding file can't be downloaded (offline,
        # firewalled CI). Never let token counting take the agent down.
        # Rough estimate: 1 token ≈ 4 chars.
        total = sum(len(str(m.content)) for m in messages)
        return total // 4


def _extract_text(msg: BaseMessage) -> str:
    content = msg.content
    if isinstance(content, list):
        return " ".join(b.get("text", "") for b in content if isinstance(b, dict))
    return str(content)


def _summarize_messages_sync(messages: List[BaseMessage], llm) -> str:
    """
    Call LLM synchronously to summarize a block of messages.
    Returns a single summary string.
    """
    if not messages:
        return ""

    transcript = []
    for msg in messages:
        role = "User" if isinstance(msg, HumanMessage) else "Assistant"
        transcript.append(f"{role}: {_extract_text(msg)[:600]}")

    prompt = (
        "Summarize the following conversation excerpt concisely (under 300 words). "
        "Preserve: key facts found, decisions made, tasks completed, and any data "
        "the agent will need to continue the task.\n\n"
        + "\n".join(transcript)
    )

    try:
        response = llm.invoke([HumanMessage(content=prompt)])
        content = response.content
        if isinstance(content, list):
            content = " ".join(b.get("text", "") for b in content if isinstance(b, dict))
        return f"[Summary of earlier conversation]\n{content}"
    except Exception as e:
        logger.warning(f"Summarization failed: {e}, falling back to truncation")
        return ""


class ContextWindowManager:
    """
    Manages conversation history to stay within model token limits.

    Usage:
        cwm = ContextWindowManager(model_name="claude-opus-4-5")
        safe_history = cwm.fit(history, llm)
    """

    def __init__(self, model_name: str = "claude-opus-4-5"):
        self.model_name = model_name
        self.token_limit = _get_token_limit(model_name)
        self.summarize_threshold = int(self.token_limit * SUMMARIZE_AT)
        self.truncate_threshold  = int(self.token_limit * HARD_TRUNCATE)

    def count(self, messages: List[BaseMessage]) -> int:
        return _count_tokens(messages, self.model_name)

    def fits(self, messages: List[BaseMessage]) -> bool:
        return self.count(messages) < self.summarize_threshold

    def fit(
        self,
        messages: List[BaseMessage],
        llm=None,
    ) -> Tuple[List[BaseMessage], dict]:
        """
        Returns (safe_messages, stats_dict).

        stats_dict contains:
          token_count   — tokens in returned messages
          action        — "passthrough" | "summarized" | "truncated"
          original_msgs — original message count
          final_msgs    — returned message count
        """
        token_count = self.count(messages)
        stats = {
            "token_count": token_count,
            "token_limit": self.token_limit,
            "pct_used": round(token_count / self.token_limit * 100, 1),
            "original_msgs": len(messages),
            "action": "passthrough",
        }

        # ── Under threshold → pass through ────────────────────────────────────
        if token_count < self.summarize_threshold:
            stats["final_msgs"] = len(messages)
            return messages, stats

        logger.info(
            f"Context window at {stats['pct_used']}% "
            f"({token_count}/{self.token_limit} tokens) — managing history"
        )

        # ── Over hard truncation threshold → cut immediately ──────────────────
        if token_count >= self.truncate_threshold or llm is None:
            safe = self._hard_truncate(messages)
            stats["action"] = "truncated"
            stats["final_msgs"] = len(safe)
            stats["token_count"] = self.count(safe)
            logger.warning(f"Hard truncated history: {len(messages)} → {len(safe)} messages")
            return safe, stats

        # ── Between thresholds → summarize oldest half ────────────────────────
        safe = self._summarize_and_compress(messages, llm)
        stats["action"] = "summarized"
        stats["final_msgs"] = len(safe)
        stats["token_count"] = self.count(safe)
        logger.info(f"Summarized history: {len(messages)} → {len(safe)} messages")
        return safe, stats

    def _hard_truncate(self, messages: List[BaseMessage]) -> List[BaseMessage]:
        """Keep only the most recent messages that fit under 70% of limit."""
        kept = []
        token_budget = self.summarize_threshold

        # Walk backwards — keep most recent first
        for msg in reversed(messages):
            msg_tokens = self.count([msg])
            if msg_tokens > token_budget and len(kept) >= MIN_KEEP_TURNS * 2:
                break
            kept.insert(0, msg)
            token_budget -= msg_tokens

        return kept

    def _summarize_and_compress(
        self,
        messages: List[BaseMessage],
        llm,
    ) -> List[BaseMessage]:
        """
        Split history in half. Summarize the older half into one summary message.
        Keep the newer half intact so the agent has full recent context.
        """
        if len(messages) <= MIN_KEEP_TURNS * 2:
            return messages

        split = len(messages) // 2
        old_msgs   = messages[:split]
        recent_msgs = messages[split:]

        summary_text = _summarize_messages_sync(old_msgs, llm)

        if not summary_text:
            # Summarization failed — fall back to truncation
            return self._hard_truncate(messages)

        summary_msg = SystemMessage(content=summary_text)
        return [summary_msg] + recent_msgs


# ── Module-level convenience ──────────────────────────────────────────────────

def make_context_manager(model_name: str) -> ContextWindowManager:
    return ContextWindowManager(model_name=model_name)
