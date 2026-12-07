"""Local OpenAI- and Anthropic-compatible endpoint that answers through a Claude subscription.

This is how the published bake-off ran every LLM call (ingest, recall, reader and judge) for $0 of extra spend.
It listens on 127.0.0.1 only. Each request is turned into one headless call of the Claude Code CLI
(`claude -p`, the runtime the Claude Agent SDK drives), which is signed in to your Claude subscription. The
CLI's JSON reply, including its token usage and list-price cost, is translated back into the API shape the
caller expects.

    caller (Honcho, Mem0, the judge...)  --HTTP-->  127.0.0.1:8898/<tag>/v1/...  --stdin-->  claude -p --model haiku
                                         <-JSON---                               <-JSON---   (your subscription)

Endpoints (each also works without the /<tag> prefix):
    POST /<tag>/v1/chat/completions   OpenAI chat format (tools, response_format json_schema/json_object, stream)
    POST /<tag>/v1/messages           Anthropic Messages format (tools, tool_choice, output_format, stream)
    GET  /<tag>/v1/models
    GET  /_status                     per-tag call counts, tokens and API-equivalent USD
`<tag>` is free text (for example `honcho`, `mem0-reader`, `judge`) and only labels the usage log.

Usage log: one JSON line per CLI call in $PROXY_LOG_DIR/usage.jsonl (tag, path, seconds, token counts,
`usd_list` = the cost the CLI reports at API list prices). Prompt and answer text are never logged.

Limits of the emulation: tool calls and JSON-schema outputs are emulated with the CLI's --json-schema
structured output; `tool_choice: required` is treated like `any`; embeddings are not served (use a local
embedder such as Ollama); streaming responses are sent in one chunk once the answer is complete.

Before you route background work through this: read your subscription's terms and check its usage limits.
A memory system's ingest can make thousands of calls a day, and those count against the same limits as your
interactive use. The proxy backs off on rate-limit errors but cannot tell you what your plan allows.

Requirements: the `claude` CLI on PATH (or CLAUDE_BIN), signed in with `claude` once, and
`pip install starlette uvicorn`.

Environment:
    CLAUDE_BIN          path to the CLI (default: `claude` on PATH)
    CLAUDE_CONFIG_DIR   passed through if set, to pick a non-default CLI login
    PROXY_MODEL         model alias forced on every request (default `haiku`)
    PROXY_PORT          port (default 8898); the host is always 127.0.0.1
    PROXY_CONCURRENCY   parallel CLI calls (default 6)
    PROXY_LOG_DIR       where usage.jsonl and proxy_events.log go (default ./proxy-logs)

Run:  python -m bakeoff.sdk_proxy
Then: export BAKEOFF_LLM_BASE_URL='http://127.0.0.1:8898/{tag}/v1' BAKEOFF_LLM_API_KEY=local
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

CLAUDE = os.environ.get("CLAUDE_BIN", "claude")
MODEL = os.environ.get("PROXY_MODEL", "haiku")
PORT = int(os.environ.get("PROXY_PORT", "8898"))
CONC = int(os.environ.get("PROXY_CONCURRENCY", "6"))
LOG_DIR = Path(os.environ.get("PROXY_LOG_DIR", "proxy-logs"))

# Haiku list prices in USD per million tokens, as billed in the Claude CLI's own cost report
# (`total_cost_usd`) during the published run; fitted exactly from 2,800 logged calls. They are used only to
# show API-equivalent cost when the CLI does not report one. Check current prices before relying on them.
PRICES_PER_M = {"input": 0.10, "cache_write": 0.20, "cache_read": 0.01, "output": 0.50}

RETRYABLE = ("rate limit", "usage limit", "overloaded", "429", "529", "quota", "limit reached", "timeout")


def api_equivalent_usd(inp: int, out: int, cache_read: int = 0, cache_write: int = 0,
                       prices: dict[str, float] | None = None) -> float:
    """What these tokens would cost on the pay-as-you-go API instead of a subscription."""
    p = prices or PRICES_PER_M
    return (inp * p["input"] + cache_write * p["cache_write"] + cache_read * p["cache_read"]
            + out * p["output"]) / 1_000_000


def child_env() -> dict[str, str]:
    """Environment for the CLI: no API keys, so it can only use the signed-in subscription."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("ANTHROPIC_") and k not in ("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")}
    env["DISABLE_TELEMETRY"] = "1"
    env["DISABLE_AUTOUPDATER"] = "1"
    return env


def text_of(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    out = []
    for b in content:
        if isinstance(b, str):
            out.append(b)
        elif b.get("type") == "text":
            out.append(b.get("text", ""))
        elif b.get("type") == "tool_use":
            out.append(f"[called tool {b.get('name')} with {json.dumps(b.get('input'))}]")
        elif b.get("type") == "tool_result":
            out.append(f"[tool result: {text_of(b.get('content'))}]")
        elif b.get("type") in ("image", "image_url"):
            out.append("[image omitted]")
    return "\n".join(out)


def render(messages: list[dict]) -> str:
    """Flatten a chat into one prompt. A single user message is passed verbatim."""
    msgs = [m for m in messages if m.get("role") != "system"]
    if len(msgs) == 1 and msgs[0].get("role") == "user":
        return text_of(msgs[0].get("content"))
    lines = []
    for m in msgs:
        role = m.get("role")
        c = text_of(m.get("content"))
        if role == "tool":
            lines.append(f"<tool_result id={m.get('tool_call_id')}>\n{c}\n</tool_result>")
            continue
        if role == "assistant" and m.get("tool_calls"):
            for tc in m["tool_calls"]:
                fn = tc.get("function", {})
                c += f"\n[called tool {fn.get('name')} with {fn.get('arguments')}]"
        lines.append(f"<{role}>\n{c}\n</{role}>")
    lines.append("Continue the conversation: write the next assistant turn only.")
    return "\n\n".join(lines)


def tool_schema(tools: list[dict], forced: str | None = None) -> dict:
    """One JSON schema that lets the model either answer or name one or more tool calls."""
    call_item = {"type": "object", "properties": {"name": {"type": "string", "enum": [t["name"] for t in tools]},
                                                  "arguments": {"type": "object"}},
                 "required": ["name", "arguments"]}
    if forced == "__any__":
        return {"type": "object", "properties": {"tool_calls": {"type": "array", "minItems": 1, "items": call_item}},
                "required": ["tool_calls"]}
    if forced:
        t = next(t for t in tools if t["name"] == forced)
        item = {"type": "object", "properties": {"name": {"const": forced}, "arguments": t["schema"]},
                "required": ["name", "arguments"]}
        return {"type": "object", "properties": {"tool_calls": {"type": "array", "minItems": 1, "items": item}},
                "required": ["tool_calls"]}
    return {"type": "object", "properties": {
        "answer": {"type": "string", "description": "final answer text when no tool is needed"},
        "tool_calls": {"type": "array", "items": call_item}}}


def tools_prompt(tools: list[dict]) -> str:
    s = ("\n\n## Function requests\nThe caller's application exposes the functions listed below. You cannot run "
         "them yourself and must not try to use them as tools. Instead, your structured output names the functions "
         "the application should run: put each one in `tool_calls` as {name, arguments}, with arguments matching "
         "that function's parameter schema exactly. If no function is needed, put your reply in `answer` and leave "
         "`tool_calls` empty.\n")
    for t in tools:
        s += f"\n- function `{t['name']}`: {t.get('description', '')}\n  parameters schema: {json.dumps(t['schema'])}"
    return s


def strip_fences(s: str) -> str:
    s = s.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", s, re.S)
    return m.group(1) if m else s


def cli_command(system: str | None, schema: dict | None) -> list[str]:
    cmd = [CLAUDE, "-p", "--model", MODEL, "--output-format", "json", "--tools", "",
           "--system-prompt", system or "You are a helpful assistant.", "--setting-sources", "",
           "--strict-mcp-config", "--disable-slash-commands", "--max-turns", "3" if schema else "1",
           "--permission-mode", "dontAsk", "--no-session-persistence"]
    if schema:
        cmd += ["--json-schema", json.dumps(schema)]
    return cmd


def usage_entry(tag: str, path: str, t0: float, secs: float, schema: bool, reply: dict, attempt: int) -> dict:
    u = reply.get("usage") or {}
    e = {"ts": t0, "tag": tag, "path": path, "secs": round(secs, 2), "schema": schema,
         "inp": u.get("input_tokens", 0), "out": u.get("output_tokens", 0),
         "cache_read": u.get("cache_read_input_tokens", 0), "cache_write": u.get("cache_creation_input_tokens", 0),
         "error": bool(reply.get("is_error")), "attempt": attempt}
    reported = reply.get("total_cost_usd")
    e["usd_list"] = reported if reported is not None else round(
        api_equivalent_usd(e["inp"], e["out"], e["cache_read"], e["cache_write"]), 6)
    return e


def _append(name: str, line: str) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with (LOG_DIR / name).open("a") as f:
        f.write(line + "\n")


def event(msg: str) -> None:
    _append("proxy_events.log", time.strftime("%Y-%m-%d %H:%M:%S ") + msg)


def record(entry: dict) -> None:
    _append("usage.jsonl", json.dumps(entry))


_SEM: asyncio.Semaphore | None = None
_CWD = Path(tempfile.gettempdir()) / "sdk-proxy-cwd"


async def run_cli(tag: str, path: str, system: str | None, prompt: str, schema: dict | None = None) -> tuple[Any, dict]:
    global _SEM
    if _SEM is None:
        _SEM = asyncio.Semaphore(CONC)
    _CWD.mkdir(parents=True, exist_ok=True)
    cmd, env, delay = cli_command(system, schema), child_env(), 20
    for attempt in range(8):
        async with _SEM:
            t0 = time.time()
            p = await asyncio.create_subprocess_exec(*cmd, stdin=asyncio.subprocess.PIPE,
                                                     stdout=asyncio.subprocess.PIPE,
                                                     stderr=asyncio.subprocess.PIPE, env=env, cwd=str(_CWD))
            try:
                out, err = await asyncio.wait_for(p.communicate(prompt.encode()), timeout=600)
            except TimeoutError:
                p.kill()
                out, err = b"", b"timeout"
            secs = time.time() - t0
        try:
            j = json.loads(out[out.find(b"{"):])
        except ValueError:
            j = {"is_error": True, "result": (err or out).decode(errors="ignore")[-400:]}
        entry = usage_entry(tag, path, t0, secs, bool(schema), j, attempt)
        msg = str(j.get("result", ""))
        if j.get("is_error") or p.returncode not in (0, None):
            entry["error"] = True
            entry["error_msg"] = msg[:200]
            record(entry)
            if any(k in msg.lower() for k in RETRYABLE):
                event(f"{tag} backoff {delay}s after: {msg[:160]}")
                await asyncio.sleep(delay)
                delay = min(delay * 2, 600)
                continue
            if schema and attempt < 2:
                event(f"{tag} schema retry: {msg[:160]}")
                continue
            raise RuntimeError(msg[:300] or "claude cli error")
        record(entry)
        if schema:
            so = j.get("structured_output")
            if so is None:
                try:
                    so = json.loads(strip_fences(msg))
                except ValueError:
                    so = {"answer": msg}
            return so, entry
        return msg, entry
    raise RuntimeError("rate limited: retries exhausted")


def summarize(lines: list[str]) -> dict:
    """Per-tag totals from usage.jsonl lines."""
    tot: dict[str, dict] = {}
    for line in lines:
        if not line.strip():
            continue
        e = json.loads(line)
        t = tot.setdefault(e["tag"], {"calls": 0, "errors": 0, "inp": 0, "out": 0, "cache_read": 0,
                                      "cache_write": 0, "usd_api_equivalent": 0.0})
        t["calls"] += 1
        t["errors"] += int(e.get("error", False))
        for k in ("inp", "out", "cache_read", "cache_write"):
            t[k] += e.get(k, 0) or 0
        t["usd_api_equivalent"] += e.get("usd_list", 0) or 0
    return tot


def build_app():
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse, StreamingResponse
    from starlette.routing import Route

    async def messages(request):
        tag = request.path_params.get("tag", "anon")
        body = await request.json()
        system = body.get("system")
        if isinstance(system, list):
            system = "\n".join(b.get("text", "") for b in system)
        tools = [{"name": t["name"], "description": t.get("description", ""),
                  "schema": t.get("input_schema", {"type": "object"})} for t in body.get("tools") or [] if t.get("name")]
        tc = body.get("tool_choice") or {}
        forced = tc.get("name") if tc.get("type") == "tool" else ("__any__" if tc.get("type") == "any" else None)
        prompt = render(body.get("messages", []))
        of = body.get("output_format") or (body.get("output_config") or {}).get("format") or {}
        try:
            if tools and tc.get("type") != "none":
                so, e = await run_cli(tag, "messages+tools", (system or "") + tools_prompt(tools), prompt,
                                      tool_schema(tools, forced))
                blocks = [{"type": "text", "text": so["answer"]}] if so.get("answer") else []
                for c in so.get("tool_calls") or []:
                    blocks.append({"type": "tool_use", "id": "toolu_" + uuid.uuid4().hex[:20], "name": c["name"],
                                   "input": c.get("arguments", {})})
                stop = "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"
                blocks = blocks or [{"type": "text", "text": ""}]
            elif of.get("type") == "json_schema" and of.get("schema"):
                so, e = await run_cli(tag, "messages+json", system, prompt, of["schema"])
                blocks, stop = [{"type": "text", "text": json.dumps(so)}], "end_turn"
            else:
                txt, e = await run_cli(tag, "messages", system, prompt)
                blocks, stop = [{"type": "text", "text": txt}], "end_turn"
        except Exception as ex:  # noqa: BLE001 - surface any CLI failure as an API error
            return JSONResponse({"type": "error", "error": {"type": "api_error", "message": str(ex)}}, status_code=529)
        usage = {"input_tokens": e["inp"] + e["cache_read"] + e["cache_write"], "output_tokens": e["out"]}
        msg = {"id": "msg_" + uuid.uuid4().hex[:24], "type": "message", "role": "assistant",
               "model": body.get("model", MODEL), "content": blocks, "stop_reason": stop, "stop_sequence": None,
               "usage": usage}
        if not body.get("stream"):
            return JSONResponse(msg)

        async def sse():
            def ev(name, data):
                return f"event: {name}\ndata: {json.dumps(data)}\n\n"
            start = dict(msg, content=[], stop_reason=None,
                         usage={"input_tokens": usage["input_tokens"], "output_tokens": 0})
            yield ev("message_start", {"type": "message_start", "message": start})
            for i, b in enumerate(blocks):
                if b["type"] == "text":
                    yield ev("content_block_start", {"type": "content_block_start", "index": i,
                                                     "content_block": {"type": "text", "text": ""}})
                    yield ev("content_block_delta", {"type": "content_block_delta", "index": i,
                                                     "delta": {"type": "text_delta", "text": b["text"]}})
                else:
                    yield ev("content_block_start", {"type": "content_block_start", "index": i,
                                                     "content_block": dict(b, input={})})
                    yield ev("content_block_delta", {"type": "content_block_delta", "index": i, "delta": {
                        "type": "input_json_delta", "partial_json": json.dumps(b["input"])}})
                yield ev("content_block_stop", {"type": "content_block_stop", "index": i})
            yield ev("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
                                       "usage": {"output_tokens": usage["output_tokens"]}})
            yield ev("message_stop", {"type": "message_stop"})
        return StreamingResponse(sse(), media_type="text/event-stream")

    async def chat(request):
        tag = request.path_params.get("tag", "anon")
        body = await request.json()
        msgs = body.get("messages", [])
        system = "\n\n".join(text_of(m.get("content")) for m in msgs if m.get("role") in ("system", "developer"))
        prompt = render([m for m in msgs if m.get("role") not in ("system", "developer")])
        tools = [{"name": t["function"]["name"], "description": t["function"].get("description", ""),
                  "schema": t["function"].get("parameters") or {"type": "object"}}
                 for t in body.get("tools") or [] if t.get("type") == "function"]
        tc = body.get("tool_choice")
        forced = (tc["function"]["name"] if isinstance(tc, dict) and tc.get("type") == "function"
                  else ("__any__" if tc == "required" else None))
        rf = body.get("response_format") or {}
        finish, content, calls = "stop", None, None
        try:
            if tools and tc != "none":
                so, e = await run_cli(tag, "chat+tools", system + tools_prompt(tools), prompt,
                                      tool_schema(tools, forced))
                content = so.get("answer") or None
                if so.get("tool_calls"):
                    calls = [{"id": "call_" + uuid.uuid4().hex[:20], "type": "function",
                              "function": {"name": c["name"], "arguments": json.dumps(c.get("arguments", {}))}}
                             for c in so["tool_calls"]]
                    finish = "tool_calls"
            elif rf.get("type") == "json_schema" and (rf.get("json_schema") or {}).get("schema"):
                so, e = await run_cli(tag, "chat+json", system, prompt, rf["json_schema"]["schema"])
                content = json.dumps(so)
            elif rf.get("type") == "json_object":
                sysj = (system + "\n\nRespond with a single valid JSON object only, no prose, no code fences.").strip()
                txt, e = await run_cli(tag, "chat+jsonobj", sysj, prompt)
                content = strip_fences(txt)
            else:
                content, e = await run_cli(tag, "chat", system, prompt)
        except Exception as ex:  # noqa: BLE001
            return JSONResponse({"error": {"message": str(ex), "type": "server_error"}}, status_code=503)
        pin = e["inp"] + e["cache_read"] + e["cache_write"]
        usage = {"prompt_tokens": pin, "completion_tokens": e["out"], "total_tokens": pin + e["out"]}
        cid = "chatcmpl-" + uuid.uuid4().hex[:24]
        model = body.get("model", MODEL)
        message = {"role": "assistant", "content": content}
        if calls:
            message["tool_calls"] = calls
        resp = {"id": cid, "object": "chat.completion", "created": int(time.time()), "model": model,
                "choices": [{"index": 0, "message": message, "finish_reason": finish}], "usage": usage}
        if not body.get("stream"):
            return JSONResponse(resp)

        async def sse():
            base = {"id": cid, "object": "chat.completion.chunk", "created": resp["created"], "model": model}
            delta = {"role": "assistant"}
            if content is not None:
                delta["content"] = content
            if calls:
                delta["tool_calls"] = [dict(c, index=i) for i, c in enumerate(calls)]
            yield "data: " + json.dumps(dict(base, choices=[{"index": 0, "delta": delta, "finish_reason": None}])) + "\n\n"
            yield "data: " + json.dumps(dict(base, choices=[{"index": 0, "delta": {}, "finish_reason": finish}])) + "\n\n"
            yield "data: " + json.dumps(dict(base, choices=[], usage=usage)) + "\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(sse(), media_type="text/event-stream")

    async def models(request):
        ids = [MODEL, "claude-haiku-4-5"]
        return JSONResponse({"object": "list", "data": [
            {"id": i, "object": "model", "type": "model", "display_name": i, "owned_by": "proxy"} for i in ids]})

    async def embeddings(request):
        return JSONResponse({"error": {"message": "embeddings are not served by this proxy; use a local embedder"}},
                            status_code=501)

    async def status(request):
        log = LOG_DIR / "usage.jsonl"
        return JSONResponse(summarize(log.read_text().splitlines() if log.exists() else []))

    routes = [Route("/_status", status)]
    for prefix in ("/{tag}", ""):
        routes += [Route(prefix + "/v1/messages", messages, methods=["POST"]),
                   Route(prefix + "/v1/chat/completions", chat, methods=["POST"]),
                   Route(prefix + "/chat/completions", chat, methods=["POST"]),
                   Route(prefix + "/v1/models", models), Route(prefix + "/models", models),
                   Route(prefix + "/v1/embeddings", embeddings, methods=["POST"])]
    return Starlette(routes=routes)


def main() -> None:
    import uvicorn

    uvicorn.run(build_app(), host="127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
