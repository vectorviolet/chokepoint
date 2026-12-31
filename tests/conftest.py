"""Shared pytest setup and fixtures for chokepoint's app-level test suite.

Run from the repo root (`uv run pytest`, matching how __main__.py assumes
cwd == repo root for its own "config/..."-relative paths).
"""

import importlib.util
import os
import platform
import sys
import types
from pathlib import Path

# Dummy SDL drivers so pygame can run headless (e.g. in CI) without opening a
# real window or probing for a sound device. Must be set before pygame is
# imported anywhere.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from pygamine import AssetManager, GameAudio, SaveStore, logs, web
from pygamine.util.localization import DEFAULT_LANGUAGE, localization
from util.config_loader import LANG_DIR, load_tower_config

pygame.init()
# RotatableObject/StateObject load images via convert_alpha(), which raises
# without a display surface. Application.__init__ normally provides one via
# set_resolution(); these tests construct game objects directly, with no
# Application/Game involved, so they need their own.
pygame.display.set_mode((1, 1))


localization.load(LANG_DIR)  # for tests that format text without a Game()


@pytest.fixture(autouse=True)
def language_reset():
    """The language is process-wide: every test starts and ends in English."""
    localization.set_language(DEFAULT_LANGUAGE)
    yield
    localization.set_language(DEFAULT_LANGUAGE)


def _fake_screen(monkeypatch, size):
    monkeypatch.setattr("pygamine.app.display.query_screen_size", lambda: size)


@pytest.fixture(autouse=True)
def desktop_screen_size(monkeypatch):
    """Make the screen look like a real 1080p desktop. The set_mode((1, 1)) above
    makes pygame.display.Info() report a ~1x1 screen, and pygamine ignores a saved
    or picked window size that doesn't fit the screen by WINDOW_MARGIN."""
    _fake_screen(monkeypatch, (1920, 1080))


@pytest.fixture
def big_screen(monkeypatch):
    """A 2560x1440 desktop, for tests that pick or save a window size of 1920x1080
    or more (it must fit by WINDOW_MARGIN). Request it before the Game is built."""
    _fake_screen(monkeypatch, (2560, 1440))


@pytest.fixture(scope="session")
def assets() -> AssetManager:
    manager = AssetManager()
    manager.load_manifest("config/assets.yaml")
    missing = manager.validate()
    assert not missing, f"Missing assets: {missing}"
    return manager


@pytest.fixture(scope="session")
def tower_config():
    return load_tower_config()


class FakeContext:
    """Minimal stand-in for domain.protocols.IGameContext -- its docstring
    explicitly calls out lightweight test stubs as a valid implementer."""

    def __init__(self, *, map_width=3008, map_height=2176, speed=1):
        self.enemies = []
        self.towers = []
        self.tower_grid = None  # a context may keep no per-tick grid
        self.speed = speed
        self.time_ms = 0.0
        self.map_width = map_width
        self.map_height = map_height
        self.money_earned = 0
        self.killed = []
        self.bombs_landed = []
        self.hits = []  # (target, hit_from) per target_hit()
        self.destroyed = []  # towers per tower_destroyed()
        self.cannon_shots = []  # towers per cannon_fired()
        self.missile_moves = []  # missiles per missile_moved()

    def increase_money(self, amount: int) -> None:
        self.money_earned += amount

    def enemy_killed(self, enemy) -> None:
        self.killed.append(enemy)
        self.increase_money(enemy.kill_money)

    def bomb_landed(self, position, radius: float) -> None:
        self.bombs_landed.append((position, radius))

    def target_hit(self, target, hit_from) -> None:
        self.hits.append((target, hit_from))

    def tower_destroyed(self, tower) -> None:
        self.destroyed.append(tower)

    def cannon_fired(self, tower) -> None:
        self.cannon_shots.append(tower)

    def missile_moved(self, missile) -> None:
        self.missile_moves.append(missile)


@pytest.fixture(autouse=True)
def saves_in_tmp(tmp_path, monkeypatch):
    """Every test's SaveStore defaults to a temporary folder, never the
    repo's real saves/ -- a Game() under test saves and deletes its save
    like the real one does (a lost run deletes saves/save.json)."""
    monkeypatch.setattr(SaveStore.__init__, "__defaults__", (str(tmp_path / "saves"),))


@pytest.fixture(autouse=True)
def logs_button(monkeypatch):
    """Settings offers its Logs button as in a real desktop run, where the entry
    point has called `logs.setup()` (tests don't: it would write into the
    repo's logs/). Without a setup, pressing it only logs a warning."""
    monkeypatch.setattr(logs, "can_open_logs_folder", lambda: not web.is_web())


@pytest.fixture(autouse=True)
def audio_volumes_reset():
    """GameAudio's master, music and SFX volumes are class-wide: put them
    back to 1.0 after every test, so no test inherits another's volumes
    (a Game() sets them from its settings anyway; bare GameAudio users don't)."""
    yield
    GameAudio._master_volume = GameAudio._music_volume = GameAudio._sfx_volume = 1.0
    GameAudio._apply_music_volume()
    GameAudio._apply_sfx_volume()


@pytest.fixture
def ctx() -> FakeContext:
    return FakeContext()


@pytest.fixture
def fake_ticks(monkeypatch):
    """A controllable stand-in for pygame.time.get_ticks() -- the wall
    clock Game.update() measures frame time with. Gameplay timers run on
    game time instead (GameState.time_ms / a context's time_ms), which
    tests set directly.

    Set fake_ticks["t"] = <ms> to move the clock without real sleeps.
    """
    state = {"t": 0}
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: state["t"])
    return state


# -- the browser (web build tests): a fake page with a localStorage --


class FakeStorage:
    def __init__(self):
        self.items: dict[str, str] = {}

    def getItem(self, key):  # noqa: N802
        return self.items.get(key)

    def setItem(self, key, value):  # noqa: N802
        self.items[key] = value

    def removeItem(self, key):  # noqa: N802
        self.items.pop(key, None)


class FakeDocument:
    def __init__(self):
        self.fullscreenElement = None
        self.enter_calls = 0
        self.exit_calls = 0
        self.documentElement = self
        self.hidden = False
        self.focused = True

    def hasFocus(self):  # noqa: N802
        return self.focused

    def requestFullscreen(self):  # noqa: N802
        self.enter_calls += 1
        self.fullscreenElement = object()

    def exitFullscreen(self):  # noqa: N802
        self.exit_calls += 1
        self.fullscreenElement = None


class FakeWindow:
    """pygbag's `platform.window`, like pygamine's own test fake: fullscreen
    is a request the browser answers later (`settle()`), refuses (`reject()`)
    or changes on its own (`leave_fullscreen()`)."""

    def __init__(self, local_storage=None):
        self.localStorage = local_storage if local_storage else FakeStorage()
        self.document = FakeDocument()
        self.opened: list[tuple[str, str]] = []
        self.evals: list[str] = []
        # The requests the game made (True = enter), and the accepted ones the
        # browser has not applied yet.
        self.fullscreen_requests: list[bool] = []
        self._queued: list[bool] = []

    def eval(self, script):
        # Stands in for the page scripts: they create the state the game
        # polls, once (the real scripts are guarded the same way).
        self.evals.append(script)
        if "pygamineFocus" in script and not hasattr(self, "pygamineFocus"):
            self.pygamineFocus = types.SimpleNamespace(lost=False)
        if "pygamineFullscreen" in script and not hasattr(self, "pygamineFullscreen"):
            self.pygamineFullscreen = types.SimpleNamespace(failed=False, changed=False)
            self.pygamineSetFullscreen = self._set_fullscreen

    def _set_fullscreen(self, on):
        self.pygamineFullscreen.failed = False
        self.pygamineFullscreen.changed = False
        self.fullscreen_requests.append(on)
        if on != (self.document.fullscreenElement is not None):
            self._queued.append(on)

    def settle(self):
        """The browser answers: every accepted request takes effect."""
        for on in self._queued:
            if on:
                self.document.requestFullscreen()
            else:
                self.document.exitFullscreen()
            self.pygamineFullscreen.changed = True  # the fullscreenchange event
        self._queued.clear()

    def leave_fullscreen(self):
        """The browser leaves fullscreen on its own (Esc, a tab switch)."""
        self.document.exitFullscreen()
        self.pygamineFullscreen.changed = True

    def reject(self):
        """The browser refuses the pending request (a rejected Promise)."""
        self._queued.clear()
        self.pygamineFullscreen.failed = True

    def lose_focus(self, *, back=False):
        """What the page script records when the tab hides or the window blurs."""
        self.pygamineFocus.lost = True
        self.document.focused = back

    def open(self, url, target):
        self.opened.append((url, target))


@pytest.fixture
def browser(monkeypatch):
    """The page, with the process pretending to run in it."""
    window = FakeWindow()
    monkeypatch.setattr(platform, "window", window, raising=False)
    monkeypatch.setattr(sys, "platform", "emscripten")
    return window


BENCHMARK_FRAME_SCRIPT = (
    Path(__file__).resolve().parent.parent / "scripts" / "benchmark_frame.py"
)


def import_benchmark_frame():
    """scripts/benchmark_frame.py as a module (importing it edits sys.path,
    the SDL variables and sys.modules: the `bench` fixture puts them back)."""
    spec = importlib.util.spec_from_file_location(
        "benchmark_frame", BENCHMARK_FRAME_SCRIPT
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def forget_benchmark_modules() -> None:
    for name in ("benchmark_load", "smoke_test"):
        sys.modules.pop(name, None)


@pytest.fixture
def bench(monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    yield import_benchmark_frame()
    forget_benchmark_modules()
