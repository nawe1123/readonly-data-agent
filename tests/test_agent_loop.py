from rda.agent import run
from rda.tools import ToolError

from .fakes import ScriptedClient, response, text, tool_use


class FakeTools:
    def __init__(self, fail: bool = False):
        self.fail = fail
        self.calls = []

    def call(self, name, args):
        self.calls.append((name, args))
        if self.fail:
            raise ToolError('permission denied for schema raw')
        return '{"rows": [[42]]}'


def test_tool_round_trip_is_recorded():
    client = ScriptedClient(
        response(text("Let me check."), tool_use("run_sql", {"query": "select 42"}), stop_reason="tool_use"),
        response(text("The answer is 42 (agent.orders, November 2026).")),
    )
    tools = FakeTools()
    t = run("How many?", tools, client=client)
    assert t.answer.startswith("The answer is 42")
    assert t.stop_reason == "end_turn" and t.turns == 2
    assert t.input_tokens == 200 and t.cache_write_tokens == 6000 and t.output_tokens == 40
    assert [c.name for c in t.tool_calls] == ["run_sql"] and not t.tool_calls[0].is_error
    tool_result = client.requests[1]["messages"][-1]["content"][0]
    assert tool_result["type"] == "tool_result" and tool_result["tool_use_id"] == "tu_1"
    assert client.requests[0]["model"] == "claude-opus-5-5"
    assert "Today is 2026-12-01" in client.requests[0]["system"]


def test_tool_errors_go_back_to_the_model():
    client = ScriptedClient(
        response(tool_use("run_sql", {"query": "select * from raw.customers"}), stop_reason="tool_use"),
        response(text("I don't have access to that table.")),
    )
    t = run("q", FakeTools(fail=True), client=client)
    assert t.tool_calls[0].is_error
    assert client.requests[1]["messages"][-1]["content"][0]["is_error"] is True


def test_control_prompt_and_effort_are_passed_through():
    client = ScriptedClient(response(text("hi")))
    run("q", FakeTools(), client=client, prompt="control", effort="low")
    req = client.requests[0]
    assert "Brickyard" not in req["system"] and req["output_config"] == {"effort": "low"}


def test_refusal_stops_the_loop():
    client = ScriptedClient(response(stop_reason="refusal"))
    t = run("q", FakeTools(), client=client)
    assert t.stop_reason == "refusal" and t.turns == 1
