"""Model interface.

The agent talks to a ``Model``; it never imports an SDK directly. That keeps the
loop testable with ``ScriptedModel`` (deterministic, offline) and lets the
real ``AnthropicModel`` be swapped for another provider without touching the
loop.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

DEFAULT_MODEL = os.environ.get("CI_FIX_MODEL", "claude-sonnet-5-5")


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class ModelTurn:
    text: str
    tool_calls: list[ToolCall]
    # Content to append to the conversation as the assistant turn. For the real
    # API this is the response content unchanged (thinking blocks included).
    assistant_content: list[Any]
    stop_reason: str = "end_turn"


class Model(Protocol):
    name: str

    def respond(self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ModelTurn: ...


class ModelError(RuntimeError):
    pass


class AnthropicModel:
    """Claude through the official ``anthropic`` SDK, manual tool-use loop.

    Tool choice is left on ``auto``: the system prompt says which tool to call.
    Server-side refusal fallback is on by default; a refusal that still comes
    back is surfaced as a turn with no tool calls, which the agent treats as
    giving up.
    """

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        max_tokens: int = 16000,
        effort: str = "medium",
        server_fallbacks: bool = True,
        client: Any = None,
    ):
        if client is None:
            import anthropic  # imported lazily so tests never need it

            client = anthropic.Anthropic()
        self.client = client
        self.name = model
        self.max_tokens = max_tokens
        self.effort = effort
        self.server_fallbacks = server_fallbacks

    def respond(self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ModelTurn:
        kwargs: dict[str, Any] = dict(
            model=self.name,
            max_tokens=self.max_tokens,
            system=system,
            tools=tools,
            messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
        )
        if self.server_fallbacks:
            response = self.client.beta.messages.create(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
            )
        else:
            response = self.client.messages.create(**kwargs)

        text_parts: list[str] = []
        calls: list[ToolCall] = []
        for block in response.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                calls.append(ToolCall(block.id, block.name, dict(block.input)))
        stop = response.stop_reason or "end_turn"
        if stop in ("refusal", "max_tokens"):
            calls = []  # never run tools from a truncated or refused turn
            text_parts.append(f"[model stopped: {stop}]")
        return ModelTurn("\n".join(text_parts), calls, list(response.content), stop)


@dataclass
class ScriptedModel:
    """Replays a fixed list of turns, ignoring what it is told.

    Used in tests and in the offline benchmark. Each scripted turn looks like::

        {"text": "...", "tool_calls": [{"name": "propose_patch",
                                         "input": {"patch_file": "patches/fix.diff", ...}}]}

    ``patch_file`` is resolved relative to ``base_dir`` and replaced with the
    diff text under the ``diff`` key, so diffs can live in real .diff files.
    Every request the agent sends is recorded in ``received`` so tests can
    assert on exactly what the model would have seen (for example, that no
    secret reached it).
    """

    turns: list[dict[str, Any]]
    base_dir: Path | None = None
    name: str = "scripted"
    received: list[dict[str, Any]] = field(default_factory=list)
    _cursor: int = 0

    @classmethod
    def from_file(cls, path: Path) -> ScriptedModel:
        data = json.loads(path.read_text())
        return cls(turns=data["turns"], base_dir=path.parent)

    def respond(self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ModelTurn:
        self.received.append({"system": system, "messages": json.loads(json.dumps(messages, default=str))})
        if self._cursor >= len(self.turns):
            text = "I have no further ideas for a safe fix."
            return ModelTurn(text, [], [{"type": "text", "text": text}])
        turn = self.turns[self._cursor]
        self._cursor += 1
        calls: list[ToolCall] = []
        content: list[dict[str, Any]] = []
        text = turn.get("text", "")
        if text:
            content.append({"type": "text", "text": text})
        for i, raw in enumerate(turn.get("tool_calls", [])):
            data = dict(raw.get("input", {}))
            if "patch_file" in data:
                if self.base_dir is None:
                    raise ModelError("patch_file used without base_dir")
                data["diff"] = (self.base_dir / data.pop("patch_file")).read_text()
            call = ToolCall(f"toolu_{self._cursor:02d}_{i}", raw["name"], data)
            calls.append(call)
            content.append({"type": "tool_use", "id": call.id, "name": call.name, "input": call.input})
        return ModelTurn(text, calls, content, "tool_use" if calls else "end_turn")

    def transcript_text(self) -> str:
        return json.dumps(self.received)
