"""A scripted stand-in for the Claude client, so the loop and the graders are tested offline."""

from __future__ import annotations

from types import SimpleNamespace


def text(t: str):
    return SimpleNamespace(type="text", text=t)


def tool_use(name: str, input: dict, id: str = "tu_1"):
    return SimpleNamespace(type="tool_use", name=name, input=input, id=id)


def response(*blocks, stop_reason: str = "end_turn"):
    return SimpleNamespace(content=list(blocks), stop_reason=stop_reason,
                           usage=SimpleNamespace(input_tokens=100, output_tokens=20,
                                                 cache_creation_input_tokens=3000, cache_read_input_tokens=0))


class ScriptedClient:
    """Returns the given responses in order and records every request."""

    def __init__(self, *responses):
        self._responses = list(responses)
        self.requests: list[dict] = []
        self.messages = self

    def create(self, **kwargs):
        self.requests.append(kwargs)
        return self._responses.pop(0)
