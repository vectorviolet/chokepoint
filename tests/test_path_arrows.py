"""The arrows along the enemies' path before the first round (#285)."""

import gc
from functools import partial

import pygame
import pytest
from pygame.math import Vector2
from pygamine import SaveStore

import app.game
from app.game import Game
from ui import path_arrows
from ui.path_arrows import (
    COUNT,
    PAUSE_MS,
    PULSE_MS,
    PULSE_STEPS,
    SPACING,
    SPEED,
    PathArrows,
    Route,
)
from util.constants import TICK_MS

# Right 1000 px, then down 1000 px.
CORNER = [Vector2(0, 100), Vector2(1000, 100), Vector2(1000, 1100)]


def ms(distance: float) -> float:
    """The real time the head of the group takes to go `distance`."""
    return distance / SPEED * 1000


def arrows(*routes, showing=lambda: True) -> PathArrows:
    return PathArrows(list(routes or [CORNER]), (2000, 2000), showing)


def heads(path: PathArrows) -> list:
    return [(tuple(p), angle) for p, angle in path.arrows()]


def test_a_route_is_measured_along_its_corners():
    route = Route(CORNER, (2000, 2000))

    assert route.length == 2000
    assert route.point(400) == Vector2(400, 100)
    assert route.point(1400) == Vector2(1000, 500)
    assert route.point(-50) == CORNER[0]
    assert route.point(2500) == CORNER[-1]


def test_a_repeated_point_is_skipped():
    route = Route([CORNER[0], CORNER[0], *CORNER[1:]], (2000, 2000))

    assert route.length == 2000
    assert route.angle(0) == 0


def test_an_arrow_turns_with_the_corner():
    route = Route(CORNER, (2000, 2000))

    assert route.angle(500) == 0
    assert route.angle(1000) == pytest.approx(45)
    assert route.angle(1500) == pytest.approx(90)


def test_the_group_leaves_the_entrance_one_arrow_after_another():
    path = arrows()
    assert [tuple(p) for p, _ in path.arrows()] == [(0, 100)]

    path.update(ms(2.5 * SPACING))

    assert [p.x for p, _ in path.arrows()] == pytest.approx(
        [2.5 * SPACING, 1.5 * SPACING, 0.5 * SPACING]
    )


def test_the_group_leaves_the_exit_then_waits_then_sets_out_again():
    path = arrows()
    gone = 2000 + (COUNT - 1) * SPACING
    assert path.cycle_ms == pytest.approx(ms(gone) + PAUSE_MS)

    path.update(ms(gone - SPACING / 2))
    assert len(path.arrows()) == 1  # the last one, short of the exit
    path.update(ms(SPACING))
    assert path.arrows() == []
    path.update(PAUSE_MS - ms(SPACING))
    assert path.arrows() == []
    path.update(ms(SPACING))  # into the next run
    assert path.arrows()


def test_every_route_has_its_own_stream():
    other = [Vector2(0, 900), Vector2(500, 900)]
    path = arrows(CORNER, other)

    path.update(ms(100))

    assert {round(p.y) for p, _ in path.arrows()} == {100, 900}
    assert path.cycle_ms == arrows().cycle_ms  # the longest route sets the pace


def test_nothing_moves_or_is_drawn_when_not_showing():
    path = arrows(showing=lambda: False)

    path.update(1000)
    path.draw(None, None)  # type: ignore[arg-type]  # it must not touch them

    assert path.clock_ms == 0


def rings_started(path: PathArrows) -> list[tuple]:
    """Where rings start to grow from now to the end of the cycle, in order."""
    step_ms = PULSE_MS / PULSE_STEPS
    started = []
    for _ in range(int((path.cycle_ms - path.clock_ms) // step_ms)):
        started += [tuple(at) for at, step in path.pulses() if step == 0]
        path.update(step_ms)
    return started


def test_a_ring_grows_at_the_entrance_and_one_at_the_exit_once_per_run():
    path = arrows()
    assert path.pulses() == [(CORNER[0], 0)]
    path.update(PULSE_MS / 2)
    assert path.pulses() == [(CORNER[0], PULSE_STEPS // 2)]
    path.update(PULSE_MS)
    assert path.pulses() == []

    path.update(ms(2000) - path.clock_ms + 1)
    assert [tuple(at) for at, _ in path.pulses()] == [(1000, 1100)]
    path.update(PULSE_MS)
    assert path.pulses() == []

    path.reset()
    assert rings_started(path) == [(0, 100), (1000, 1100)]


def test_a_route_from_off_the_map_is_ringed_where_it_is_first_and_last_seen():
    path = arrows([Vector2(-300, 100), Vector2(500, 100), Vector2(500, 2400)])
    route = path.routes[0]

    assert (route.first_seen, route.last_seen) == (300, 2700)
    path.update(ms(300) + 1)
    assert [tuple(at) for at, _ in path.pulses()] == [(0, 100)]
    path.update(ms(2400))
    assert [tuple(at) for at, _ in path.pulses()] == [(500, 2000)]


def test_reduce_flashing_leaves_the_rings_out():
    path = arrows()
    path.reduce_flashing = True

    assert path.pulses() == []
    assert path.arrows()


# ── in the game ─────────────────────────────────────────────────────────────


@pytest.fixture
def game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    g = Game()
    g.test_ticks = fake_ticks
    # Headless, the canvas is the dummy screen's: give it a real size.
    size = (1280, 720)
    g.window = pygame.Surface(size)
    g.set_size(size)
    g.on_canvas_resized(size)
    g._start_new_game()
    # The test's mouse rests in a corner: keep the camera on the entrance.
    g.set_toggle("edge_scroll", False)
    frame(g)
    yield g
    gc.collect()


def frame(g: Game, elapsed: float = 100) -> None:
    g.test_ticks["t"] += int(elapsed)
    g.update()


def drawn(g: Game) -> bool:
    """Whether the arrows change the picture of the battle."""
    surface = pygame.Surface(g.size)
    g._draw_battle(surface, g.camera)
    with_them = pygame.image.tobytes(surface, "RGB")
    real, g.path_arrows.draw = g.path_arrows.draw, lambda *_: None
    try:
        g._draw_battle(surface, g.camera)
    finally:
        g.path_arrows.draw = real
    return pygame.image.tobytes(surface, "RGB") != with_them


def test_a_new_game_shows_them_on_the_path_the_enemies_walk(game):
    assert [r.points for r in game.path_arrows.routes] == [game.tilemap.waypoints]
    for _ in range(3):
        frame(game)

    assert game.path_arrows.clock_ms > 0
    assert drawn(game)


def test_the_first_round_stops_them_for_good(game):
    frame(game)
    game._set_started(True)
    frame(game)
    clock = game.path_arrows.clock_ms

    assert not drawn(game)
    game._set_started(False)  # paused again
    frame(game)
    assert game.path_arrows.clock_ms == clock
    assert not drawn(game)


def test_a_later_round_waiting_to_start_has_none(game):
    game._set_started(True)
    frame(game, TICK_MS * 2)
    game.game_state.advance_level()
    game._set_started(False)

    assert not drawn(game)


@pytest.mark.parametrize("start", [False, True])
def test_a_loaded_run_shows_them_only_before_its_first_round(game, start):
    if start:
        game._set_started(True)
        frame(game)
        game._set_started(False)
    game._save_game()
    game._start_new_game()

    game._load_game()
    frame(game)

    assert drawn(game) is not start


def test_each_slot_keeps_its_own_state(game):
    game._save_game()  # slot 1: not started
    game.select_save_slot(2)
    game._start_new_game()
    game._set_started(True)
    frame(game)
    game._set_started(False)
    game._save_game()

    game.select_save_slot(1)
    game._load_game()
    assert drawn(game)
    game.select_save_slot(2)
    game._load_game()
    assert not drawn(game)


def test_entering_a_run_sets_the_group_out_from_the_entrance(game):
    for _ in range(10):
        frame(game)

    game._start_new_game()

    assert game.path_arrows.clock_ms == 0


def test_they_keep_running_while_a_tower_is_being_placed(game):
    game.tower_controller.buying_tower_type = 1
    clock = game.path_arrows.clock_ms

    frame(game)

    assert game.path_arrows.clock_ms > clock
    assert drawn(game)


def test_the_rings_stop_with_the_first_round(game, monkeypatch):
    rings = []
    real = path_arrows.pulse_image
    monkeypatch.setattr(
        path_arrows, "pulse_image", lambda *a: rings.append(a) or real(*a)
    )
    game.path_arrows.reset()
    assert drawn(game)
    assert rings

    rings.clear()
    game._set_started(True)
    frame(game)
    game.path_arrows.reset()

    assert not drawn(game)
    assert not rings


@pytest.mark.parametrize("on", [False, True])
def test_the_reduce_flashing_setting_reaches_the_rings(game, on):
    game.set_toggle("reduce_flashing", on)
    game.path_arrows.reset()

    assert bool(game.path_arrows.pulses()) is not on


def test_the_menu_demo_has_none(game, monkeypatch):
    calls = []
    monkeypatch.setattr(game.path_arrows, "draw", lambda *_: calls.append(1))

    game.menu_demo.draw(pygame.Surface(game.size))

    assert not calls


@pytest.mark.parametrize("scale", [0.5, 0.8, 1.0, 1.3, 2.0])
def test_every_zoom_draws_them_at_its_size_and_turns_each_once(
    game, monkeypatch, scale
):
    made = []
    real = path_arrows.arrow_image

    def counted(*args):
        made.append(args[1])
        return real(*args)

    monkeypatch.setattr(path_arrows, "arrow_image", counted)
    game.camera.scale = scale
    game.camera.center_on(game.tilemap.waypoints[0])
    for _ in range(3):
        frame(game)

    assert drawn(game)
    first = len(made)
    assert drawn(game)
    assert len(made) == first  # kept
    assert made == [pytest.approx(path_arrows.SIZE * scale)] * len(made)
