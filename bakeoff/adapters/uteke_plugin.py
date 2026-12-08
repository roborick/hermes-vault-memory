"""Round 5: Uteke's own Hermes auto-recall plugin (extensions/hermes-uteke-memory, "Mode C"), scored as shipped.

    UTEKE_BIN=<uteke> UTEKE_ARM=<arm> python -m bakeoff.adapters.uteke_plugin <system> <plugin __init__.py.tmpl>

The plugin's only hook is pre_llm_call: it runs `uteke recall <message[:500]> --limit 5 --json` and injects at most
200 characters per hit in a <recalled-memories> block. It never stores. This adapter loads the plugin file
unchanged, calls the hook once per frozen question exactly as Hermes would, and hands the injected context to the
shared reader.
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import sys

from bakeoff.parallel import ask_all


def main():
    system, path = sys.argv[1], sys.argv[2]
    loader = importlib.machinery.SourceFileLoader("uteke_memory_plugin", path)  # the file ends in .tmpl
    spec = importlib.util.spec_from_file_location("uteke_memory_plugin", path, loader=loader)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mgr = getattr(mod, "_manager")
    if hasattr(mgr, "initialize"):
        mgr.initialize()

    def recall(q):
        out = mod._pre_llm_call(session_id="bakeoff-r5", user_message=q, conversation_history=[], is_first_turn=True,
                                platform="cli")
        return (out or {}).get("context", ""), None

    ask_all(system, recall, workers=3)


if __name__ == "__main__":
    main()
