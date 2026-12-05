"""scripts/benchmark_frame.py (issue #188) runs every scene end to end at tiny
counts and never touches the real saves/ (not even from its child processes)."""

import importlib.util
import os
import sys
from pathlib import Path

import pygame
import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "benchmark_frame.py"
TINY = [
    "--light",
    "4x3",
    "--heavy",
    "8x6",
    "--sizes",
    "1920x1080",
    "--frames",
    "5",
    "--warmup",
    "1",
    "--runs",
    "1",
]


def _import_script():
    spec = importlib.util.spec_from_file_location("benchmark_frame", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _forget_script_modules() -> None:
    for name in ("benchmark_load", "smoke_test"):
        sys.modules.pop(name, None)


@pytest.fixture
def bench(monkeypatch):
    """The script as a module. Importing it edits sys.path, the SDL variables
    and sys.modules (benchmark_load, smoke_test); all are put back after."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    yield _import_script()
    _forget_script_modules()


@pytest.fixture
def real_saves(tmp_path):
    folder = tmp_path / "real_saves"
    folder.mkdir()
    (folder / "save.json").write_bytes(b'{"level": 7}')
    return folder


@pytest.mark.slow
def test_benchmark_times_every_scene_and_leaves_real_saves_unchanged(
    bench, real_saves, capsys
):
    before = bench.snapshot(real_saves)
    real_get_pos = pygame.mouse.get_pos

    results = bench.main([*TINY, "--real-saves", str(real_saves), "--profile", "buy"])

    assert bench.snapshot(real_saves) == before
    assert [r["scene"] for r in results] == ["menu", "game", "buy", "heavy"]
    assert all(r["mean"] > 0 and r["worst1"] >= r["mean"] for r in results)
    out = capsys.readouterr().out
    assert "| heavy | 1920x1080 |" in out
    assert "cProfile of scene 'buy'" in out
    # The buy scene fakes the mouse position; it must not leak out of the run.
    assert pygame.mouse.get_pos is real_get_pos


def test_a_measuring_process_that_writes_to_the_real_saves_fails(
    bench, real_saves, monkeypatch
):
    """The child checks the real saves folder itself (the parent's own check
    can't see what another process does)."""
    from contextlib import contextmanager

    @contextmanager
    def leaky_redirect():
        (real_saves / "save.json").write_bytes(b'{"level": 8}')
        yield real_saves

    monkeypatch.setattr(bench, "saves_redirected", leaky_redirect)
    with pytest.raises(SystemExit, match="changed the real"):
        bench.main(
            [
                *TINY,
                "--one",
                "--scenes",
                "menu",
                "--real-saves",
                str(real_saves),
            ]
        )


def test_real_display_keeps_the_users_video_driver(monkeypatch):
    """benchmark_load sets the dummy driver when imported; --real-display must
    not leave it set (machine_info prints the driver in use)."""
    monkeypatch.delenv("SDL_VIDEODRIVER", raising=False)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--real-display"])
    monkeypatch.setattr(sys, "path", list(sys.path))
    try:
        module = _import_script()
        assert "SDL_VIDEODRIVER" not in os.environ
        assert module.benchmark_load.machine_info().endswith("video driver: None")
    finally:
        _forget_script_modules()
