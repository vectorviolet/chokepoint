"""Deterministic per-frame work budgets (issue #188).

Frame time itself is too noisy to assert in CI, but the costly operations a
frame runs are countable: in a steady game frame and a steady buy-mode frame
(after warm-up), count font renders, font and surface creations, transforms
and runtime-Protocol isinstance checks (via sys.monitoring) and fail when one
goes over its budget. The budgets come from the counts measured when they were
written (2026-12-05, 30 enemies x 20 towers, seed 12, 100 frames after 120
warm-up), with room for the game's own randomness. A count that can't be zero
says why next to its budget.
"""

import collections
import sys

import pygame
import pytest

# Taken at import, before any scene can replace it.
REAL_GET_POS = pygame.mouse.get_pos
FRAMES = 100
WARMUP = 120

mon = sys.monitoring
TRANSFORMS = {
    getattr(pygame.transform, name)
    for name in (
        "rotate",
        "scale",
        "scale_by",
        "smoothscale",
        "smoothscale_by",
        "rotozoom",
    )
}


class WorkCounter:
    """Counts the costly calls made while it is active."""

    def __init__(self) -> None:
        self.counts: collections.Counter[str] = collections.Counter()

    def _on_call(self, code, offset, callable_, arg0) -> None:
        if callable_ is pygame.font.Font or callable_ is pygame.font.SysFont:
            self.counts["font_created"] += 1
        elif callable_ is pygame.Surface:
            self.counts["surface_created"] += 1
        elif callable_ in TRANSFORMS:
            self.counts["transform_" + callable_.__name__] += 1
        elif getattr(callable_, "__name__", None) == "render":
            # A method call reports the method and its instance as arg0; a
            # bound method carries the instance itself.
            owner = getattr(callable_, "__self__", None) or arg0
            if isinstance(owner, pygame.font.Font):
                self.counts["font_render"] += 1

    def _on_start(self, code, offset) -> None:
        # typing's runtime-Protocol isinstance(): ~40% of a heavy frame once.
        if code.co_name == "__instancecheck__" and code.co_filename.endswith(
            "typing.py"
        ):
            self.counts["protocol_isinstance"] += 1

    def __enter__(self) -> "WorkCounter":
        mon.use_tool_id(mon.PROFILER_ID, "frame-work")
        mon.register_callback(mon.PROFILER_ID, mon.events.CALL, self._on_call)
        mon.register_callback(mon.PROFILER_ID, mon.events.PY_START, self._on_start)
        return self

    def active(self, on: bool) -> None:
        events = mon.events.CALL | mon.events.PY_START if on else 0
        mon.set_events(mon.PROFILER_ID, events)

    def __exit__(self, *exc) -> None:
        mon.set_events(mon.PROFILER_ID, 0)
        mon.register_callback(mon.PROFILER_ID, mon.events.CALL, None)
        mon.register_callback(mon.PROFILER_ID, mon.events.PY_START, None)
        mon.free_tool_id(mon.PROFILER_ID)


def frame_work(bench, scene: str) -> collections.Counter:
    with (
        bench.saves_redirected(),
        bench.scene(scene, (1920, 1080), 12) as (game, between_frames),
    ):
        for _ in range(WARMUP):
            between_frames()
            game._frame()
        with WorkCounter() as counter:
            for _ in range(FRAMES):
                counter.active(False)  # the scenario's top-up is not the game
                between_frames()
                counter.active(True)
                game._frame()
        return counter.counts


@pytest.fixture(scope="module")
def steady_counts():
    """{scene: counts}, measured once for the tests below."""
    import os

    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    from conftest import forget_benchmark_modules, import_benchmark_frame

    saved_path = list(sys.path)
    real_get_pos = pygame.mouse.get_pos
    bench = import_benchmark_frame()
    try:
        yield {scene: frame_work(bench, scene) for scene in ("game", "buy")}
    finally:
        pygame.mouse.get_pos = real_get_pos  # whatever happened above
        sys.path[:] = saved_path
        forget_benchmark_modules()


@pytest.mark.parametrize("scene", ["game", "buy"])
def test_a_steady_frame_creates_no_fonts_and_renders_no_text(steady_counts, scene):
    counts = steady_counts[scene]
    assert counts["font_created"] == 0
    # The tower shortcut digits (1-4) were rendered every frame.
    assert counts["font_render"] == 0


@pytest.mark.parametrize("scene", ["game", "buy"])
def test_the_battle_loop_makes_no_runtime_protocol_isinstance_checks(
    steady_counts, scene
):
    assert steady_counts[scene]["protocol_isinstance"] == 0


@pytest.mark.parametrize("scene", ["game", "buy"])
def test_a_steady_frame_allocates_few_surfaces(steady_counts, scene):
    # Not zero: a bomb's explosion builds its frames when it lands (measured
    # 0.2 a frame). The buy scene's range ring comes from a cache, so it
    # measures the same. One surface per frame would be a regression.
    assert steady_counts[scene]["surface_created"] <= FRAMES * 0.5


@pytest.mark.parametrize("scene", ["game", "buy"])
def test_a_steady_frame_rotates_and_scales_few_sprites(steady_counts, scene):
    counts = steady_counts[scene]
    # Not zero: a homing shell turns to its target every tick it flies, and an
    # enemy turns at each corner of the path (measured 2.7 a frame). A tank
    # re-rotating its turret every tick used to add 2.
    assert counts["transform_rotate"] <= FRAMES * 3.5
    # Bomb explosions are scaled once as they start (measured 0.3 a frame).
    assert counts["transform_smoothscale"] <= FRAMES * 0.8
    assert counts["transform_scale"] == 0


def test_measuring_the_buy_scene_leaves_the_real_mouse_position_alone(steady_counts):
    # The buy scene fakes pygame.mouse.get_pos; later tests must see the real one.
    assert pygame.mouse.get_pos is REAL_GET_POS
