"""The smoke of shots (#305): a puff at a cannon's barrel tip when it fires and
a trail behind a flying missile, as in the sample picture of Kenney's Tower
Defense (Top-Down) pack. The pack has no sprite for it, so it is drawn here:
faint, light pentagons that grow and fade.

It is cosmetic and holds only places in the world: the smoke stays where it was
made, whatever becomes of the shot or the tower.

Unlike the other effects it runs on GAME time (the `now_ms` it is given): it
belongs to shots that move and flash on game time. So a trail is as long and as
dense at x4 as at x1, and a paused missile keeps its trail.

At most MAX_PUFFS puffs and MAX_TRAIL trail pieces exist at once. A shot past
the first cap shows no puff (one cut short would pop); past the second the
oldest piece goes, so with very many missiles in the air the trails get shorter.
Nothing is random: the looks come in a fixed order, so the smoke can't touch the
run's own random numbers. It isn't saved, and "Reduce flashing" leaves it as it
is: it is faint and never flashes.

The pictures are drawn once for the camera's zoom and dropped when it changes.
At the closest zoom (2) all of them take under 1 MiB, and what they are drawn on
under 1 MiB more (test_shot_smoke.py).
"""

from __future__ import annotations

import math
from collections import deque
from typing import TYPE_CHECKING, NamedTuple

import pygame
from pygame.math import Vector2

from pygamine.util.blend import ALPHA_BLIT

if TYPE_CHECKING:
    from gameplay.combat.projectile import Projectile

COLOR = (255, 255, 255)
REACH = 40  # world px: no piece shows farther than this from its place
STEPS = 12  # pictures from a piece's birth to its end
SIDES = 5
MAX_RADIUS = 8  # world px, of any pentagon
SUPERSAMPLE = 4  # drawn this much larger, then shrunk: smooth edges

MAX_PUFFS = 96
PUFF_LIFE_MS = 500  # game time
PUFF_FORWARD = 6  # world px from the barrel's tip to the puff's center
# A puff: (forward, sideways, radius, opacity) per pentagon at half its life.
PUFF_PIECES = (
    (-8, -9, 4.5, 85),
    (-5, 10, 5.0, 75),
    (0, -13, 5.5, 65),
    (3, 12, 4.0, 90),
    (4, 1, 6.0, 70),
    (9, -6, 5.0, 80),
    (10, 7, 6.0, 60),
)
PUFF_LOOKS = 4  # the same puff, turned
PUFF_REACH = 26  # world px

MAX_TRAIL = 480  # 30 whole trails
TRAIL_LIFE_MS = 320  # game time; a missile flies 105 px in it
TRAIL_SPACING = 6.5  # world px between two pieces
TRAIL_RADIUS = (3.5, 7.0)  # world px, at birth and at the end
TRAIL_ALPHA = 125  # opacity at birth (of 255)
# How far sideways (world px) the pieces drift by their end, in turn.
TRAIL_DRIFT = (3, -6, 5, -2, 7, -4, 1, -7, 4, -5, 6, -1)
TRAIL_LOOKS = 5  # the pentagon, turned
# The trail starts at the edge of the launcher's platform, not over its turret.
TRAIL_CLEARANCE = 32


class _Piece(NamedTuple):
    born_ms: float
    x: float  # world
    y: float
    drift_x: float  # world px moved by the end of its life
    drift_y: float
    look: int


class _Looks:
    """The pictures of one kind of smoke, each made on first use at the zoom it
    is asked for; those of another zoom are dropped."""

    def __init__(self, reach: float, pentagons) -> None:
        """`reach`: world px from the smoke's place to the edge of its largest
        picture. `pentagons(look, t)` gives (x, y, radius, alpha, turn) per
        pentagon, none wider than MAX_RADIUS."""
        self._reach = reach
        self._pentagons = pentagons
        self._scale: float | None = None
        # What pictures are drawn on: the whole one, and one pentagon.
        self._canvas = self._layer = pygame.Surface((0, 0))
        # (look, step) -> the picture, cut to what shows, and the place of its
        # corner from the smoke's place
        self._images: dict[tuple[int, int], tuple[pygame.Surface, int, int]] = {}

    def image(
        self, look: int, step: int, scale: float
    ) -> tuple[pygame.Surface, int, int]:
        if scale != self._scale:
            self._change_scale(scale)
        image = self._images.get((look, step))
        if image is None:
            image = self._images[look, step] = self._draw(look, step, scale)
        return image

    def _change_scale(self, scale: float) -> None:
        self._scale = scale
        self._images.clear()
        size = 2 * math.ceil(self._reach * scale) * SUPERSAMPLE
        self._canvas = pygame.Surface((size, size), pygame.SRCALPHA)
        size = 2 * math.ceil(MAX_RADIUS * scale * SUPERSAMPLE) + 2
        self._layer = pygame.Surface((size, size), pygame.SRCALPHA)

    def _draw(
        self, look: int, step: int, scale: float
    ) -> tuple[pygame.Surface, int, int]:
        canvas, layer = self._canvas, self._layer
        zoom = scale * SUPERSAMPLE
        center = canvas.get_width() // 2
        half = layer.get_width() // 2
        # White all over, also where nothing shows: shrinking mixes the colors
        # of neighboring pixels, and black ones would leave a dark edge.
        canvas.fill((*COLOR, 0))
        for x, y, radius, alpha, turn in self._pentagons(look, (step + 0.5) / STEPS):
            layer.fill((*COLOR, 0))
            corners = [
                (
                    half + zoom * radius * math.cos(turn + k * math.tau / SIDES),
                    half + zoom * radius * math.sin(turn + k * math.tau / SIDES),
                )
                for k in range(SIDES)
            ]
            pygame.draw.polygon(layer, (*COLOR, round(alpha)), corners)
            place = (center + round(zoom * x) - half, center + round(zoom * y) - half)
            canvas.blit(layer, place)
        size = canvas.get_width() // SUPERSAMPLE
        small = pygame.transform.smoothscale(canvas, (size, size))
        shown = small.get_bounding_rect()
        cut = small.subsurface(shown).copy()
        return cut, shown.left - size // 2, shown.top - size // 2


def _puff_pentagons(look: int, t: float):
    """The pieces spread out and grow while the puff fades."""
    angle = look * math.tau / PUFF_LOOKS
    cos, sin = math.cos(angle), math.sin(angle)
    spread = 0.7 + 0.6 * t
    for k, (x, y, radius, alpha) in enumerate(PUFF_PIECES):
        yield (
            spread * (x * cos - y * sin),
            spread * (x * sin + y * cos),
            radius * (0.7 + 0.6 * t),
            min(255, alpha * 2 * (1 - t)),
            angle + k,
        )


def _trail_pentagons(look: int, t: float):
    start, end = TRAIL_RADIUS
    yield 0, 0, start + (end - start) * t, TRAIL_ALPHA * (1 - t), look * 0.7


class ShotSmoke:
    def __init__(self) -> None:
        self.puffs: deque[_Piece] = deque()
        self.trail: deque[_Piece] = deque(maxlen=MAX_TRAIL)
        self._count = 0  # pieces made: picks the look and drift of the next
        self._puff_looks = _Looks(PUFF_REACH, _puff_pentagons)
        self._trail_looks = _Looks(TRAIL_RADIUS[1] + 1, _trail_pentagons)

    def clear(self) -> None:
        self.puffs.clear()
        self.trail.clear()
        self._count = 0

    # ── events ────────────────────────────────────────────────────────────────

    def cannon_fired(self, tip: Vector2, forward: Vector2, now_ms: float) -> None:
        """A cannon fired: its barrel's tip (world) and the way it points."""
        _forget_old(self.puffs, now_ms - PUFF_LIFE_MS)
        if len(self.puffs) >= MAX_PUFFS:
            return
        x, y = tip + forward * PUFF_FORWARD
        self._count += 1
        self.puffs.append(_Piece(now_ms, x, y, 0, 0, self._count % PUFF_LOOKS))

    def missile_moved(self, missile: Projectile, now_ms: float) -> None:
        """A missile flew on: a piece every TRAIL_SPACING px of the way its tail
        made since the last one."""
        angle = math.radians(missile.angle)
        forward = Vector2(math.cos(angle), math.sin(angle))
        tail = missile.position - forward * missile.tail_length
        last = missile.smoked_to
        if last is None:
            missile.smoked_to = tail
            return
        way = tail - last
        pieces = int(way.length() / TRAIL_SPACING)
        if pieces == 0:
            return
        step = way.normalize() * TRAIL_SPACING
        launcher = missile.tower.position
        for _ in range(pieces):
            last = last + step
            if last.distance_to(launcher) >= TRAIL_CLEARANCE:
                self._add_trail(last, forward, now_ms)
        missile.smoked_to = last

    def _add_trail(self, at: Vector2, forward: Vector2, now_ms: float) -> None:
        self._count += 1
        drift = TRAIL_DRIFT[self._count % len(TRAIL_DRIFT)]
        self.trail.append(
            _Piece(
                now_ms,
                at.x,
                at.y,
                -forward.y * drift,
                forward.x * drift,
                self._count % TRAIL_LOOKS,
            )
        )

    # ── draw ──────────────────────────────────────────────────────────────────

    def draw(self, surface: pygame.Surface, camera, now_ms: float) -> None:
        """Every piece still showing and in view, through the camera."""
        kinds = (
            (self.trail, TRAIL_LIFE_MS, self._trail_looks),
            (self.puffs, PUFF_LIFE_MS, self._puff_looks),
        )
        for pieces, life_ms, looks in kinds:
            _forget_old(pieces, now_ms - life_ms)
            if pieces:
                blits = _blits(pieces, life_ms, looks, surface, camera, now_ms)
                surface.fblits(blits, ALPHA_BLIT)


def _forget_old(pieces: deque[_Piece], born_by: float) -> None:
    while pieces and pieces[0].born_ms <= born_by:
        pieces.popleft()


def _blits(pieces, life_ms: float, looks: _Looks, surface, camera, now_ms) -> list:
    scale = camera.scale
    left, top = camera.world_to_screen((0, 0))
    view = surface.get_clip()
    # What is seen, in world px, and as far around it as a piece reaches.
    first_x, first_y = camera.screen_to_world(view.topleft) - (REACH, REACH)
    last_x, last_y = camera.screen_to_world(view.bottomright) + (REACH, REACH)
    blits = []
    for born_ms, x, y, drift_x, drift_y, look in pieces:
        if not (first_x < x < last_x and first_y < y < last_y):
            continue
        t = (now_ms - born_ms) / life_ms
        image, corner_x, corner_y = looks.image(look, int(t * STEPS), scale)
        corner = (
            int(left + (x + drift_x * t) * scale) + corner_x,
            int(top + (y + drift_y * t) * scale) + corner_y,
        )
        blits.append((image, corner))
    return blits
