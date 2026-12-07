import pytest

from helpers import ROOT, T0, make_state_db  # noqa: F401  (also puts the repo root on sys.path)
from vault_memory.config import Settings


@pytest.fixture
def settings(tmp_path):
    return Settings(vault_path=str(tmp_path / "vault"), state_db=str(tmp_path / "state.db"),
                    cache_dir=str(tmp_path / "cache"), timezone="UTC")
