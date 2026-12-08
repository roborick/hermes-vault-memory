"""Capture top-40 BM25 contexts for arms A and B (and later C, D, C+log)."""
import sys
from vault_memory.index import VaultIndex
from okfcommon import DATA, STOP, capture

arm = sys.argv[1]
root = {"A": DATA / "A" / "vault", "B": DATA / "B" / "bundle", "C": DATA / "C" / "bundle", "D": DATA / "D" / "bundle",
        "Clog": DATA / "Clog" / "bundle"}[arm]
capture(arm, VaultIndex(root, DATA / arm / "index.sqlite", stop=STOP))
