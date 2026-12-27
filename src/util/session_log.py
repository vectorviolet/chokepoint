"""The session log and crash report (pygamine ADR 0015) as Chokepoint sets it up,
shared by the desktop and the web entry point."""

from pygamine import game_version, logs

# The game's folder name in the user-data folder, for logs and saves.
GAME_NAME = "chokepoint"


def start_session_log() -> None:
    """Call it before anything that can fail, with the cwd at the resource root
    (from source the logs go to `logs/` there)."""
    logs.setup(GAME_NAME, game_version())
