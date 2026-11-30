"""pygamine's store drift tool reads the facts of the public itch.io page (a saved copy
in tests/fixtures) and reports per field where docs/store/store.yaml differs. The checks
are pygamine's (`StoreDriftChecks`); this file adds what the saved page says."""

from pathlib import Path

from pygamine.devtools import store_drift
from pygamine.devtools.store_testing import StoreDriftChecks
from store_config import ROOT, load_config

FIXTURE: Path = ROOT / "tests" / "fixtures" / "itch_chokepoint.html"


class TestStoreDrift(StoreDriftChecks):
    config = load_config()
    fixture = FIXTURE

    @staticmethod
    def test_the_saved_page_is_this_game():
        page = store_drift.parse_page(FIXTURE.read_text(encoding="utf-8"), True)
        assert page["title"] == "Chokepoint"
        assert page["platforms"] == ["HTML5", "Windows", "macOS", "Linux"]
