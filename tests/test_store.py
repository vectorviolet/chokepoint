"""docs/store/store.yaml is valid, the generated description and checklist are current,
and the generator catches what disagrees with the repo. The checks are pygamine's
(`StoreChecks`); the config is scripts/gen_store.py's."""

from pygamine.devtools.store_testing import StoreChecks
from store_config import load_config


class TestStore(StoreChecks):
    config = load_config()
