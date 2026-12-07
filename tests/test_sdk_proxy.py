"""Pure helpers of the subscription proxy (no CLI, no network, no starlette needed)."""
import json

import pytest

from bakeoff import sdk_proxy as sp


def test_api_equivalent_usd_uses_all_four_prices():
    usd = sp.api_equivalent_usd(inp=1_000_000, out=1_000_000, cache_read=1_000_000, cache_write=1_000_000)
    assert usd == pytest.approx(0.10 + 0.50 + 0.01 + 0.20)
    assert sp.api_equivalent_usd(0, 0) == 0


def test_child_env_strips_api_keys(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-pass")
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "1")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "/some/login")
    env = sp.child_env()
    assert not any(k.startswith("ANTHROPIC_") for k in env)
    assert "CLAUDE_CODE_USE_BEDROCK" not in env
    assert env["CLAUDE_CONFIG_DIR"] == "/some/login"


def test_render_single_user_message_is_verbatim():
    assert sp.render([{"role": "system", "content": "s"}, {"role": "user", "content": "hello"}]) == "hello"


def test_render_multi_turn_with_tool_calls():
    out = sp.render([
        {"role": "user", "content": [{"type": "text", "text": "find x"}]},
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "search", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "c1", "content": "x=1"},
    ])
    assert "<user>\nfind x\n</user>" in out
    assert "[called tool search with {}]" in out
    assert "<tool_result id=c1>\nx=1\n</tool_result>" in out
    assert out.endswith("write the next assistant turn only.")


def test_tool_schema_modes():
    tools = [{"name": "a", "schema": {"type": "object", "properties": {"q": {"type": "string"}}}}, {"name": "b",
                                                                                                    "schema": {}}]
    free = sp.tool_schema(tools)
    assert set(free["properties"]) == {"answer", "tool_calls"}
    anyof = sp.tool_schema(tools, "__any__")
    assert anyof["required"] == ["tool_calls"]
    assert anyof["properties"]["tool_calls"]["items"]["properties"]["name"]["enum"] == ["a", "b"]
    forced = sp.tool_schema(tools, "a")
    item = forced["properties"]["tool_calls"]["items"]["properties"]
    assert item["name"] == {"const": "a"} and item["arguments"] == tools[0]["schema"]


def test_strip_fences():
    assert sp.strip_fences('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert sp.strip_fences(' {"a": 1} ') == '{"a": 1}'


def test_cli_command_is_headless_and_toolless():
    cmd = sp.cli_command("sys", {"type": "object"})
    assert cmd[1] == "-p" and "--no-session-persistence" in cmd
    assert cmd[cmd.index("--tools") + 1] == ""
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == {"type": "object"}
    assert "--json-schema" not in sp.cli_command(None, None)


def test_usage_entry_prefers_cli_reported_cost_and_falls_back():
    reply = {"usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 100,
                       "cache_creation_input_tokens": 20}, "total_cost_usd": 0.5}
    e = sp.usage_entry("judge", "chat", 0.0, 1.234, False, reply, 0)
    assert e["usd_list"] == 0.5 and e["secs"] == 1.23 and e["cache_read"] == 100
    reply.pop("total_cost_usd")
    e = sp.usage_entry("judge", "chat", 0.0, 1.0, False, reply, 0)
    assert e["usd_list"] == pytest.approx(sp.api_equivalent_usd(10, 5, 100, 20), abs=1e-6)
    assert "prompt" not in json.dumps(e)


def test_summarize_totals_per_tag():
    lines = [json.dumps({"tag": "judge", "inp": 1, "out": 2, "usd_list": 0.1}),
             json.dumps({"tag": "judge", "inp": 3, "out": 4, "usd_list": 0.2, "error": True}), "",
             json.dumps({"tag": "honcho", "cache_read": 7})]
    tot = sp.summarize(lines)
    assert tot["judge"]["calls"] == 2 and tot["judge"]["errors"] == 1 and tot["judge"]["inp"] == 4
    assert tot["judge"]["usd_api_equivalent"] == pytest.approx(0.3)
    assert tot["honcho"]["cache_read"] == 7
