"""The line a run's enemy planes fly (#19): how it is drawn, that it is the run's and
is saved with it, and that planes come into view and leave without popping."""

import json
import math
import random
from collections import Counter

import pygame
import pytest
from pygame.math import Vector2

from app.game import Game
from gameplay.combat.enemy_factory import create_enemy
from gameplay.combat.wave_manager import PLANE_WAVES
from gameplay.flight_line import (
    FlightLine,
    check_min_length,
    line_rng,
    line_through,
    random_flight_line,
)

MAP = (3008, 2176)
LEAST = PLANE_WAVES.min_line


def lines(count=1000, seed=1):
    rng = random.Random(seed)
    return [random_flight_line(rng, MAP, LEAST) for _ in range(count)]


def heading_of(line) -> float:
    (x1, y1), (x2, y2) = line.start, line.end
    return math.degrees(math.atan2(y2 - y1, x2 - x1)) % 360


@pytest.fixture
def new_game(monkeypatch, fake_ticks):
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (400, 300))

    def make(seed=None):
        game = Game()
        if seed is not None:
            game.flight_rng = line_rng(seed)
        game._start_new_game()
        return game

    return make


# ── drawing one ──────────────────────────────────────────────────────────────


def test_a_line_is_never_short_and_goes_from_edge_to_edge(new_game):
    game = new_game()
    assert MAP == (game.tilemap.map_width, game.tilemap.map_height)
    for line in lines():
        assert line.length >= 2000
        for x, y in (line.start, line.end):
            assert 0 <= x <= MAP[0] and 0 <= y <= MAP[1]
            assert min(x, y, MAP[0] - x, MAP[1] - y) == pytest.approx(0, abs=1e-6)


def test_lines_go_every_way_and_lie_everywhere():
    drawn = lines()
    sectors = Counter(int((heading_of(line) + 22.5) % 360 // 45) for line in drawn)
    assert len(sectors) == 8 and min(sectors.values()) > 50  # of 125 if even
    headings = {round(heading_of(line)) % 360 for line in drawn}
    assert {0, 90, 180, 270} <= headings
    # Left, middle and right of the map; upper, middle and lower part.
    middles = [Vector2(line.start).lerp(line.end, 0.5) for line in drawn]
    upright = [m.x for m, line in zip(middles, drawn) if heading_of(line) % 180 == 90]
    level = [m.y for m, line in zip(middles, drawn) if heading_of(line) % 180 < 1]
    assert min(upright) < MAP[0] / 4 and max(upright) > MAP[0] * 3 / 4
    assert min(level) < MAP[1] / 4 and max(level) > MAP[1] * 3 / 4
    assert min(level) >= 64 and max(level) <= MAP[1] - 64  # not along the edge


def test_the_same_seed_draws_the_same_line():
    a, b, c = (random_flight_line(line_rng(s), MAP, LEAST) for s in (5, 5, 6))
    assert a == b != c


def test_a_minimum_hard_to_meet_ends_with_the_corner_to_corner_line():
    longest = math.hypot(*MAP)
    line = random_flight_line(random.Random(1), MAP, longest)
    assert line.length == longest


def test_a_minimum_longer_than_the_map_is_refused(monkeypatch):
    with pytest.raises(ValueError, match="min_line"):
        random_flight_line(random.Random(1), MAP, 4000)
    with pytest.raises(ValueError, match="min_line"):
        check_min_length(4000, MAP)
    monkeypatch.setattr(
        "app.game.check_min_length", lambda least, size: check_min_length(4000, size)
    )
    with pytest.raises(ValueError, match="min_line"):  # at the start, not in a run
        Game()


# ── the run's ────────────────────────────────────────────────────────────────


def test_each_new_run_has_a_new_line_and_arrows_on_it(new_game):
    game = new_game()
    seen = [game.game_state.flight_line]
    for _ in range(3):
        game._start_new_game()
        seen.append(game.game_state.flight_line)
        (route,) = game.flight_arrows.routes
        assert route.points == seen[-1].points
    assert len(set(seen)) == 4


def test_the_line_stays_from_wave_to_wave(new_game):
    game = new_game()
    line = game.game_state.flight_line
    game.game_state.is_started = True
    for wave in range(14, 20):
        game.game_state.level = wave
        game._tick()
    assert game.game_state.flight_line is line


@pytest.mark.parametrize("seed", [70, 72, 74, 75, 78, 80])
def test_a_plane_comes_and_goes_out_of_sight_of_the_map(new_game, seed):
    """Nothing of its picture or its shadow lies on the map at either end of its
    flight, and both of them do on the way."""
    game = new_game(seed)
    route = game.game_state.flight_line.route
    plane = create_enemy(1, 7, 1, route, game.assets)

    def seen():
        on_map = pygame.Rect(0, 0, *MAP)
        for image, center in (
            (plane.image, plane.position),
            (plane.shadow_image, shadow_of(plane)),
        ):
            box = image.get_bounding_rect()
            box.topleft = Vector2(box.topleft) + center - Vector2(image.get_size()) / 2
            yield bool(box.colliderect(on_map))

    for end, expected in ((0, False), (0.5, True), (1, False)):
        plane.position = route[0].lerp(route[1], end)
        assert list(seen()) == [expected, expected], end


def shadow_of(plane) -> Vector2:
    from gameplay.plane_shadow import shadow_center

    return shadow_center(plane.position, plane._shadow)


def test_zoomed_out_a_plane_shows_only_over_the_map(new_game):
    game = new_game()
    game.camera.scale = game.size[1] / MAP[1]  # the whole map, bars beside it
    game.camera.center_on((MAP[0] / 2, MAP[1] / 2))
    line = line_through(Vector2(1500, 1000), 180, MAP)  # in from the right
    plane = create_enemy(1, 7, 1, line.route, game.assets)
    edge = round(game.camera.world_to_screen((MAP[0], 0))[0])
    assert edge < game.size[0] - 30

    def picture(position):
        game.enemies[:] = [plane] if position else []
        plane.position = Vector2(position or (0, 0))
        plane.rect.center = plane.position
        surface = pygame.Surface(game.size)
        game._draw_battle(surface, game.camera)
        return pygame.surfarray.array3d(surface)

    empty = picture(None)
    start = Vector2(line.start)
    coming = (picture(start - (10, 0)) != empty).any(axis=2)
    assert coming[:edge].any() and not coming[edge + 1 :].any()


def test_a_plane_beside_the_map_has_no_hp_bar(new_game, monkeypatch):
    game = new_game()
    line = line_through(Vector2(1500, 1000), 180, MAP)
    plane = create_enemy(1, 7, 1, line.route, game.assets)
    plane.hp -= 1
    game.enemies[:] = [plane]
    bars = []
    monkeypatch.setattr(
        "ui.hp_bar.draw", lambda surface, camera, at, *_, **__: bars.append(at.x)
    )
    for x in (MAP[0] + 30, MAP[0] - 10):
        plane.position = Vector2(x, 1000)
        game._draw_battle(pygame.Surface(game.size), game.camera)
    assert bars == [MAP[0] - 10]


# ── saves ────────────────────────────────────────────────────────────────────


def saved(game) -> dict:
    game._save_game()
    return json.loads(game.save_store.path.read_text(encoding="utf-8"))


def load(game, data) -> None:
    game.save_store.path.parent.mkdir(parents=True, exist_ok=True)
    game.save_store.path.write_text(json.dumps(data), encoding="utf-8")
    game._load_game()


@pytest.mark.parametrize("seed", range(4))
def test_a_loaded_run_keeps_its_line_exactly(new_game, seed):
    game = new_game(seed)
    line = game.game_state.flight_line
    data = saved(game)
    assert data["flight_line"] == [list(line.start), list(line.end)]
    other = new_game()
    load(other, data)
    assert other.game_state.flight_line == line
    assert other.game_state.flight_line.route == line.route
    assert other.flight_arrows.routes[0].points == line.points
    assert saved(other)["flight_line"] == data["flight_line"]


def test_a_save_without_a_line_gets_one_and_keeps_it(new_game, caplog):
    game = new_game()
    data = saved(game)
    del data["flight_line"]
    load(game, data)
    line = game.game_state.flight_line
    assert line.length >= LEAST
    assert not caplog.records  # an older save is nothing to warn about
    game._load_game()
    assert game.game_state.flight_line != line  # not saved yet
    line = game.game_state.flight_line
    again = saved(game)
    game._load_game()
    assert game.game_state.flight_line == line
    assert again["flight_line"] == line.to_save()


@pytest.mark.parametrize(
    "broken",
    [
        5,
        "ab",
        [],
        {},
        [[0, 5]],
        [[0, 5], [3008]],
        [[0, 5], [3008, "5"]],
        [[0, 5], [3008, None]],
        [[0, True], [3008, 5]],
        [[0, 5], [3008, float("nan")]],
        [[0, 5], [float("inf"), 5]],
        [[0, 5], [10**400, 5]],
        [[0, 5], [0, 5]],  # no length
        [[0, 5], [0, 40]],  # next to none
        [[0, 5], [1500, 900]],  # ends in the middle
        [[0, 5], [3100, 5]],  # off the map
        [[-90, 0], [3008, 5]],
    ],
)
def test_a_broken_line_is_replaced_and_the_run_loads(new_game, caplog, broken):
    game = new_game()
    game.game_state.money = 1234
    data = saved(game)
    data["flight_line"] = broken
    data["enemies"] = [
        dict(id=1, enemy_type=7, position=[900.0, 900.0], hp=9, waypoint_index=1)
    ]
    load(game, data)
    line = game.game_state.flight_line
    assert line.length >= LEAST
    assert game.game_state.money == 1234
    assert "flight line" in caplog.text
    (plane,) = game.enemies  # a plane on the way makes for the new line's end
    assert plane.position == (900, 900)
    assert plane.waypoints == line.route


def test_the_line_through_a_point_passes_it():
    for angle in range(0, 360, 5):
        line = line_through(Vector2(1000, 700), angle, MAP)
        away = (Vector2(1000, 700) - line.start).cross(
            (Vector2(line.end) - line.start).normalize()
        )
        assert abs(away) < 1e-6
        assert heading_of(line) == pytest.approx(angle, abs=1e-6)
        assert FlightLine.from_save(line.to_save(), MAP) == line
