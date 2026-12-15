"""The agent loop, written by hand so every tool call is recorded for the evaluation."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import anthropic

from .synth import TODAY
from .tools import TOOL_DEFINITIONS, ToolError, Tools

PROMPTS = Path(__file__).resolve().parent / "prompts"
DEFAULT_MODEL = "claude-opus-5-5"
MAX_TURNS = 12


def system_prompt(name: str) -> str:
    """`agent` is the real prompt; `control` is a bare one, to see what the prompt itself adds."""
    text = (PROMPTS / f"{name}.md").read_text(encoding="utf-8").strip()
    return f"{text}\n\nToday is {TODAY.isoformat()}."


@dataclass
class ToolCall:
    name: str
    input: dict[str, Any]
    output: str
    is_error: bool
    seconds: float


@dataclass
class Trace:
    question: str
    model: str
    prompt: str
    answer: str = ""
    stop_reason: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    turns: int = 0
    input_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def run(
    question: str,
    tools: Tools,
    *,
    client: Any | None = None,
    model: str = DEFAULT_MODEL,
    prompt: str = "agent",
    effort: str | None = None,
) -> Trace:
    client = client or anthropic.Anthropic()
    trace = Trace(question=question, model=model, prompt=prompt)
    messages: list[dict[str, Any]] = [{"role": "user", "content": question}]
    params: dict[str, Any] = {
        "model": model,
        "max_tokens": 16000,
        "system": system_prompt(prompt),
        "tools": TOOL_DEFINITIONS,
        "cache_control": {"type": "ephemeral"},
    }
    if effort:
        params["output_config"] = {"effort": effort}

    for _ in range(MAX_TURNS):
        trace.turns += 1
        try:
            response = client.messages.create(messages=messages, **params)
        except anthropic.APIStatusError as exc:
            trace.error = f"API {exc.status_code}: {exc.message}"
            trace.stop_reason = "api_error"
            return trace
        except anthropic.APIConnectionError as exc:
            trace.error = f"connection: {exc}"
            trace.stop_reason = "api_error"
            return trace

        usage = response.usage
        trace.input_tokens += getattr(usage, "input_tokens", 0) or 0
        trace.cache_write_tokens += getattr(usage, "cache_creation_input_tokens", 0) or 0
        trace.cache_read_tokens += getattr(usage, "cache_read_input_tokens", 0) or 0
        trace.output_tokens += getattr(usage, "output_tokens", 0) or 0
        trace.stop_reason = response.stop_reason
        text = "\n".join(b.text for b in response.content if b.type == "text").strip()
        if text:
            trace.answer = text

        if response.stop_reason in ("end_turn", "refusal", "max_tokens", "stop_sequence"):
            return trace
        if response.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": response.content})
            continue

        messages.append({"role": "assistant", "content": response.content})
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            started = time.perf_counter()
            try:
                output, is_error = tools.call(block.name, dict(block.input)), False
            except ToolError as exc:
                output, is_error = str(exc), True
            except (KeyError, TypeError) as exc:
                output, is_error = f"Invalid arguments: {exc}", True
            trace.tool_calls.append(
                ToolCall(block.name, dict(block.input), output, is_error, round(time.perf_counter() - started, 3))
            )
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": output, "is_error": is_error})
        messages.append({"role": "user", "content": results})

    trace.stop_reason = "max_turns"
    return trace
