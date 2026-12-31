"""scripts/benchmark_frame.py (issue #188) runs every scene end to end at tiny
counts and never touches the real saves/ (not even from its child processes)."""

import os
import sys

import pygame
import pytest

from conftest import (
    BENCHMARK_FRAME_SCRIPT,
    forget_benchmark_modules,
    import_benchmark_frame,
)

DUMMY_SCREEN = (1024, 768)  # SDL's dummy driver reports this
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
    assert [r["scene"] for r in results] == [
        "menu",
        "game",
        "buy",
        "heavy",
        "select",
        "full",
        "full_out",
        "launchers",
    ]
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


@pytest.mark.parametrize("size", [(1920, 1080), (1280, 720)])
def test_a_scene_is_measured_at_the_size_asked_for(bench, monkeypatch, size):
    """#266: on the dummy driver's 1024x768 screen neither size fits a window."""
    monkeypatch.setattr("pygamine.app.display.query_screen_size", lambda: DUMMY_SCREEN)
    with bench.saves_redirected(), bench.scene("menu", size, 12) as (game, _):
        assert game.window.get_size() == size


def test_the_load_benchmark_measures_the_documented_size(bench, monkeypatch):
    monkeypatch.setattr("pygamine.app.display.query_screen_size", lambda: DUMMY_SCREEN)
    with bench.saves_redirected():
        game = bench.benchmark_load.build_game(speed=1, zoom="1")
        assert game.window.get_size() == (1920, 1080)


def test_a_real_screen_too_small_for_the_size_is_an_error(bench, monkeypatch):
    """Nothing is faked with a real display: a window that doesn't fit fails
    instead of being measured smaller."""
    monkeypatch.setattr("pygamine.app.display.query_screen_size", lambda: DUMMY_SCREEN)
    monkeypatch.setenv("SDL_VIDEODRIVER", "windows")  # pygame stays on the dummy one
    with (
        bench.saves_redirected(),
        pytest.raises(RuntimeError, match="not \\(1920, 1080\\)"),
    ):
        bench.benchmark_load.build_game(speed=1, zoom="1")


def test_real_display_keeps_the_users_video_driver(monkeypatch):
    """benchmark_load sets the dummy driver when imported; --real-display must
    not leave it set (machine_info prints the driver in use)."""
    monkeypatch.delenv("SDL_VIDEODRIVER", raising=False)
    monkeypatch.setattr(sys, "argv", [str(BENCHMARK_FRAME_SCRIPT), "--real-display"])
    monkeypatch.setattr(sys, "path", list(sys.path))
    try:
        module = import_benchmark_frame()
        assert "SDL_VIDEODRIVER" not in os.environ
        assert module.benchmark_load.machine_info().endswith("video driver: None")
    finally:
        forget_benchmark_modules()


def test_ceilings_fail_a_scene_that_is_too_slow_and_are_checked_up_front(
    bench, real_saves
):
    args = [*TINY, "--real-saves", str(real_saves), "--scenes", "menu"]

    with pytest.raises(SystemExit, match="menu 1920x1080: mean .* ceiling 0.0001"):
        bench.main([*args, "--ceilings", "menu=0.0001"])
    assert bench.main([*args, "--ceilings", "menu=100000"])  # passes
    for bad in ("menu", "menu=abc", "menu=0", "heavy=5", "=3", "menu=nan", "menu=inf"):
        with pytest.raises(SystemExit, match="bad --ceilings entry"):
            bench.main([*args, "--ceilings", bad])
