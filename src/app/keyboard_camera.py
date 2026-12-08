"""The keyboard camera: W/A/S/D or the arrow keys (the Move keys of Settings > KEYS,
so W/A/S/D follow a rebind and the arrows always work), held, scroll the map in a
battle. It reads the keys' state each frame (`pygame.key.get_pressed()`), not
their KEYDOWN and KEYUP events, so a key released while the window had no focus,
a popup was open or the page changed can't stay "held". Whether it may scroll
at all (focus, popups, a drag) is Game's call; this module has the keys and the
step."""

import math

import pygame
from pygame.math import Vector2

from pygamine import Camera

from app.key_bindings import KeyBindings

# Held with one of these, a key is a shortcut (or Alt+Shift, a layout switch),
# not a scroll.
CHORD_MODS = pygame.KMOD_CTRL | pygame.KMOD_ALT | pygame.KMOD_META


def direction(bindings: KeyBindings) -> tuple[int, int]:
    """The way the held keys point, each axis -1, 0 or 1 (+x right, +y down):
    opposite keys cancel out, and two keys of one direction (W and Up) count
    once. (0, 0) while Ctrl, Alt or Meta is held."""
    if pygame.key.get_mods() & CHORD_MODS:
        return 0, 0
    pressed = pygame.key.get_pressed()

    def held(action: str) -> int:
        return int(any(pressed[key] for key in bindings.keys_for(action)))

    return held("move_right") - held("move_left"), held("move_down") - held("move_up")


def center_of(camera: Camera) -> Vector2:
    """The world point at the viewport's exact center (not `rect.center`, which
    rounds down to whole pixels)."""
    rect = camera.rect
    return camera.screen_to_world(
        (rect.left + rect.width / 2, rect.top + rect.height / 2)
    )


def scroll(camera: Camera, keys: tuple[int, int], step: float, moved: Vector2) -> None:
    """Scrolls the map `step` screen px toward `keys` (from `direction()`; a
    diagonal is `step` in total, not on each axis). `moved` is how far
    something else already scrolled it this frame, in screen px in the same
    direction (the edge scroll's): on each axis the two together stay within
    `step`."""
    length = math.hypot(*keys)
    if not length or not step:
        return
    wanted = Vector2(keys) * (step / length)
    for axis in (0, 1):
        total = max(-step, min(step, moved[axis] + wanted[axis]))
        wanted[axis] = total - moved[axis]
    if wanted.length_squared() == 0:
        return
    camera.center_on(center_of(camera) + wanted / camera.scale)


def moved_since(camera: Camera, before: Vector2) -> Vector2:
    """How far the viewport has scrolled since its center was at the world
    point `before` (`center_of()`), in screen px, +x right and +y down."""
    return (center_of(camera) - before) * camera.scale
