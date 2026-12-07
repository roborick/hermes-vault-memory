"""Load the repo root as a Hermes plugin package (the way the Hermes loader does) and call register()."""
import importlib.util
import json
import sys
from pathlib import Path

import yaml

from helpers import ROOT, T0, fixture_db


class FakeCtx:
    def __init__(self, settings: dict):
        self.settings, self.tools, self.hooks, self.skills, self.cli, self.blueprints = settings, {}, {}, {}, {}, {}

    def get_config(self, key, default=None):
        return self.settings.get(key, default)

    def register_tool(self, name, toolset, schema, handler, **kw):
        self.tools[name] = (schema, handler)

    def register_hook(self, name, cb):
        self.hooks[name] = cb

    def register_skill(self, name, path, description=""):
        assert Path(path).exists()
        self.skills[name] = path

    def register_cli_command(self, name, help, setup_fn, handler_fn=None, description=""):
        self.cli[name] = (setup_fn, handler_fn)

    def register_automation_blueprint(self, key, **kw):
        self.blueprints[key] = kw


def load_plugin():
    import types
    sys.modules.setdefault("hermes_plugins", types.ModuleType("hermes_plugins"))  # the loader's namespace
    name = "hermes_plugins.vault_memory_under_test"
    spec = importlib.util.spec_from_file_location(name, ROOT / "__init__.py", submodule_search_locations=[str(ROOT)])
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_register_matches_manifest(settings):
    mod = load_plugin()
    ctx = FakeCtx({})
    mod.register(ctx)
    m = yaml.safe_load((ROOT / "plugin.yaml").read_text())
    assert sorted(ctx.tools) == sorted(m["provides_tools"])
    assert sorted(ctx.hooks) == sorted(m["provides_hooks"])
    assert list(ctx.skills) == ["vault-memory"] and list(ctx.cli) == ["vault-memory"]
    assert sorted(ctx.blueprints) == ["morning-brief", "nightly-digest"]
    for key in ("vault_path", "sessions_folder", "exclude_sources", "auto_export", "timezone"):
        assert key in m["config_schema"], key


def test_tools_end_to_end(settings, tmp_path):
    fixture_db(settings)
    mod = load_plugin()
    ctx = FakeCtx({"vault_path": str(settings.vault), "state_db": settings.state_db, "cache_dir": settings.cache_dir,
                   "timezone": "UTC", "auto_export": False})
    mod.register(ctx)
    from vault_memory.config import load
    from vault_memory.exporter import export
    export(load(ctx.get_config), now=T0)
    search = ctx.tools["vault_search"][1]
    out = search({"query": "staging key", "limit": 3})
    assert "rotate-the-staging-key" in out and str(settings.vault) in out
    assert "error" in json.loads(search({"query": ""}))
    assert "No vault notes matched" in search(json.dumps({"query": "zebra"}))
    act = ctx.tools["vault_activity"][1]({"day": "2026-05-28"})
    assert act.startswith("# Hermes activity for")


def test_auto_export_disabled_does_nothing(settings):
    fixture_db(settings)
    mod = load_plugin()
    ctx = FakeCtx({"vault_path": str(settings.vault), "state_db": settings.state_db, "cache_dir": settings.cache_dir,
                   "auto_export": False})
    mod.register(ctx)
    ctx.hooks["on_session_finalize"]()
    assert not settings.vault.exists()
