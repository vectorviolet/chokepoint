"""scripts/benchmark_frame.py (issue #188) runs every scene end to end at tiny
counts and, like the smoke test, never touches the real saves/."""

import importlib.util
from pathlib import Path

import pygame
import pytest

from pygamine import SaveStore

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "benchmark_frame.py"


def _load_benchmark():
    spec = importlib.util.spec_from_file_location("benchmark_frame", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.slow
def test_benchmark_times_every_scene_and_leaves_real_saves_unchanged(
    tmp_path, monkeypatch, capsys
):
    bench = _load_benchmark()
    sentinel = tmp_path / "real_saves"
    monkeypatch.setattr(SaveStore.__init__, "__defaults__", (str(sentinel),))
    sentinel.mkdir()
    (sentinel / "save.json").write_bytes(b'{"level": 7}')
    before = bench.snapshot(sentinel)
    monkeypatch.setattr(bench, "REAL_SAVES", sentinel)
    monkeypatch.setattr(bench, "SCENES", dict(bench.SCENES))
    real_get_pos = pygame.mouse.get_pos

    results = bench.main(
        [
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
            "--profile",
            "buy",
        ]
    )

    assert bench.snapshot(sentinel) == before
    assert [r["scene"] for r in results] == ["menu", "game", "buy", "heavy"]
    assert all(r["mean"] > 0 and r["worst1"] >= r["mean"] for r in results)
    out = capsys.readouterr().out
    assert "| heavy | 1920x1080 |" in out
    assert "cProfile of scene 'buy'" in out
    # The buy scene fakes the mouse position; it must not leak out of the run.
    assert pygame.mouse.get_pos is real_get_pos
