"""The index tables in docs/devlog/README.md and docs/decisions/README.md are exactly
what pygamine's devlog index generator builds from the entry files. The checks are
pygamine's (`DevlogIndexChecks`); this game adds none."""

from pathlib import Path

from pygamine.devtools.devlog_index import DevlogIndexConfig
from pygamine.devtools.devlog_index_testing import DevlogIndexChecks

ROOT = Path(__file__).resolve().parent.parent


class TestDevlogIndex(DevlogIndexChecks):
    config = DevlogIndexConfig(
        root=ROOT, generator="python -m pygamine.devtools.devlog_index gen"
    )
