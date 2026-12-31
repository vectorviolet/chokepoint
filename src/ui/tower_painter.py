"""Draws the ground towers: a map can hold over a thousand (issue #303).

The picture is the one that drawing each tower with its own `draw()` gives:
the same surfaces at the same pixels in the same order (platform, turret, next
tower; a turret or muzzle flash reaches over its neighbors, so the order
shows). What is saved is the work around it:

- the towers out of view are skipped;
- the sprites are handed to pygame in one call (`Surface.fblits`);
- where each tower stands on screen is kept until the camera or the list of
  towers changes;
- a sprite scaled for the zoom is kept while the zoom stays, up to
  MAX_SCALED_BYTES in all.

It holds towers and surfaces only, never the battle that owns it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

import pygame

from pygamine.util.blend import ALPHA_BLIT

if TYPE_CHECKING:
    from gameplay.towers import BaseTower

# World px from a tower's center that no part of its sprites reaches past, at any
# angle: a tower whose center is farther than this out of view isn't seen.
SPRITE_REACH = 64
# The scaled sprites' bound. Measured with cannons on the whole map, turned every
# way (182 pictures): 1.8 MiB zoomed out to fit, 4.6 at zoom 1, 18.3 at zoom 2.
# Past the bound all are dropped and those still in use are scaled again.
MAX_SCALED_BYTES = 32 * 1024 * 1024

# A tower, its center on screen and its platform's blit (None: out of view).
_Spot = tuple["BaseTower", int, int, tuple[pygame.Surface, tuple[int, int]] | None]


class TowerPainter:
    def __init__(self) -> None:
        self._scale: float | None = None
        # Sprite -> (it at the current zoom, half its width, half its height)
        self._scaled: dict[pygame.Surface, tuple[pygame.Surface, int, int]] = {}
        self.scaled_bytes = 0
        self._spots: list[_Spot] = []
        self._towers: list[BaseTower] = []  # what _spots was made from
        self._view: tuple | None = None  # and for which view

    def draw(
        self,
        surface: pygame.Surface,
        camera,
        towers: list[BaseTower],
        selected: BaseTower | None,
        flashing: set[int],
        draw_alone: Callable[[BaseTower, pygame.Surface, object], None],
    ) -> None:
        """Draws the ground towers among `towers`, in order. `draw_alone` draws
        the `selected` one, those with shots and those whose id() is in
        `flashing`: each has more to show than its two sprites."""
        self._look(surface, camera, towers)
        scaled = self._scaled
        blits: list = []
        for tower, x, y, platform in self._spots:
            if tower.bullets or tower is selected or id(tower) in flashing:
                surface.fblits(blits, ALPHA_BLIT)
                blits = []
                draw_alone(tower, surface, camera)
                continue
            if platform is None:
                continue
            blits.append(platform)
            if tower.is_destroyed():
                continue  # a wreck: the platform alone
            image = tower.rotated_image if tower.is_rotated else tower.image
            assert image is not None  # every tower is built with a sprite
            entry = scaled.get(image)
            if entry is None:
                entry = self._scale_sprite(camera, image)
            sprite, half_width, half_height = entry
            blits.append((sprite, (x - half_width, y - half_height)))
        surface.fblits(blits, ALPHA_BLIT)

    def _look(self, surface: pygame.Surface, camera, towers: list[BaseTower]) -> None:
        """Brings the kept sprites and spots up to date with the view."""
        if camera.scale != self._scale:
            self._scale = camera.scale
            self._drop_scaled()
        clip = surface.get_clip()
        view = (tuple(camera.world_to_screen((0, 0))), camera.scale, tuple(clip))
        if view == self._view and towers == self._towers:  # the same objects
            return
        self._view = view
        self._towers = list(towers)
        reach = int(SPRITE_REACH * camera.scale) + 2  # 2: rounding
        seen = clip.inflate(2 * reach, 2 * reach)
        self._spots = [
            self._spot(camera, tower, seen) for tower in towers if not tower.is_flying
        ]

    def _spot(self, camera, tower, seen: pygame.Rect) -> _Spot:
        """Placed as Camera.draw() places a sprite."""
        center = camera.world_to_screen(tower.rect.center)
        x, y = int(center.x), int(center.y)
        if not seen.collidepoint(x, y):
            return tower, x, y, None
        image = tower.platform.image
        sprite, half_width, half_height = self._scaled.get(image) or self._scale_sprite(
            camera, image
        )
        base = camera.world_to_screen(tower.platform.rect.center)
        corner = (int(base.x) - half_width, int(base.y) - half_height)
        return tower, x, y, (sprite, corner)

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
