"""Start MemBukkit's own stdio MCP server (membukkit.mcp_server.run_mcp, the code behind `membukkit mcp`).

    membukkit_mcp.py <store> <llm-spec> [--lexical]

--lexical turns on RetrievalConfig.lexical_lane=True (the documented opt-in BM25 lane). The `membukkit mcp` CLI has no
flag for it, so the only change is that cli.common.build_system gets RetrievalConfig(lexical_lane=True) instead of
the default RetrievalConfig(); everything else is the shipped server.
"""
import sys

store, llm = sys.argv[1], sys.argv[2]
if "--lexical" in sys.argv:
    import membukkit.cli.common as c
    from membukkit.config import RetrievalConfig

    _orig = c.build_system

    def build_system(*a, retrieval=None, **k):
        r = retrieval or RetrievalConfig()
        r.lexical_lane = True
        return _orig(*a, retrieval=r, **k)

    c.build_system = build_system
from membukkit import mcp_server  # noqa: E402  (after the optional patch above)

mcp_server.run_mcp(store=store, llm=llm)
