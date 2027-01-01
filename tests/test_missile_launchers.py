"""Missile launchers (#305): the missiles lie on the launcher, leave from there in
turn, and come back before their next launch. All on game time."""

import itertools
from types import SimpleNamespace

import pygame
import pytest
from pygame.math import Vector2

from gameplay.battle import BattleSimulation
from gameplay.combat.projectile import Projectile
from gameplay.towers import TowerFactory
from gameplay.towers.missile_rack import EMPTY_SHARE
from gameplay.towers.turret_picture import turret_picture
from gameplay.towers.turret_shape import turret_shape
from pygamine import Camera
from util.constants import TICK_MS

LEVELS = (1, 2, 3)
SLOTS = {1: 1, 2: 2, 3: 2}


class Silent:
    def play_sfx(self, path) -> None:
        pass


class FarEnemy:
    """In range, never reached: its place is all a tower and a missile read."""

    is_flying = False

    id = 1

    def __init__(self, position) -> None:
        self.position = Vector2(position)


def launcher(tower_config, assets, level, angle=None):
    tower = TowerFactory.create(
        2, 8, 8, tower_config, assets, Silent(), map_width=3008, level=level
    )
    if angle is not None:
        tower.barrel_angle = angle
        tower.rotate_to_angle_cached(angle)
    return tower


def state(speed=1):
    return SimpleNamespace(time_ms=0.0, speed=speed, is_started=True)


def loaded(tower) -> tuple[bool, ...]:
    return tower._rack.loaded


def run(tower, gs, enemies, ms):
    """Ticks the tower for `ms` of game time: a list of (time, loaded slots,
    missiles launched so far) per tick."""
    seen = []
    end = gs.time_ms + ms
    while gs.time_ms < end:
        gs.time_ms += TICK_MS * gs.speed
        tower.update(gs, enemies)
        seen.append((gs.time_ms, loaded(tower), len(tower.bullets)))
    return seen


def rgba(image) -> bytes:
    return pygame.image.tobytes(image.convert_alpha().premul_alpha(), "RGBA")


# ── the pictures ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(("level", "most"), [(1, 0), (2, 0), (3, 200)])
def test_a_full_launcher_looks_as_kenneys_loaded_one(assets, level, most):
    """Level 3 differs a little where the missiles come out: Kenney's lie over the
    launcher's edge there."""
    ours = turret_picture(assets, 2, level)
    shift = turret_shape(2, level).shift
    theirs = pygame.Surface(ours.get_size(), pygame.SRCALPHA)
    sprite = assets.get_image(f"tower_2_lvl{level}")
    center = Vector2(theirs.get_size()) // 2 + Vector2(shift, 0)
    theirs.blit(sprite, sprite.get_rect(center=center))
    pairs = zip(rgba(ours), rgba(theirs), strict=True)
    pixels = {i // 4 for i, (a, b) in enumerate(pairs) if abs(a - b) > 1}
    assert len(pixels) <= most


@pytest.mark.parametrize("level", LEVELS)
def test_each_set_of_loaded_slots_has_one_shared_picture(assets, level):
    slots = SLOTS[level]
    sets = [tuple(bool(n >> i & 1) for i in range(slots)) for n in range(2**slots)]
    pictures = [turret_picture(assets, 2, level, chosen) for chosen in sets]
    assert len({rgba(p) for p in pictures}) == len(sets)
    assert len({p.get_size() for p in pictures}) == 1  # nothing moves
    again = [turret_picture(assets, 2, level, chosen) for chosen in sets]
    assert all(a is b for a, b in zip(pictures, again, strict=True))
    assert turret_picture(assets, 2, level) is pictures[-1]  # full by default


# ── the launch ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("angle", [0, 38, 90, -142])
@pytest.mark.parametrize("level", LEVELS)
def test_a_missile_starts_where_it_lay(tower_config, assets, level, angle):
    """The empty launcher with the new missile (its flame aside) is the picture of
    the launcher before, give or take a pixel's rounding."""
    tower = launcher(tower_config, assets, level, angle)
    camera = Camera(pygame.Rect(0, 0, 200, 200), 3008, 2176)
    camera.center_on(tower.position)
    for _ in range(SLOTS[level]):
        before = pygame.mask.from_surface(tower.image, 127)
        tower._launch_missile(FarEnemy((0, 0)))
        after = pygame.mask.from_surface(tower.image, 127)
        gone = before.copy()
        gone.erase(after, offset(after, before))  # the missile, where it showed
        missile = tower.bullets[-1]
        assert missile.angle == angle
        flying = pygame.mask.from_surface(missile.image, 127)
        middle = Vector2(before.get_size()) // 2 + missile.rect.center - tower.position
        x, y = missile.image.get_rect(center=middle).topleft
        missed = gone.copy()
        for dx, dy in itertools.product((-1, 0, 1), repeat=2):
            missed.erase(flying, (x + dx, y + dy))
        assert gone.count() > 15
        assert missed.count() <= 1


def offset(mask, other) -> tuple[int, int]:
    """Both around the same center."""
    a, b = mask.get_size(), other.get_size()
    return b[0] // 2 - a[0] // 2, b[1] // 2 - a[1] // 2


def test_the_missile_flies_straight_while_its_picture_turns(tower_config, assets, ctx):
    tower = launcher(tower_config, assets, 1, angle=0)
    enemy = FarEnemy(tower.position + (0, 500))
    enemy.decrease_hp = lambda *args: None
    ctx.enemies = [enemy]
    tower._launch_missile(enemy)
    missile = tower.bullets[0]
    start = Vector2(missile.position)
    aim = enemy.position - start
    angles = []
    for _ in range(40):
        missile.update(ctx)
        angles.append(missile.angle)
        assert (missile.position - start).normalize().dot(aim.normalize()) > 0.9999
    turned = Projectile.TURN_RATE_DEG_PER_S * TICK_MS / 1000
    assert angles[0] == pytest.approx(turned)  # no jump
    assert angles == sorted(angles)
    assert angles[-1] == pytest.approx(Vector2(1, 0).angle_to(aim))


@pytest.mark.parametrize("level", LEVELS)
def test_only_a_launched_missile_has_a_flame(tower_config, assets, level):
    tower = launcher(tower_config, assets, level)
    tower._launch_missile(FarEnemy((0, 0)))
    bare = assets.get_image(f"bullet_2_lvl{level}").get_bounding_rect()
    assert tower.bullets[0].tail_length > 32 - bare.left


# ── the order ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("speed", [1, 2, 4])
@pytest.mark.parametrize("level", LEVELS)
def test_the_slots_launch_in_turn_and_fill_again(tower_config, assets, level, speed):
    tower = launcher(tower_config, assets, level)
    enemy = FarEnemy(tower.position + (150, 0))
    slots, interval = SLOTS[level], tower.speed
    seen = run(tower, state(speed), [enemy], interval * 7)
    tick_ms = TICK_MS * speed
    launches, emptied, filled = [], [], []
    before = ((True,) * slots, 0)
    for time, now_loaded, count in seen:
        if count > before[1]:
            launches.append(time)
            emptied += [i for i in range(slots) if before[0][i] and not now_loaded[i]]
        filled += [(time, i) for i in range(slots) if now_loaded[i] > before[0][i]]
        before = (now_loaded, count)
    # Every launch empties a slot that was loaded, each in its turn.
    assert emptied == [n % slots for n in range(len(launches))]
    assert len(launches) >= 5
    gaps = [b - a for a, b in zip(launches, launches[1:], strict=False)]
    assert all(interval < gap <= interval + 2 * tick_ms for gap in gaps)
    for launched, (time, _slot) in zip(launches, filled, strict=False):
        empty_ms = EMPTY_SHARE * interval * slots
        assert empty_ms <= time - launched <= empty_ms + 2 * tick_ms


@pytest.mark.parametrize("level", LEVELS)
def test_an_idle_launcher_fills_up_and_stays_full(tower_config, assets, level):
    tower = launcher(tower_config, assets, level)
    gs = state()
    run(tower, gs, [FarEnemy(tower.position + (150, 0))], tower.speed * 2.5)
    assert not all(loaded(tower))
    run(tower, gs, [], tower.speed * SLOTS[level])
    assert all(loaded(tower))
    source = turret_picture(assets, 2, level)
    assert tower.images[None] is source
    assert tower.is_rotated  # it still points where it did


def test_a_pause_keeps_the_slots_empty(tower_config, assets):
    tower = launcher(tower_config, assets, 3)
    gs = state()
    run(tower, gs, [FarEnemy(tower.position + (150, 0))], tower.speed * 1.2)
    before = loaded(tower)
    assert before == (False, True)
    gs.is_started = False
    for _ in range(500):
        tower.update(gs, [])  # game time stands still
    assert loaded(tower) == before


@pytest.mark.parametrize("change", ["upgrade", "repair", "load"])
def test_a_changed_launcher_starts_full_with_its_first_slot_next(
    tower_config, assets, change
):
    tower = launcher(tower_config, assets, 2)
    enemy = FarEnemy(tower.position + (150, 0))
    run(tower, state(), [enemy], tower.speed * 1.2)
    assert loaded(tower) == (False, True)
    if change == "upgrade":
        tower.upgrade()
    elif change == "repair":
        tower.hp = 0
        tower.repair()
    else:
        saved = tower.to_save()
        assert "slots" not in str(saved)
        tower = launcher(tower_config, assets, 2)
        tower.restore(saved)
    assert loaded(tower) == (True, True)
    assert tower.image is turret_picture(assets, 2, tower.level)
    tower._launch_missile(enemy)
    assert loaded(tower) == (False, True)


def test_a_wreck_shows_no_launcher_and_covers_nothing(tower_config, assets):
    tower = launcher(tower_config, assets, 3, angle=0)
    tower._launch_missile(FarEnemy((0, 0)))
    missile = tower.bullets[0]
    assert tower.is_covering(missile)
    tower.hp = 0
    assert not tower.is_covering(missile)


# ── the layers ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("angle", range(0, 360, 34))
def test_a_level_3_missile_is_under_its_launcher_until_clear(
    tower_config, assets, angle
):
    """Where it changes layers it touches the launcher nowhere, flame included."""
    tower = launcher(tower_config, assets, 3, angle=0)
    tower._launch_missile(FarEnemy((0, 0)))
    missile = tower.bullets[0]
    launcher_mask = pygame.mask.from_surface(tower.image, 0)
    missile.rotate_to_angle_cached(angle)
    shot_mask = pygame.mask.from_surface(missile.image, 0)
    corner = tower.image.get_rect(center=tower.position).topleft
    checked = 0
    for turn in range(0, 360, 5):  # wherever around the launcher it is
        way = Vector2(1, 0).rotate(turn)
        missile.position = tower.position + way * 30
        while tower.is_covering(missile):
            missile.position += way
        place = missile.image.get_rect(center=missile.position).topleft
        assert not launcher_mask.overlap(shot_mask, Vector2(place) - corner)
        checked += 1
    assert checked == 72


@pytest.mark.parametrize("level", [1, 2])
def test_levels_1_and_2_carry_their_missiles_on_top(tower_config, assets, level):
    tower = launcher(tower_config, assets, level, angle=0)
    tower._launch_missile(FarEnemy((0, 0)))
    assert not tower.is_covering(tower.bullets[0])


def test_a_leaving_missile_is_over_the_neighbor_and_under_its_launcher(
    tower_config, assets
):
    tower = launcher(tower_config, assets, 3, angle=0)
    neighbor = TowerFactory.create(
        1, 8, 9, tower_config, assets, None, map_width=3008, level=1
    )
    tower._launch_missile(FarEnemy((0, 0)))
    missile = tower.bullets[0]
    missile.position += (14, 0)
    missile.rect.center = missile.position
    assert tower.is_covering(missile)

    class Battle(BattleSimulation):
        def __init__(self) -> None:
            self.towers = [tower, neighbor]
            self.enemies = []
            self.game_state = SimpleNamespace(selected_tower=None)

    camera = Camera(pygame.Rect(0, 0, 400, 300), 3008, 2176)
    camera.center_on(tower.position)
    surface = pygame.Surface((400, 300))
    Battle()._draw_ground_towers(surface, camera)

    def solid(sprite, x, y):
        image = sprite.image
        left, top = camera.world_to_screen(sprite.rect.center)
        place = (x - int(left) + image.get_width() // 2,)
        place += (y - int(top) + image.get_height() // 2,)
        if not image.get_rect().collidepoint(place):
            return None
        color = image.get_at(place)
        return color[:3] if color[3] == 255 else None

    counted = {"launcher": 0, "neighbor": 0}
    for x in range(400):
        for y in range(300):
            shot = solid(missile, x, y)
            if shot is None:
                continue
            own = solid(tower, x, y)
            if own is not None:
                assert surface.get_at((x, y))[:3] == own
                counted["launcher"] += 1
            elif solid(neighbor, x, y) is not None:
                assert surface.get_at((x, y))[:3] == shot
                counted["neighbor"] += 1
    assert min(counted.values()) > 5
