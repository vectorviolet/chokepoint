#!/usr/bin/env python3
import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "src" / "pygamine"))

# Anchor all cwd-relative asset/config paths to the resource root so the game
# works both from source and from a PyInstaller bundle (see util.paths).
from util.paths import resource_root
from util.session_log import start_session_log
from pygamine import logs

os.chdir(resource_root())


def main() -> None:
    # Imported here so that a failing import is in the log too.
    from app.game import Game

    Game().run()


if __name__ == "__main__":
    start_session_log()
    logs.run_guarded(main)
