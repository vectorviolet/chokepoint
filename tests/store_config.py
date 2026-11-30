"""The store tools' config for the tests: the one in scripts/gen_store.py."""

import importlib.util
from pathlib import Path

from pygamine.devtools.store import StoreConfig

ROOT = Path(__file__).resolve().parent.parent


def load_config() -> StoreConfig:
    spec = importlib.util.spec_from_file_location(
        "gen_store", ROOT / "scripts" / "gen_store.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    config = module.CONFIG
    assert isinstance(config, StoreConfig)
    return config
