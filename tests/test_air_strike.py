"""The air strike skill (#16, #281): unlocking, aiming, launching, the cooldown,
the upgrade panel, the HUD and saves, through real events on a real Game(), on
the desktop and in the fake browser. Saves go to a temporary folder (conftest)."""

import gc
import logging
from functools import partial
from itertools import pairwise

import pygame
import pytest
import yaml
from pygame.math import Vector2
from pygamine import SaveStore
from pygamine.util.localization import set_language

import app.game
from app.game import Game
from domain.air_strike import TRACKS
from gameplay.combat.enemy_factory import create_enemy
from gameplay.towers import PLANE_TYPE, PlaneTower, TowerFactory
from ui.skill_bar import (
    AIM_RIM,
    DARK,
    DARK_LIT,
    GRAY,
    GREEN_LIT,
    RIM,
    RING_DIM,
    RING_WIDTH,
)
from ui.strike_aim import ARROW_SIZE, ARROW_SPACING, ARROW_SPEED, StrikeAim
from util.constants import HALF_TILE, TICK_MS, TILE_SIZE

KEY, UPGRADES_KEY = pygame.K_4, pygame.K_u
MONEY = 20_000


@pytest.fixture
def new_game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    mouse = {"pos": (0, 0)}
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: mouse["pos"])

    def make():
        g = Game()
        g.test_mouse = mouse
        g.test_ticks = fake_ticks
        g.played = []
        monkeypatch.setattr(g.audio, "play_sfx", g.played.append)
        return g

    yield make
    # A Game is full of reference cycles and large surfaces: free them now, so
    # this file's many games don't pile up on a small machine.
    gc.collect()


def started(g, money=MONEY) -> Game:
    """A run with no wave spawning."""
    g._start_new_game()
    g.wave_manager._current_level = g.game_state.level
    gs = g.game_state
    if money > gs.money:
        gs.increase_money(money - gs.money)
    else:
        gs.decrease_money(gs.money - money)
    g.towers.clear()
    g.enemies.clear()
    frame(g)
    return g


@pytest.fixture(params=["desktop", "web"])
def game(request, new_game):
    if request.param == "web":
        request.getfixturevalue("browser")
    return started(new_game())


def resize(game, size):
    """A canvas of exactly `size`: headless, set_resolution() gives the dummy
    screen's."""
    game.window = pygame.Surface(size)
    game.set_size(size)
    game.on_canvas_resized(size)
    assert game.size == size


def press(game, pos, kind=pygame.MOUSEBUTTONDOWN):
    move(game, pos)
    game.handle_event(pygame.event.Event(kind, button=1, pos=game.test_mouse["pos"]))
    frame(game)


def release(game, pos):
    press(game, pos, pygame.MOUSEBUTTONUP)


def frame(game, ms=0):
    game.test_ticks["t"] += ms
    game.update()


def move(game, pos):
    pos = (round(pos[0]), round(pos[1]))
    game.test_mouse["pos"] = pos
    game.handle_event(
        pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0))
    )
    frame(game)


def click(game, pos, button=1):
    move(game, pos)
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(
            pygame.event.Event(kind, button=button, pos=game.test_mouse["pos"])
        )
    frame(game)


def tap(game, key):
    for kind in (pygame.KEYDOWN, pygame.KEYUP):
        game.handle_event(
            pygame.event.Event(kind, key=key, mod=0, unicode="", scancode=0)
        )
    frame(game)


def wheel(game, y):
    game.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=y))
    frame(game)


def map_point(game) -> tuple[int, int]:
    """A spot of the map at the screen's center."""
    return game.game_area.center


def unlocked(game, **levels) -> Game:
    state = game.game_state.air_strike
    state.unlocked = True
    state.levels.update(levels)
    frame(game)
    return game


def planes(game) -> list[PlaneTower]:
    return [t for t in game.towers if isinstance(t, PlaneTower)]


def sounds(game, name) -> int:
    return game.played.count(str(game.assets.sound_path(name)))


def run(game, seconds, speed=1):
    """`seconds` of real time at `speed`, in ticks."""
    game._set_started(True)
    game.game_state.speed = speed
    for _ in range(round(seconds * 1000 / TICK_MS)):
        game._tick()


# ── unlocking ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("how", ["key", "click"])
def test_the_skill_starts_locked_and_is_bought_once(game, how):
    state = game.game_state.air_strike
    assert not state.unlocked
    price = game.strike_config.price
    button = game.skill_bar.button_rect.center

    tap(game, KEY) if how == "key" else click(game, button)

    assert state.unlocked and state.is_ready
    assert game.game_state.money == MONEY - price
    assert not game.aiming  # unlocking doesn't aim


def test_without_the_money_the_unlock_is_denied(new_game, monkeypatch):
    game = started(new_game(), money=599)
    flashes = []
    monkeypatch.setattr(game.hud, "flash_money", lambda: flashes.append(True))

    tap(game, KEY)

    assert not game.game_state.air_strike.unlocked
    assert game.game_state.money == 599
    assert sounds(game, "denied") == 1 and flashes == [True]


def test_u_does_nothing_while_locked(game):
    tap(game, UPGRADES_KEY)
    assert not game.skill_bar.is_open


# ── aiming ───────────────────────────────────────────────────────────────────


def test_the_key_starts_and_stops_aiming(game):
    unlocked(game)
    tap(game, KEY)
    assert game.aiming
    tap(game, KEY)
    assert not game.aiming


def test_a_right_click_cancels_and_launches_nothing(game):
    unlocked(game)
    tap(game, KEY)
    click(game, map_point(game), button=3)
    assert not game.aiming and not planes(game)


def test_the_wheel_turns_in_15_degree_steps_and_wraps_without_zooming(game):
    unlocked(game)
    tap(game, KEY)
    zoom = game.camera.scale
    state = game.game_state.air_strike

    wheel(game, -1)
    assert state.angle == 15
    wheel(game, 1)
    wheel(game, 1)
    assert state.angle == 345
    wheel(game, -3)  # one step a notch
    assert state.angle == 0
    assert game.camera.scale == zoom


def test_the_wheel_zooms_when_not_aiming(game):
    unlocked(game)
    zoom = game.camera.scale
    move(game, map_point(game))
    wheel(game, 1)
    for _ in range(30):
        frame(game, 16)
    assert game.camera.scale != zoom
    assert game.game_state.air_strike.angle == 0


def test_picking_a_tower_ends_the_aiming_and_aiming_ends_the_placement(game):
    unlocked(game)
    tap(game, KEY)
    tap(game, pygame.K_1)
    assert not game.aiming and game.tower_controller.buying_tower_type == 1
    tap(game, KEY)
    assert game.aiming and game.tower_controller.buying_tower_type == 0


def test_the_band_is_as_wide_as_the_bombs_cover(game):
    config = game.strike_config
    assert game.strike.band_width == 2 * config.radius[0]
    unlocked(game, squadron=4, bombs=4)
    widest = max(side for side, _ in config.formations[3])
    assert game.strike.band_width == 2 * widest + 2 * config.radius[3]


def test_the_band_is_drawn_once_while_nothing_moves(game):
    unlocked(game)
    tap(game, KEY)
    move(game, map_point(game))
    game.draw()
    built = game.strike_aim.rebuilds
    for _ in range(5):
        frame(game, 16)
        game.draw()
    assert game.strike_aim.rebuilds == built
    wheel(game, -1)
    game.draw()
    assert game.strike_aim.rebuilds == built + 1


# ── launching and the cooldown ───────────────────────────────────────────────


LEVELS = [1, 2, 3, 4, 5, 6]


@pytest.mark.parametrize("squadron", LEVELS)
def test_a_click_launches_the_squadron_from_off_the_map(game, squadron):
    unlocked(game, squadron=squadron)
    tap(game, KEY)

    click(game, map_point(game))

    assert not game.aiming
    flying = planes(game)
    assert len(flying) == [1, 2, 3, 5, 6, 10][squadron - 1]
    target = tile_under(game, map_point(game))
    front = max(p.position.x for p in flying)
    for plane, (side, back) in zip(flying, game.strike.formation):
        assert plane.position.x <= 0  # outside the left edge, flying right
        assert plane.position.x == pytest.approx(front - back)
        assert plane.position.y == pytest.approx(target.y + side)
    assert game.game_state.air_strike.cooldown_left_ms == pytest.approx(45_000)


def tile_under(game, pos) -> Vector2:
    """The center of the map tile at screen `pos`."""
    world = game.camera.screen_to_world(pos)
    return Vector2(
        world.x // TILE_SIZE * TILE_SIZE + HALF_TILE,
        world.y // TILE_SIZE * TILE_SIZE + HALF_TILE,
    )


@pytest.mark.parametrize("level", range(6))
def test_no_formation_has_overlapping_planes_and_their_blasts_touch(game, level):
    config = game.strike_config
    formation = config.formations[level]
    plane = game.assets.get_image("tower_4_lvl1").get_bounding_rect()
    scale = max(config.scales)
    for i, (side, back) in enumerate(formation):
        for other_side, other_back in formation[i + 1 :]:
            # The picture faces right: its width runs along the route.
            assert (
                abs(side - other_side) >= plane.height * scale
                or abs(back - other_back) >= plane.width * scale
            )
    lanes = sorted({side for side, _ in formation})
    assert all(b - a < 2 * config.radius[0] for a, b in zip(lanes, lanes[1:]))


@pytest.mark.parametrize("squadron", [5, 6])
def test_a_second_row_flies_the_lanes_of_the_first(game, squadron):
    formation = game.strike_config.formations[squadron - 1]
    half = len(formation) // 2
    assert [s for s, _ in formation[:half]] == [s for s, _ in formation[half:]]


def test_the_strike_is_aimed_at_a_tile(game):
    unlocked(game)
    tap(game, KEY)
    center = game.camera.world_to_screen(tile_under(game, map_point(game)))
    move(game, center + Vector2(1, 1))
    game.draw()
    built = game.strike_aim.rebuilds
    move(game, center - Vector2(5, 5))  # still the same tile
    game.draw()
    assert game.strike_aim.rebuilds == built
    step = TILE_SIZE * game.camera.scale
    move(game, center + Vector2(0, step))
    game.draw()
    assert game.strike_aim.rebuilds == built + 1
    target = tile_under(game, center + Vector2(0, step))
    click(game, center + Vector2(5, step - 5))
    (plane,) = planes(game)
    assert plane.position.y == target.y


def test_the_aimed_tile_is_marked(game, monkeypatch):
    unlocked(game)
    tap(game, KEY)
    marked = []
    monkeypatch.setattr(
        game.strike_aim,
        "_draw_mark",
        lambda surface, camera, target: marked.append(target),
    )
    move(game, map_point(game))
    game.draw()
    assert marked[-1] == tile_under(game, map_point(game))


def test_the_arrows_flow_from_the_start_of_the_route_to_its_end(game):
    unlocked(game)
    game.game_state.air_strike.angle = 90
    tap(game, KEY)
    move(game, map_point(game))
    assert not game.game_state.is_started  # they move while paused too
    aim = game.strike_aim
    target = tile_under(game, map_point(game))

    def arrows():
        return [a.y for a in aim.arrow_positions(target)]

    before = arrows()
    frame(game, 100)
    after = arrows()
    moved = ARROW_SPEED / 10
    assert after[0] == pytest.approx(before[0] + moved)
    # From before the start to past the end, so none appears on the map.
    for ys in (before, after):
        assert ys[0] <= ARROW_SPACING - ARROW_SIZE
        assert ys[-1] >= game.tilemap.map_height - ARROW_SPACING + ARROW_SIZE
        assert all(b - a == pytest.approx(ARROW_SPACING) for a, b in pairwise(ys))
    game.draw()
    band = aim.rebuilds
    frame(game, 16)
    game.draw()
    assert aim.rebuilds == band  # only the arrows are drawn anew


@pytest.mark.parametrize("squadron", [1, 6])
@pytest.mark.parametrize("angle", range(0, 360, 45))
def test_planes_cross_the_whole_map_at_any_angle(game, angle, squadron):
    unlocked(game, squadron=squadron)
    game.game_state.air_strike.angle = angle
    tap(game, KEY)
    click(game, map_point(game))
    plane = planes(game)[-1]  # the last of the formation
    start = Vector2(plane.position)
    size = (game.tilemap.map_width, game.tilemap.map_height)
    seen_on_map = False
    bombs = []
    for _ in range(4000):
        if plane not in game.towers:
            break
        run(game, TICK_MS * 4 / 1000, speed=4)
        seen_on_map |= 0 < plane.position.x < size[0] and 0 < plane.position.y < size[1]
        bombs += [Vector2(b.position) for b in plane.bullets]
    assert plane not in game.towers and seen_on_map
    assert plane.position.distance_to(start) > 1000
    assert bombs
    assert all(-70 <= b.x <= size[0] + 70 and -70 <= b.y <= size[1] + 70 for b in bombs)


def test_the_cooldown_runs_on_game_time(game):
    unlocked(game)
    tap(game, KEY)
    click(game, map_point(game))
    state = game.game_state.air_strike
    full = state.cooldown_left_ms

    for _ in range(100):  # paused
        game._tick()
    assert state.cooldown_left_ms == full
    run(game, 1, speed=1)
    assert state.cooldown_left_ms == pytest.approx(full - 1000, abs=10)
    run(game, 1, speed=4)
    assert state.cooldown_left_ms == pytest.approx(full - 5000, abs=40)


def test_a_cooling_skill_is_denied_without_a_money_flash(game, monkeypatch):
    unlocked(game)
    tap(game, KEY)
    click(game, map_point(game))
    flashes = []
    monkeypatch.setattr(game.hud, "flash_money", lambda: flashes.append(True))
    game.played.clear()

    tap(game, KEY)
    click(game, game.skill_bar.button_rect.center)

    assert not game.aiming and not flashes
    assert sounds(game, "denied") == 2


def hover(game, pos):
    """The mouse comes to rest at `pos` (the game reads its position a motion
    late)."""
    move(game, pos)
    move(game, pos)


def drawn_button(game) -> pygame.Surface:
    """The skill's corner drawn alone, the button's own square."""
    bar = game.skill_bar
    bar._pulse_left = 0.0  # the white flash on getting ready lies over the ring
    canvas = pygame.Surface((bar.rect.right + 50, bar.rect.bottom + 50))
    bar.draw(canvas)
    return canvas.subsurface(bar.button_rect).copy()


def ring_and_fill(image) -> tuple[tuple, tuple]:
    """The colors at the top of the ring and just inside it, above the plane."""
    x, size = image.get_width() // 2, image.get_height()
    return tuple(image.get_at((x, 1)))[:3], tuple(image.get_at((x, size // 8)))[:3]


def test_the_ring_and_fill_tell_the_state(game):
    center = game.skill_bar.button_rect.center
    hover(game, (1, 1))
    assert ring_and_fill(drawn_button(game)) == (RIM, GRAY)

    unlocked(game)
    hover(game, (1, 1))
    assert ring_and_fill(drawn_button(game)) == (GREEN_LIT, DARK)
    hover(game, center)
    assert ring_and_fill(drawn_button(game)) == (GREEN_LIT, DARK_LIT)

    tap(game, KEY)
    frame(game, 1000)  # no hover while a part of the HUD slides
    hover(game, (1, 1))
    assert ring_and_fill(drawn_button(game)) == (AIM_RIM, DARK)
    hover(game, center)
    assert ring_and_fill(drawn_button(game)) == (AIM_RIM, DARK_LIT)


@pytest.mark.parametrize("left", [0.75, 0.5, 0.1])
def test_the_ring_fills_clockwise_from_the_top_as_the_cooldown_runs(game, left):
    unlocked(game)
    state = game.strike.state
    state.start_cooldown(40)
    state.cooldown_left_ms = state.cooldown_total_ms * left
    hover(game, game.skill_bar.button_rect.center)  # not lighter: a click is denied
    image = drawn_button(game)
    size = image.get_width()
    middle = size // 2
    # Where the ring is a quarter, half and three quarters of the way round.
    points = {0.25: (size - 2, middle), 0.5: (middle, size - 2), 0.75: (1, middle)}
    for done, point in points.items():
        expected = GREEN_LIT if done < 1 - left else RING_DIM
        if done != 1 - left:
            assert tuple(image.get_at(point))[:3] == expected, done
    assert ring_and_fill(image)[1] == DARK


def test_a_full_cooldown_ring_is_the_ready_ring(game):
    unlocked(game)
    hover(game, (1, 1))
    image = drawn_button(game)
    size = image.get_width()
    for point in ((size // 2, 1), (size - 2, size // 2), (size // 2, size - 2)):
        assert tuple(image.get_at(point))[:3] == GREEN_LIT
    bar = game.skill_bar
    plain = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.circle(
        plain, GREEN_LIT, (size // 2, size // 2), size // 2, bar._px(RING_WIDTH)
    )
    full = bar._filled_ring(0, size)
    assert pygame.image.tobytes(full, "RGBA") == pygame.image.tobytes(plain, "RGBA")


def test_it_is_ready_again_and_pulses_unless_reduced(game):
    unlocked(game)
    game.strike.state.start_cooldown(1)
    frame(game)
    run(game, 1.1)
    frame(game, 16)
    assert game.strike.state.is_ready
    assert game.skill_bar._pulse_left > 0

    game.set_toggle("reduce_flashing", True)
    game.skill_bar.reset()
    game.strike.state.start_cooldown(1)
    frame(game)
    run(game, 1.1)
    frame(game, 16)
    assert game.skill_bar._pulse_left == 0


def test_aim_and_launch_work_while_paused_but_not_behind_a_popup(game):
    unlocked(game)
    assert not game.game_state.is_started
    tap(game, KEY)
    click(game, map_point(game))
    assert planes(game)

    game.strike.state.cooldown_left_ms = 0
    game.pause_panel.open()
    frame(game)
    tap(game, KEY)
    assert not game.aiming


@pytest.mark.parametrize("popup", ["game_over_panel", "victory_panel"])
def test_a_game_over_or_victory_ends_the_aiming(game, popup):
    unlocked(game)
    tap(game, KEY)
    getattr(game, popup).open()
    frame(game)
    assert not game.aiming
    game.draw()


def test_a_new_run_starts_locked_with_the_route_flying_right(game):
    unlocked(game, bombs=3)
    tap(game, KEY)
    wheel(game, -1)
    game._start_new_game()
    frame(game)
    state = game.game_state.air_strike
    assert not game.aiming and not state.unlocked and state.angle == 0
    assert set(state.levels.values()) == {1}


# ── the upgrade panel ────────────────────────────────────────────────────────


@pytest.mark.parametrize("track", TRACKS)
def test_the_panel_buys_each_level_of_a_track(game, track):
    unlocked(game)
    tap(game, UPGRADES_KEY)
    assert game.skill_bar.is_open
    spent = 0
    for price in game.strike_config.prices[track]:
        click(game, game.skill_bar.buy_rect(track).center)
        spent += price
    assert game.game_state.air_strike.levels[track] == game.strike_config.max_level(
        track
    )
    assert game.game_state.money == MONEY - spent
    game.played.clear()
    click(game, game.skill_bar.buy_rect(track).center)  # MAX
    assert game.game_state.money == MONEY - spent and not game.played


def test_an_unaffordable_level_is_denied(new_game, monkeypatch):
    game = unlocked(started(new_game(), money=10))
    flashes = []
    monkeypatch.setattr(game.hud, "flash_money", lambda: flashes.append(True))
    tap(game, UPGRADES_KEY)
    click(game, game.skill_bar.buy_rect("bombs").center)
    assert game.game_state.air_strike.levels["bombs"] == 1
    assert game.game_state.money == 10 and flashes == [True]


def test_a_press_that_ends_elsewhere_buys_nothing(game):
    unlocked(game)
    tap(game, UPGRADES_KEY)
    move(game, game.skill_bar.buy_rect("bombs").center)
    game.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=game.test_mouse["pos"])
    )
    move(game, game.skill_bar.buy_rect("squadron").center)
    game.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=game.test_mouse["pos"])
    )
    assert game.game_state.money == MONEY


def test_the_arrow_opens_and_closes_the_panel(game):
    unlocked(game)
    click(game, game.skill_bar.arrow_rect.center)
    assert game.skill_bar.is_open
    click(game, game.skill_bar.arrow_rect.center)
    assert not game.skill_bar.is_open


@pytest.mark.parametrize("closer", ["u", "map", "aim", "place", "tab"])
def test_what_closes_the_panel(game, closer):
    unlocked(game)
    tap(game, UPGRADES_KEY)
    if closer == "u":
        tap(game, UPGRADES_KEY)
    elif closer == "map":
        click(game, map_point(game))
    elif closer == "aim":
        tap(game, KEY)
    elif closer == "place":
        tap(game, pygame.K_1)
    else:
        tap(game, pygame.K_TAB)
    assert not game.skill_bar.is_open


# ── the HUD ──────────────────────────────────────────────────────────────────


def slide(game):
    for _ in range(30):
        frame(game, 40)


def test_tab_slides_the_button_away_and_it_takes_no_clicks(game):
    unlocked(game)
    at = game.skill_bar.button_rect.center
    tap(game, pygame.K_TAB)
    slide(game)
    assert (
        game.skill_bar.rect.top >= game.game_area.bottom or not game.skill_bar.visible
    )
    assert game.skill_bar.target_at(at) is None
    tap(game, pygame.K_TAB)
    slide(game)
    assert game.skill_bar.button_rect.center == at


@pytest.mark.parametrize("hide", [False, True])
def test_placing_hides_the_button_only_with_the_setting(game, hide):
    unlocked(game)
    game.set_toggle("hide_tower_panel_while_placing", hide)
    tap(game, pygame.K_1)
    slide(game)
    assert game.hud_slide.groups["skill"].shown is not hide


def test_aiming_keeps_the_button_and_hides_like_placing(game):
    unlocked(game)
    game.set_toggle("hide_tower_panel_while_placing", True)
    tap(game, KEY)
    slide(game)
    assert game.hud_slide.groups["skill"].shown
    assert not game.hud_slide.groups["tower_bar"].shown


@pytest.mark.parametrize("language", ["en", "tr"])
@pytest.mark.parametrize("step", [80, 90, 100, 110, 125])
@pytest.mark.parametrize("size", [(1280, 720), (1920, 1080), (2560, 1440)])
def test_the_bar_and_panel_stay_on_screen(new_game, size, step, language):
    game = new_game()
    set_language(language)
    resize(game, size)
    started(game)
    game._set_ui_scale(step)
    unlocked(game)
    tap(game, UPGRADES_KEY)
    screen = game.game_area
    bar = game.skill_bar
    for rect in (bar.button_rect, bar.arrow_rect, bar.panel_rect):
        assert screen.contains(rect), rect
    assert not bar.panel_rect.colliderect(bar.button_rect)
    for track in TRACKS:
        assert bar.panel_rect.contains(bar.buy_rect(track))
    hud = game.panel_manager["game"]
    for name in (
        "control_panel_bg",
        "repair_all_button",
        "repair_all_price_text",
        "tower_panel_bg",
        "fee_text_1",
        "fee_text_3",
    ):
        assert not bar.panel_rect.colliderect(hud[name].rect), name
    game.draw()


def test_a_resize_while_aiming_with_the_panel_open(game):
    unlocked(game)
    tap(game, KEY)
    resize(game, (1280, 720))
    frame(game)
    game.draw()
    assert game.aiming
    assert game.game_area.contains(game.skill_bar.button_rect)
    tap(game, KEY)
    tap(game, UPGRADES_KEY)
    resize(game, (1920, 1080))
    frame(game)
    game.draw()
    assert game.skill_bar.is_open
    assert game.skill_bar.panel_rect.bottom < game.skill_bar.button_rect.top


@pytest.mark.parametrize("how", ["tab", "setting"])
@pytest.mark.parametrize("doing", ["placing", "aiming"])
def test_u_does_nothing_while_the_skill_is_hidden(game, how, doing):
    unlocked(game)
    if how == "setting":
        if doing == "aiming":
            pytest.skip("aiming never hides the skill's button by itself")
        game.set_toggle("hide_tower_panel_while_placing", True)
    tap(game, pygame.K_1 if doing == "placing" else KEY)
    if how == "tab":
        tap(game, pygame.K_TAB)
    frame(game)
    assert not game.hud_slide.groups["skill"].shown
    tap(game, UPGRADES_KEY)
    assert not game.skill_bar.is_open
    if doing == "placing":
        assert game.tower_controller.is_construct_mode()
    else:
        assert game.aiming


def nothing_launched(game):
    assert not planes(game)
    assert game.game_state.air_strike.cooldown_left_ms == 0


@pytest.mark.parametrize("on", ["skill", "tower bar"])
def test_a_press_on_the_hud_released_on_the_map_launches_nothing(game, on):
    unlocked(game)
    tap(game, KEY)
    if on == "skill":
        start = game.skill_bar.button_rect.center
    else:
        start = game.panel_manager["game"]["tower_panel_bg"].rect.midtop
        start = (start[0], start[1] + 3)
    press(game, start)
    release(game, map_point(game))
    nothing_launched(game)
    assert game.aiming


@pytest.mark.parametrize("cut", ["not yet aiming", "popup", "focus", "cancel", "page"])
def test_a_press_cut_off_before_its_release_launches_nothing(game, cut):
    unlocked(game)
    if cut != "not yet aiming":
        tap(game, KEY)
    press(game, map_point(game))
    if cut == "not yet aiming":
        tap(game, KEY)
    elif cut == "popup":
        game._open_pause_menu()
        frame(game)
        game._close_pause_menu()
        frame(game)
    elif cut == "focus":
        game.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        game.handle_event(pygame.event.Event(pygame.WINDOWFOCUSGAINED))
        # Past the swallowed refocus click.
        frame(game, 2000)
    elif cut == "cancel":
        tap(game, KEY)
        tap(game, KEY)
    else:
        game.panel_manager.current_panel = "settings"
        frame(game)
        game.panel_manager.current_panel = "game"
        frame(game)
    assert game.aiming
    release(game, map_point(game))
    nothing_launched(game)
    click(game, map_point(game))  # a whole click still launches
    assert planes(game)


@pytest.mark.parametrize("squadron", [1, 6])
@pytest.mark.parametrize("angle", [0, 45, 90, 210])
def test_the_band_is_blitted_only_where_it_has_pixels(new_game, squadron, angle):
    game = new_game()
    resize(game, (1920, 1080))
    started(game)
    unlocked(game, squadron=squadron)
    game.game_state.air_strike.angle = angle
    tap(game, KEY)
    canvas = pygame.Surface(game.size)
    aim = game.strike_aim
    x, y = map_point(game)
    # From tile to tile: nothing of the last band may stay.
    for dx, dy in [(0, 0), (37, 3), (-12, 49), (1, -60), (300, 200), (-5, -5)]:
        x, y = x + dx, y + dy
        aim.draw(canvas, game.camera, (x, y))
        band, slices = aim._band, aim.slices
        for i, rect in enumerate(slices):
            assert rect.collidelist(slices[i + 1 :]) < 0  # never blended twice
        outside = band.copy()
        for rect in slices:
            outside.fill((0, 0, 0, 0), rect)
        assert not outside.get_bounding_rect()
        assert sum(r.w * r.h for r in slices) < 0.75 * game.size[0] * game.size[1]
        fresh = StrikeAim(game.assets, game.strike, game.tilemap)
        fresh.draw(canvas, game.camera, (x, y))
        assert pygame.image.tobytes(band, "RGBA") == pygame.image.tobytes(
            fresh._band, "RGBA"
        )


def test_a_battle_reads_no_config_file(new_game, monkeypatch):
    game = unlocked(started(new_game()), bombs=3, squadron=6)
    loaded = new_game()
    reads = []
    real = yaml.safe_load
    monkeypatch.setattr(
        yaml, "safe_load", lambda *args: reads.append(args) or real(*args)
    )

    assert game.strike.launch(Vector2(game.tilemap.waypoints[1]))
    run(game, 1)
    game._save_game()
    loaded._load_game()  # planes in flight
    assert len(planes(loaded)) == 10
    # What a departed plane's shots and the menu demo build: a plane that was
    # not handed the config.
    TowerFactory.create(
        PLANE_TYPE, 0, 0, game.tower_config, game.assets, game.audio, 3008
    )

    assert not reads


def test_aiming_builds_the_explosion_ahead_of_the_first_bomb(game):
    unlocked(game, bombs=4)
    cache = game.bomb_impacts._frames_cache
    size = game.bomb_impacts.world_size(game.strike_config.radius[3])
    assert size not in cache._frames_by_size
    tap(game, KEY)
    assert size in cache._frames_by_size


def button_color(game) -> str:
    """Which plane the button shows, by its picture's color."""
    color = game.skill_bar.icon.get_at(game.skill_bar.icon.get_rect().center)
    if color.g > color.r + 50:
        return "green"
    return "gray"


def test_the_button_shows_the_plane_of_the_bombs_level(game, new_game):
    locked = game.skill_bar.icon
    assert button_color(game) == "gray"
    unlocked(game)
    first = game.skill_bar.icon
    assert first is not locked
    unlocked(game, bombs=2)
    assert game.skill_bar.icon is first
    money = game.game_state.money
    tap(game, UPGRADES_KEY)
    click(game, game.skill_bar.buy_rect("bombs").center)
    assert game.game_state.money < money
    assert button_color(game) == "green"
    game._save_game()

    loaded = new_game()
    loaded._load_game()
    assert button_color(loaded) == "green"
    started(loaded)  # a new game
    assert button_color(loaded) == "gray"
    assert not loaded.game_state.air_strike.unlocked


def test_the_plane_grows_with_every_bombs_level(game):
    config = game.strike_config
    assert config.sprites == [2, 2, 2, 2]
    assert config.scales == sorted(set(config.scales))
    assert max(config.scales) <= 1.0


# ── saves ────────────────────────────────────────────────────────────────────


def with_enemies(game, count=6):
    a, b = game.tilemap.waypoints[:2]
    for i in range(count):
        enemy = create_enemy(100 + i, 2, 1, game.tilemap.waypoints, game.assets)
        enemy.position = a.lerp(b, i / count)
        enemy.rect.center = enemy.position
        game.enemies.append(enemy)


def snapshot(game):
    state = game.game_state.air_strike
    return (
        state.unlocked,
        dict(state.levels),
        round(state.cooldown_left_ms, 3),
        state.angle,
        state.kills,
        state.money_earned,
        game.game_state.money,
        sorted((round(p.position.x, 3), round(p.position.y, 3)) for p in planes(game)),
        sorted(
            (round(b.position.x, 3), round(b.position.y, 3))
            for p in planes(game)
            for b in p.bullets
        ),
        sorted((e.id, round(e.hp, 3)) for e in game.enemies),
    )


@pytest.mark.parametrize("angle", [0, 90, 225])
def test_a_strike_in_flight_is_saved_like_the_run_that_went_on(new_game, angle):
    game = unlocked(started(new_game()), bombs=3, squadron=6, cooldown=2)
    with_enemies(game)
    game.game_state.air_strike.angle = angle
    assert game.strike.launch(
        Vector2(game.tilemap.waypoints[0].lerp(game.tilemap.waypoints[1], 0.5))
    )
    game._set_started(True)
    for _ in range(100_000):
        game._tick()
        if any(p.bullets for p in planes(game)):
            break
    assert any(p.bullets for p in planes(game))
    game._save_game()

    loaded = new_game()
    loaded._load_game()
    loaded.auto_pause = game.auto_pause = False
    loaded._set_started(True)
    for g in (game, loaded):
        g.wave_manager._current_level = g.game_state.level
    assert snapshot(loaded) == snapshot(game)
    for _ in range(3000):
        game._tick()
        loaded._tick()
        assert snapshot(loaded) == snapshot(game)
    assert not planes(game)


def test_an_unused_skill_adds_nothing_to_the_save(new_game):
    game = started(new_game())
    game._save_game()
    assert "air_strike" not in game.save_store.load()


def test_an_old_save_with_the_plane_upgrade_loads_unlocked(new_game):
    game = started(new_game())
    game._save_game()
    data = game.save_store.load()
    data["game_state"]["plane_level"] = 2
    game.save_store.save(data)

    loaded = new_game()
    loaded._load_game()

    state = loaded.game_state.air_strike
    assert state.unlocked and state.is_ready
    assert state.levels == {"bombs": 4, "squadron": 1, "cooldown": 1}


@pytest.mark.parametrize(
    "broken",
    [
        {"unlocked": "yes"},
        {"bombs": 9},
        {"squadron": 0},
        {"cooldown_left_ms": -1},
        {"cooldown_total_ms": "long"},
        {"angle": None},
        {"kills": -3},
        {"money_earned": 1.5},
    ],
)
def test_a_broken_saved_value_takes_its_default(new_game, caplog, broken):
    game = unlocked(started(new_game()))
    game._save_game()
    data = game.save_store.load()
    data["air_strike"].update(broken)
    game.save_store.save(data)

    loaded = new_game()
    with caplog.at_level(logging.WARNING):
        loaded._load_game()

    state = loaded.game_state.air_strike
    assert state.unlocked is ("unlocked" not in broken)
    assert state.levels == {"bombs": 1, "squadron": 1, "cooldown": 1}
    assert (state.cooldown_left_ms, state.angle, state.kills) == (0, 0, 0)
    assert "broken" in caplog.text


@pytest.mark.parametrize(
    "extra",
    [{"repeat": True}, {"mod": pygame.KMOD_LCTRL}, {"mod": pygame.KMOD_LALT}],
)
@pytest.mark.parametrize("key", [KEY, UPGRADES_KEY])
def test_the_keys_ignore_repeats_and_chords(game, key, extra):
    unlocked(game)
    fields = {"key": key, "mod": 0, "unicode": "", "scancode": 0, **extra}
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, **fields))
    assert not game.aiming and not game.skill_bar.is_open


def test_the_hand_is_over_the_button_only_while_it_does_something(game):
    at = game.skill_bar.button_rect.center
    move(game, at)
    assert game.skill_bar.is_usable_at(at)
    game.game_state.decrease_money(game.game_state.money)
    assert not game.skill_bar.is_usable_at(at)
    unlocked(game)
    assert game.skill_bar.is_usable_at(at)
    game.strike.state.start_cooldown(45)
    assert not game.skill_bar.is_usable_at(at)
    tap(game, UPGRADES_KEY)
    assert game.skill_bar.is_usable_at(game.skill_bar.arrow_rect.center)
    assert game._battle_cursor_target(at) is None


# ── save slots ───────────────────────────────────────────────────────────────


def strike_of(game) -> tuple:
    """Everything a run knows of the strike, and what it has in the air."""
    state = game.game_state.air_strike
    return (
        state.unlocked,
        dict(state.levels),
        state.cooldown_left_ms,
        state.cooldown_total_ms,
        state.angle,
        [(tuple(p.position), p.angle) for p in planes(game)],
        len(list(game.shots())),
    )


def assert_clean(game):
    assert strike_of(game) == (False, dict.fromkeys(TRACKS, 1), 0, 0, 0, [], 0)
    assert not game.aiming and not game.skill_bar.is_open
    assert game.skill_bar.icon is game.skill_bar._icons[None]


@pytest.mark.parametrize("left_while", ["flying", "aiming", "upgrading"])
def test_the_strike_stays_in_its_own_save_slot(new_game, left_while):
    game = new_game()
    game.select_save_slot(1)
    started(game)
    unlocked(game, bombs=3, squadron=4, cooldown=2)
    tap(game, KEY)
    wheel(game, -2)
    if left_while == "flying":
        click(game, map_point(game))
        game._set_started(True)
        run(game, 2)
        assert planes(game) and game.shots()
        assert game.game_state.air_strike.cooldown_left_ms > 0
    elif left_while == "aiming":
        assert game.aiming
    else:
        tap(game, UPGRADES_KEY)
        assert game.skill_bar.is_open
    game._leave_run_for_main_menu(save=True)
    first = strike_of(game)
    assert first[0] and first[4] != 0

    game.select_save_slot(2)
    started(game)
    frame(game)
    assert_clean(game)
    game._leave_run_for_main_menu(save=True)
    assert "air_strike" not in game.save_store.load()

    game.select_save_slot(1)
    game._load_game()
    assert strike_of(game) == first
    assert not game.aiming and not game.skill_bar.is_open
    keys = list(game.save_store.load())
    after = ["air_strike", "shots"] if left_while == "flying" else ["air_strike"]
    assert keys[keys.index("wave_manager") + 1 :] == [
        "flight_line",
        *after,
        "saved_at",
    ]

    # and in the other order: the clean run, loaded after the used one
    game.select_save_slot(2)
    game._load_game()
    frame(game)
    assert_clean(game)
