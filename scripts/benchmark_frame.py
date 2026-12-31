"""Frame-time benchmark (issue #188): does the game hold the refresh rate?

Times the WHOLE real frame (`Application._frame()`: input, update, draw, mouse,
notices, present) in eight scenes and prints one table row each, with the
average and the worst 1% in ms, against the budget of one 165 Hz frame
(1000 / 165 = 6.06 ms):

- menu:  the main menu (animated demo battle behind it)
- game:  a game in progress, nothing selected (30 enemies, 20 towers)
- buy:   the same, placing a tower (range ring and grid overlay)
- heavy: a late wave (300 enemies, 150 towers, at max level)
- select: the same, with every tile of the map selected and the area menu open
- full:  a heavy cannon at max level on every build tile (over 1,000), 30
         enemies too tough to die, speed x4 (issue #303)
- full_out: the same, zoomed out as far as it goes
- launchers: as full, with missile launchers at max level (issue #305)

Run from the repo root (headless; add --real-display on a desktop to include
the cost of presenting to a real window: each size must then be the screen's
own, measured fullscreen, or a window that fits it):

    SDL_AUDIODRIVER=dummy uv run python scripts/benchmark_frame.py
    SDL_AUDIODRIVER=dummy uv run python scripts/benchmark_frame.py --profile heavy

Method: the frame cap is switched off and the game's frame clock is pinned to
one fixed tick (TICK_MS) per frame, which is what the game does at exactly 165
FPS. So every measured frame is one tick plus one draw, however fast the
machine, and runs are comparable. Enemies and towers come from
benchmark_load.LoadScenario (seeded), topped up between frames outside the
timed section. Saves go to a temporary folder (smoke_test.saves_redirected())
and the script fails if the real saves/ changed.
"""

from __future__ import annotations

import argparse
import cProfile
import gc
import io
import json
import math
import os
import pstats
import random
import statistics
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

REAL_DISPLAY = "--real-display" in sys.argv
_video_driver = os.environ.get("SDL_VIDEODRIVER")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, "src")
sys.path.insert(0, "src/pygamine")

import pygame  # noqa: E402

import benchmark_load  # noqa: E402
from domain.game_state import CANNON_TYPE, MISSILE_TYPE  # noqa: E402
from gameplay.area import Area  # noqa: E402
from smoke_test import REAL_SAVES, saves_redirected, snapshot  # noqa: E402
from util.constants import TICK_MS  # noqa: E402

if TYPE_CHECKING:
    from app.game import Game

# benchmark_load sets the dummy video driver when it is imported; with
# --real-display put back what the user had (nothing: SDL picks the display).
if REAL_DISPLAY:
    if _video_driver is None:
        os.environ.pop("SDL_VIDEODRIVER", None)
    else:
        os.environ["SDL_VIDEODRIVER"] = _video_driver
else:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

# Scene -> (enemies, towers), None for the menu. main() overrides them from
# --light and --heavy.
SCENES: dict[str, tuple[int, int | None] | None] = {
    "menu": None,
    "game": (30, 20),
    "buy": (30, 20),
    "heavy": (300, 150),
    "select": (300, 150),
    "full": (30, None),  # None: a tower on every build tile
    "full_out": (30, None),
    "launchers": (30, None),
}
FULL_HP_SCALE = 10**6  # nothing dies: the count stays, every cannon keeps firing
# The mouse hovers here while placing a tower (logical canvas, over the map).
BUY_MOUSE = (900, 500)


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * len(ordered)) - 1))
    return ordered[index]


def worst_one_percent(values: list[float]) -> float:
    """Mean of the slowest 1% of frames (at least one frame)."""
    count = max(1, len(values) // 100)
    return statistics.fmean(sorted(values)[-count:])


@contextmanager
def scene(
    name: str, size: tuple[int, int], seed: int
) -> Iterator[tuple[Game, Callable[[], None]]]:
    """A Game set up for the scene, and a hook to run between frames. The buy
    scene fakes the mouse position (pygame.mouse.get_pos); it is put back on
    exit."""
    real_get_pos = pygame.mouse.get_pos
    try:
        yield _build_scene(name, size, seed)
    finally:
        pygame.mouse.get_pos = real_get_pos


def _build_scene(
    name: str, size: tuple[int, int], seed: int
) -> tuple[Game, Callable[[], None]]:
    full = name in ("full", "full_out", "launchers")
    game = benchmark_load.build_game(
        speed=4 if full else 1, zoom="fit" if name == "full_out" else "1", size=size
    )
    game.set_fps_limit(None)  # no frame cap, whatever the Frame rate setting says
    game._elapsed_frame_ms = lambda: TICK_MS  # one tick per frame, as at 165 FPS
    load = SCENES[name]
    if load is None:
        game.panel_manager.current_panel = "main_menu"
        return game, lambda: None
    if full:
        kind = MISSILE_TYPE if name == "launchers" else CANNON_TYPE
        scenario = benchmark_load.LoadScenario(
            game, *load, seed, tower_types=(kind,), hp_scale=FULL_HP_SCALE
        )
        # Loaded at random moments, or they would all fire in the same tick.
        rng = random.Random(seed)
        for tower in game.towers:
            tower.last_reload_time = -rng.uniform(0, tower.speed)
        return game, scenario.top_up
    scenario = benchmark_load.LoadScenario(game, *load, seed)
    if name == "buy":
        game.game_state.is_started = True
        game.tower_controller.buying_tower_type = 1
        pygame.mouse.get_pos = lambda: BUY_MOUSE  # type: ignore[assignment]
    if name == "select":
        rows, cols = game.tower_controller.grid_size
        game.game_state.selected_area = Area((0, 0), (rows - 1, cols - 1))
    return game, scenario.top_up


def run_scene(
    name: str,
    size: tuple[int, int],
    frames: int,
    warmup: int,
    seed: int,
    profiler: cProfile.Profile | None = None,
) -> dict:
    gc.collect()  # the previous row's game must not slow this one down
    with scene(name, size, seed) as (game, between_frames):
        return _time_frames(game, between_frames, name, size, frames, warmup, profiler)


def _time_frames(game, between_frames, name, size, frames, warmup, profiler) -> dict:
    perf = time.perf_counter
    times: list[float] = []
    for frame in range(warmup + frames):
        between_frames()
        measured = frame >= warmup
        if profiler and measured:
            profiler.enable()
        start = perf()
        game._frame()
        elapsed = perf() - start
        if profiler and measured:
            profiler.disable()
        if measured:
            times.append(elapsed * 1000)
    return {
        "scene": name,
        "size": f"{size[0]}x{size[1]}",
        "mean": statistics.fmean(times),
        "p99": percentile(times, 99),
        "worst1": worst_one_percent(times),
        "max": max(times),
    }


HEADER = "| scene | window | mean | p99 | worst 1% | max | vs budget |"
BUDGET_MS = TICK_MS
RESULT_PREFIX = "RESULT "
CHILD_TIMEOUT_S = 600  # one row takes about 10 s even for the heavy scene


def format_row(r: dict) -> str:
    verdict = "ok" if r["worst1"] <= BUDGET_MS else "over"
    return (
        f"| {r['scene']} | {r['size']} | {r['mean']:.2f} | {r['p99']:.2f} "
        f"| {r['worst1']:.2f} | {r['max']:.2f} | {verdict} |"
    )


def print_profile(profiler: cProfile.Profile, scene: str) -> None:
    root = str(Path.cwd()) + os.sep
    for key in ("tottime", "cumulative"):
        out = io.StringIO()
        pstats.Stats(profiler, stream=out).sort_stats(key).print_stats(25)
        print(f"\ncProfile of scene {scene!r} (profiler overhead included), by {key}:")
        print(out.getvalue().replace(root, ""))


def parse_ceilings(text: str, scenes: list[str]) -> dict[str, float]:
    """`game=15,heavy=80` as {scene: ms}; a scene that isn't measured, a
    malformed pair or a number that is not finite and above 0 is an error (checked up front)."""
    ceilings: dict[str, float] = {}
    for item in filter(None, text.split(",")):
        scene, sep, value = item.partition("=")
        try:
            limit = float(value)
        except ValueError:
            limit = 0.0
        # nan and inf parse as floats; nan > anything is False, so it would
        # never fail, and inf never fails either.
        if not sep or scene not in scenes or not math.isfinite(limit) or limit <= 0:
            raise SystemExit(
                f"bad --ceilings entry {item!r}: use SCENE=MS for a scene in "
                f"{scenes}, MS above 0"
            )
        ceilings[scene] = limit
    return ceilings


def parse_size(text: str) -> tuple[int, int]:
    width, height = text.lower().split("x")
    return int(width), int(height)


def run_in_fresh_process(scene: str, size: tuple[int, int], args) -> dict:
    """One measurement in its own Python process, so no row can affect another
    (a Game() leaves pygame's display, mixer and caches behind). Checked in
    #188: a second Game() in one process is within noise of the first, no
    state grows over a long run or across menu -> new game cycles."""
    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--one",
        "--scenes",
        scene,
        "--sizes",
        f"{size[0]}x{size[1]}",
        "--light",
        args.light,
        "--heavy",
        args.heavy,
        "--frames",
        str(args.frames),
        "--warmup",
        str(args.warmup),
        "--seed",
        str(args.seed),
    ]
    if args.real_display:
        command.append("--real-display")
    command += ["--real-saves", args.real_saves]
    try:
        done = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=CHILD_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        raise SystemExit(
            f"{scene} {size}: no result after {CHILD_TIMEOUT_S} s"
        ) from None
    for line in done.stdout.splitlines():
        if line.startswith(RESULT_PREFIX):
            return json.loads(line[len(RESULT_PREFIX) :])
    raise SystemExit(
        f"{scene} {size}: the measuring process failed "
        f"(exit code {done.returncode}):\n{done.stderr}"
    )


def main(argv: list[str] | None = None) -> list[dict]:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--scenes", default=",".join(SCENES))
    parser.add_argument("--light", default="30x20", help="enemies x towers: game, buy")
    parser.add_argument(
        "--heavy", default="300x150", help="enemies x towers: heavy, select"
    )
    parser.add_argument("--sizes", default="1920x1080,1280x720")
    parser.add_argument("--frames", type=int, default=600)
    parser.add_argument(
        "--runs", type=int, default=3, help="repeats per row; the median run is shown"
    )
    parser.add_argument("--warmup", type=int, default=60)
    parser.add_argument("--seed", type=int, default=12)
    parser.add_argument(
        "--real-display",
        action="store_true",
        help="use the real video driver (presenting to a window), not the dummy one",
    )
    parser.add_argument(
        "--profile",
        choices=list(SCENES),
        help="also cProfile this scene (first size) in a separate run",
    )
    parser.add_argument(
        "--real-saves",
        default=str(REAL_SAVES),
        help=argparse.SUPPRESS,  # the saves folder that must stay unchanged (tests)
    )
    parser.add_argument(
        "--ceilings",
        default="",
        help="SCENE=MS,... fail (exit 1) if a scene's mean frame time is above its "
        "ceiling in any window size, e.g. game=15,heavy=80 (CI's loose check)",
    )
    parser.add_argument("--one", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    SCENES["game"] = SCENES["buy"] = parse_size(args.light)
    SCENES["heavy"] = SCENES["select"] = parse_size(args.heavy)
    real_saves = Path(args.real_saves)
    before = snapshot(real_saves)
    if args.one:  # the child process of run_in_fresh_process()
        with saves_redirected():
            result = run_scene(
                args.scenes, parse_size(args.sizes), args.frames, args.warmup, args.seed
            )
        if snapshot(real_saves) != before:
            raise SystemExit(f"Benchmark FAILED: it changed the real {real_saves}/")
        print(RESULT_PREFIX + json.dumps(result))
        return [result]
    scenes = args.scenes.split(",")
    for scene in scenes:
        if scene not in SCENES:
            raise SystemExit(f"unknown scene {scene!r}; choose from {list(SCENES)}")
    sizes = [parse_size(s) for s in args.sizes.split(",")]
    ceilings = parse_ceilings(args.ceilings, scenes)

    results = []
    with saves_redirected():
        print(benchmark_load.machine_info())
        print(
            f"budget {BUDGET_MS:.2f} ms (165 Hz), frames={args.frames} "
            f"(+{args.warmup} warm-up) x {args.runs} runs, seed={args.seed}; times in ms\n"
        )
        print(HEADER)
        print("|---|---|---:|---:|---:|---:|---|")
        for size in sizes:
            for scene in scenes:
                runs = sorted(
                    (run_in_fresh_process(scene, size, args) for _ in range(args.runs)),
                    key=lambda r: r["mean"],
                )
                result = runs[len(runs) // 2]  # the median run: this PC is noisy
                results.append(result)
                print(format_row(result), flush=True)
        if args.profile:
            profiler = cProfile.Profile()
            run_scene(
                args.profile, sizes[0], args.frames, args.warmup, args.seed, profiler
            )
            print_profile(profiler, args.profile)
    if snapshot(real_saves) != before:
        raise SystemExit(f"Benchmark FAILED: it changed the real {real_saves}/")
    over = [
        f"{r['scene']} {r['size']}: mean {r['mean']:.2f} ms > ceiling "
        f"{ceilings[r['scene']]:g} ms"
        for r in results
        if r["scene"] in ceilings and r["mean"] > ceilings[r["scene"]]
    ]
    if over:
        raise SystemExit("Frame time above its ceiling:\n" + "\n".join(over))
    return results


if __name__ == "__main__":
    main()
