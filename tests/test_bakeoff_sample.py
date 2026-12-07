"""Run the bake-off end to end on the synthetic sample corpus, offline (BAKEOFF_DRY_RUN)."""
import json
import os
import subprocess
import sys

import pytest

from helpers import ROOT


@pytest.mark.parametrize("ripgrep", [True, False])
def test_sample_dry_run(tmp_path, ripgrep):
    env = dict(os.environ, BAKEOFF_DIR=str(tmp_path / "run"), BAKEOFF_DRY_RUN="1", PYTHONPATH=str(ROOT))
    if not ripgrep:
        env["PATH"] = os.path.dirname(sys.executable)  # hide rg: exercises the pure-Python grep fallback

    def run(*args):
        r = subprocess.run([sys.executable, "-m", *args], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, r.stderr
        return r.stdout

    run("bakeoff.build_corpus", "--sample")
    for system in ("nomem", "grep", "vault"):
        run("bakeoff.run_baselines", "ingest", system)
        run("bakeoff.run_baselines", "ask", system)
    run("bakeoff.judge", "nomem", "grep", "vault")
    out = run("bakeoff.analyze")
    card = json.load(open(tmp_path / "run" / "results" / "scorecard.json"))["systems"]
    assert set(card) == {"nomem", "grep", "vault"}
    assert card["nomem"]["reader"]["accuracy_pct"] == 0
    assert card["nomem"]["reader"]["abstain_ok"] == "1/1"
    # retrieval puts the right facts in context: the extractive stub reader gets most answers
    assert card["vault"]["reader"]["accuracy_pct"] >= 50
    assert card["grep"]["reader"]["accuracy_pct"] >= 50
    assert "vault" in out
