"""Draws the ground towers: a map can hold over a thousand (issue #303).

The picture is every platform, then the selected tower's range ring, then every
turret, top row first and each row from the left: a barrel reaches over the next
tile, and the platform there must not cover its tip (#305). Each sprite is the
surface that the tower's own `draw()` shows, at the same pixels. What is saved is
the work around it:

- the towers out of view are skipped;
- the sprites are handed to pygame in one call (`Surface.fblits`), kept from
  frame to frame: only a turret that turned is placed again, and all of them when
  the camera moves or the list of towers changes;
- a turret reaches no farther than the next row, so without a ring to draw in
  between, a row's turrets follow the next row's platforms: the same picture, but
  one pass over the screen's memory instead of two (0.7 of 5.4 ms on a full map);
- a sprite scaled for the zoom is kept while the zoom stays, up to
  MAX_SCALED_BYTES in all.

It holds towers and surfaces only, never the battle that owns it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pygame

from pygamine.util.blend import ALPHA_BLIT

if TYPE_CHECKING:
    from gameplay.towers import BaseTower, GroundTower
    from ui.hit_feedback import HitFeedback

# World px from a tower's center that no part of its sprites reaches past, at any
# angle (a turret drawn forward of the center included): a tower whose center is
# farther than this out of view isn't seen.
SPRITE_REACH = 64
# The scaled sprites' bound. Measured with cannons on the whole map, turned every
# way (182 pictures): 1.8 MiB zoomed out to fit, 4.6 at zoom 1, 18.3 at zoom 2.
# Past the bound all are dropped and those still in use are scaled again.
MAX_SCALED_BYTES = 32 * 1024 * 1024

_Blit = tuple[pygame.Surface, tuple[int, int]]
_PLATFORM, _TURRET = 0, 1


class TowerPainter:
    def __init__(self) -> None:
        self._scale: float | None = None
        # Sprite -> (it at the current zoom, half its width, half its height)
        self._scaled: dict[pygame.Surface, tuple[pygame.Surface, int, int]] = {}
        self.scaled_bytes = 0
        self._towers: list[BaseTower] = []  # what _order was made from
        self._ring = False  # and whether a ring goes under the turrets
        self._order: list[tuple[int, GroundTower]] = []  # (_PLATFORM or _TURRET, whose)
        self._view: tuple | None = None  # what the lists below were made for
        self._blits: list[_Blit] = []  # the parts in view
        # The turrets among them: (tower, its place in _blits), and the sprite
        # each was placed with. The same sprite is at the same angle, so at the
        # same place.
        self._turrets: list[tuple[GroundTower, int]] = []
        self._placed: list[pygame.Surface | None] = []
        self._nothing = (pygame.Surface((1, 1), pygame.SRCALPHA), (0, 0))

    def draw(
        self,
        surface: pygame.Surface,
        camera,
        towers: list[BaseTower],
        selected: BaseTower | None,
        hit_feedback: HitFeedback | None,
    ) -> None:
        """Draws the ground towers among `towers`, with the range ring of the
        `selected` one and `hit_feedback`'s white flash right over a hit one."""
        ringed = (
            selected
            if selected is not None
            and not selected.is_flying
            and not selected.is_destroyed()  # a wreck has no ring
            and any(tower is selected for tower in towers)
            else None
        )
        self._look(surface, camera, towers, ringed is not None)
        self._place_turrets(camera)
        blits = self._blits
        done = 0
        if ringed is not None:
            done = self._turrets[0][1] if self._turrets else len(blits)
            surface.fblits(blits[:done], ALPHA_BLIT)
            ringed.draw_range(surface, camera)
        flashing = set() if hit_feedback is None else hit_feedback.flashing_ids()
        if flashing:
            assert hit_feedback is not None
            for tower, place in self._turrets:
                if id(tower) in flashing:
                    surface.fblits(blits[done : place + 1], ALPHA_BLIT)
                    done = place + 1
                    hit_feedback.draw_flash(surface, camera, tower)
        surface.fblits(blits[done:] if done else blits, ALPHA_BLIT)

    def _look(
        self, surface: pygame.Surface, camera, towers: list[BaseTower], ring: bool
    ) -> None:
        """Brings what is kept up to date with the view and the towers."""
        if camera.scale != self._scale:
            self._scale = camera.scale
            self._drop_scaled()
        if ring != self._ring or towers != self._towers:  # the same objects
            self._ring = ring
            self._towers = list(towers)
            self._order = _drawing_order(towers, ring)
            self._view = None
        clip = surface.get_clip()
        view = (tuple(camera.world_to_screen((0, 0))), camera.scale, tuple(clip))
        if view == self._view:
            return
        self._view = view
        reach = int(SPRITE_REACH * camera.scale) + 2  # 2: rounding
        seen = clip.inflate(2 * reach, 2 * reach)
        self._blits = []
        self._turrets = []
        for part, tower in self._order:
            if not seen.collidepoint(camera.world_to_screen(tower.position)):
                continue
            if part == _TURRET:
                self._turrets.append((tower, len(self._blits)))
                self._blits.append(self._nothing)
            else:
                self._blits.append(self._place(camera, tower.platform))
        self._placed = [None] * len(self._turrets)

    def _place_turrets(self, camera) -> None:
        """Puts each turret that turned since the last frame in its new place."""
        placed = self._placed
        for i, (tower, place) in enumerate(self._turrets):
            hp = tower.hp
            image = tower.rotated_image if tower.is_rotated else tower.image
            if hp is not None and hp <= 0:
                image = None  # a wreck: the platform alone
            if placed[i] is not image:
                placed[i] = image
                self._blits[place] = (
                    self._nothing if image is None else self._place(camera, tower)
                )

    def _place(self, camera, sprite) -> _Blit:
        """A platform's or turret's blit, placed as Camera.draw() places it."""
        image = sprite.image
        scaled, half_width, half_height = self._scaled.get(image) or self._scale_sprite(
            camera, image
        )
        center = camera.world_to_screen(sprite.rect.center)
        return scaled, (int(center.x) - half_width, int(center.y) - half_height)

    def _scale_sprite(
        self, camera, image: pygame.Surface
    ) -> tuple[pygame.Surface, int, int]:
        sprite = camera.scale_image(image)
        width, height = sprite.get_size()
        size = width * height * sprite.get_bytesize()
        if self.scaled_bytes + size > MAX_SCALED_BYTES:
            self._drop_scaled()
        self.scaled_bytes += size
        entry = self._scaled[image] = (sprite, width // 2, height // 2)
        return entry

    def _drop_scaled(self) -> None:
        self._scaled.clear()
        self.scaled_bytes = 0


def _drawing_order(
    towers: list[BaseTower], ring: bool
) -> list[tuple[int, GroundTower]]:
    """The ground towers' parts: with a `ring` all platforms, then all turrets;
    else a row's turrets right after the next row's platforms."""

    def key(part_of: tuple[int, GroundTower]) -> tuple:
        part, tower = part_of
        band = 0 if ring else tower.row + part
        return band, part, tower.row, tower.col

    ground = [cast("GroundTower", tower) for tower in towers if not tower.is_flying]
    parts = [(part, tower) for part in (_PLATFORM, _TURRET) for tower in ground]
    return sorted(parts, key=key)
