"""Optional synthetic /store and Ollama window check. See bakeoff/README.md."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from importlib.metadata import version
from unittest.mock import patch

from bakeoff.adapters.fidelis import Fidelis

MODEL = "nomic-embed-text"
HOST = "127.0.0.1"


def ollama(path, payload=None):
    connection = HTTPConnection(HOST, 11434, timeout=90)
    try:
        body = json.dumps(payload) if payload else None
        connection.request("POST" if body else "GET", path, body, {"Content-Type": "application/json"})
        response = connection.getresponse()
        return response.status, json.load(response)
    finally:
        connection.close()


def probe_window(embed):
    """Change only the tail. Require a short positive control and an explicit length rejection."""
    prefix = "Synthetic ordinary context sentence. "
    short = [prefix + tail for tail in ("APPLES", "ORANGES")]
    long = [prefix * 4000 + tail for tail in ("APPLES", "ORANGES")]

    def vector(text):
        status, data = embed(text)
        if status != 200 or len(data.get("embeddings", [])) != 1 or not data["embeddings"][0]:
            raise RuntimeError("Expected one nonempty embedding")
        return data["embeddings"][0], data.get("prompt_eval_count")

    if vector(short[0])[0] == vector(short[1])[0]:
        raise RuntimeError("Short suffix control did not distinguish the inputs")
    left, count = vector(long[0])
    right, other_count = vector(long[1])
    status, data = embed(long[0], truncate=False)
    if status != 400 or "context length" not in str(data.get("error", "")).lower():
        raise RuntimeError("No explicit context-length rejection. Window result is inconclusive.")
    return long[0], {
        "short_suffix_equal": False,
        "long_suffix_equal": left == right,
        "prompt_eval_counts": [count, other_count],
        "dimensions": len(left),
        "truncate_false_status": status,
    }


def check_store(memory, config, text):
    from fidelis.server import make_handler

    with ThreadingHTTPServer((HOST, 0), make_handler(memory, config)) as server:
        client = Fidelis(f"http://{HOST}:{server.server_port}")
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with (
                patch.object(memory, "add", side_effect=RuntimeError("Unexpected Mem0 extraction")) as add,
                patch.object(memory.llm, "generate_response", side_effect=RuntimeError("Unexpected generation")) as llm,
                patch.object(memory.embedding_model, "embed", wraps=memory.embedding_model.embed) as embed,
                patch.object(memory.vector_store, "insert", wraps=memory.vector_store.insert) as insert,
            ):
                result = client.request("/store", {"text": text})
                add.assert_not_called()
                llm.assert_not_called()
                embed.assert_called_once_with(text)
                insert.assert_called_once()
                args = insert.call_args.kwargs
                if len(args["vectors"]) != 1 or [item["data"] for item in args["payloads"]] != [text]:
                    raise RuntimeError("Expected a single vector and verbatim payload")
                if result.get("status") != "stored" or result.get("queued_total") != 0:
                    raise RuntimeError("Expected synchronous storage")
            rows = client.request("/query", {"text": "Synthetic ordinary context sentence.", "limit": 1})
            if [row["text"] for row in rows["memories"]] != [text]:
                raise RuntimeError("Full record did not round-trip")
            return {
                "verbatim_characters": len(text),
                "store_embeddings": embed.call_count,
                "mem0_add_calls": add.call_count,
                "mem0_generate_response_calls": llm.call_count,
            }
        finally:
            server.shutdown()
            worker.join()


def main():
    versions = {name: version(name) for name in ("fidelis-memory", "mem0ai", "ollama")}
    if versions["fidelis-memory"] != "0.2.0":
        raise RuntimeError("This probe targets fidelis-memory 0.2.0")
    models = ollama("/api/tags")[1]["models"]
    model = next((m for m in models if m["name"] == MODEL + ":latest"), None)
    if not model:
        raise RuntimeError("Install nomic-embed-text locally first")

    def embed(text, **options):
        return ollama("/api/embed", {"model": MODEL, "input": text, **options})

    text, window = probe_window(embed)
    with (
        tempfile.TemporaryDirectory() as root,
        patch.dict(
            os.environ,
            {
                "HOME": root,
                "MEM0_DIR": root + "/mem0",
                "FIDELIS_QUEUE_DIR": root + "/queue",
                "MEM0_TELEMETRY": "False",
                "ANONYMIZED_TELEMETRY": "False",
                "NO_PROXY": HOST,
            },
            clear=True,
        ),
    ):
        from fidelis.config import _DEFAULTS
        from fidelis.server import _boot

        config = dict(_DEFAULTS, store_path=root + "/store", ollama_url=f"http://{HOST}:11434", embed_model=MODEL)
        store = check_store(_boot(config), config, text)
    print(
        json.dumps(
            {
                "packages": versions,
                "ollama_server": ollama("/api/version")[1]["version"],
                "model": model["name"],
                "digest": model["digest"],
                "window": window,
                "store": store,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
