"""Drawn keycaps for the Settings > KEYS tab (no image assets).

A keycap is a light rounded key with a darker edge below it and the key's name in
Fira Sans Bold, as wide as the name needs (and cut or shrunk when a name is very
long). An arrow key shows a drawn arrow, a locked key is dimmed and carries a small
drawn lock, and the key a row waits for is a yellow keycap with a prompt.

`KeycapRenderer` draws and caches the keycaps for one UI scale; `KeyCaps` is the
panel object (type `key_caps` in `config/panels.yaml`) that draws one row's keycaps
at its place in the row. What to draw (`CapSpec`s) comes from a callback, so this
module knows nothing about bindings.

The numbers are for the 1920x1080 layout; `scale` is the UI scale (`Game.ui_scale`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Final

import pygame

from pygamine import ALPHA_BLIT, GameObject, Transform

# How a keycap looks.
NORMAL: Final = "normal"
WAITING: Final = "waiting"  # the key this row waits for
REFUSED: Final = "refused"  # the waiting keycap after a reserved key

FACE_COLORS: Final = {
    NORMAL: (236, 238, 242),
    WAITING: (255, 204, 0),
    REFUSED: (240, 122, 112),
}
EDGE_COLORS: Final = {
    NORMAL: (146, 152, 164),
    WAITING: (170, 134, 0),
    REFUSED: (156, 70, 64),
}
TEXT_COLOR: Final = (38, 42, 50)
LOCKED_FACE: Final = (118, 122, 130)
LOCKED_EDGE: Final = (66, 69, 76)
LOCKED_TEXT: Final = (30, 32, 38)

HEIGHT: Final = 46  # the face; the edge below it adds EDGE
EDGE: Final = 6
RADIUS: Final = 9
PADDING: Final = 16  # each side of the name
MIN_WIDTH: Final = 52
FONT_SIZE: Final = 26
# The keycaps in the HUD's tooltips are this much smaller than the KEYS tab's.
TOOLTIP_SCALE: Final = 0.75
TEXT_DROP: Final = 2  # the name sits this low on the face (the font's own spacing)
MIN_FONT_SIZE: Final = 15
MAX_WIDTH: Final = 190  # a normal keycap; a longer name shrinks, then is cut
MAX_WAITING_WIDTH: Final = 216
LOCK_SIZE: Final = (14, 17)  # the lock beside a locked key's name
LOCK_GAP: Final = 6
ARROW_SIZE: Final = 22
GAP: Final = 10  # between the keycaps of a row
RIGHT_MARGIN: Final = 16  # the keycaps stay this far from their row's right edge
SUPERSAMPLE: Final = 4  # the drawn symbols are drawn this much larger, then shrunk

CUT: Final = ".."


@dataclass(frozen=True)
class CapSpec:
    """One keycap: its name (or an arrow), whether it is locked, how it looks."""

    text: str = ""
    arrow: str | None = None  # "up", "down", "left" or "right" instead of the name
    locked: bool = False
    look: str = NORMAL


def _scaled(value: float, scale: float) -> int:
    return max(1, round(value * scale))


def fit_text(
    font_at: Callable[[int], pygame.font.Font],
    text: str,
    color: tuple[int, int, int],
    max_width: int,
    size: int,
    min_size: int,
) -> pygame.Surface:
    """`text` rendered at the largest size from `size` down to `min_size` (with
    the font `font_at(size)`) that fits `max_width`; a name still too wide at the
    smallest size is cut (with `..`) until it fits (at least one letter stays)."""
    for point in range(size, min_size - 1, -1):
        image = font_at(point).render(text, True, color)
        if image.get_width() <= max_width:
            return image
    font = font_at(min_size)
    while len(text) > 1:
        text = text[:-1]
        image = font.render(text.rstrip() + CUT, True, color)
        if image.get_width() <= max_width:
            return image
    return font.render(text + CUT, True, color)


class KeycapRenderer:
    """Draws keycaps at one UI scale and keeps them (they are drawn again only
    when a different keycap is asked for)."""

    def __init__(self, font_path: str, scale: float) -> None:
        self._font_path = font_path
        self.scale = scale
        self._fonts: dict[int, pygame.font.Font] = {}
        self._cache: dict[tuple[CapSpec, int | None], pygame.Surface] = {}

    def render(self, spec: CapSpec, max_width: int | None = None) -> pygame.Surface:
        """The keycap of `spec`, at most `max_width` px wide (screen px; the
        default is the design's limit: a longer name shrinks, then is cut)."""
        key = (spec, max_width)
        surface = self._cache.get(key)
        if surface is None:
            surface = self._cache[key] = self._draw(spec, max_width)
        return surface

    # -- sizes ------------------------------------------------------------

    @property
    def height(self) -> int:
        """The whole keycap's height, edge included."""
        return _scaled(HEIGHT + EDGE, self.scale)

    def _font(self, size: int) -> pygame.font.Font:
        font = self._fonts.get(size)
        if font is None:
            font = self._fonts[size] = pygame.font.Font(self._font_path, size)
        return font

    # -- drawing ----------------------------------------------------------

    def _draw(self, spec: CapSpec, max_width: int | None) -> pygame.Surface:
        scale = self.scale
        if spec.locked:
            face, edge, ink = LOCKED_FACE, LOCKED_EDGE, LOCKED_TEXT
        else:
            face, edge, ink = FACE_COLORS[spec.look], EDGE_COLORS[spec.look], TEXT_COLOR
        symbol = self._symbol(spec, ink, max_width)
        lock = self._lock(ink) if spec.locked else None
        pad = _scaled(PADDING, scale)
        width = symbol.get_width() + 2 * pad
        if lock is not None:
            width += lock.get_width() + _scaled(LOCK_GAP, scale)
        width = max(width, _scaled(MIN_WIDTH, scale))
        face_height = _scaled(HEIGHT, scale)
        edge_height = _scaled(EDGE, scale)
        radius = _scaled(RADIUS, scale)
        cap = pygame.Surface((width, face_height + edge_height), pygame.SRCALPHA)
        pygame.draw.rect(
            cap, edge, (0, edge_height, width, face_height), border_radius=radius
        )
        pygame.draw.rect(cap, face, (0, 0, width, face_height), border_radius=radius)
        # The name (or arrow) and the lock sit together in the middle of the face.
        content = symbol.get_width()
        if lock is not None:
            content += lock.get_width() + _scaled(LOCK_GAP, scale)
        x = (width - content) // 2
        drop = 0 if spec.arrow else _scaled(TEXT_DROP, scale)
        cap.blit(symbol, symbol.get_rect(midleft=(x, face_height // 2 + drop)))
        if lock is not None:
            x += symbol.get_width() + _scaled(LOCK_GAP, scale)
            cap.blit(lock, lock.get_rect(midleft=(x, face_height // 2)))
        return cap

    def _symbol(
        self, spec: CapSpec, ink: tuple[int, int, int], max_width: int | None
    ) -> pygame.Surface:
        if spec.arrow is not None:
            return _arrow(spec.arrow, _scaled(ARROW_SIZE, self.scale), ink)
        if max_width is None:
            max_width = _scaled(
                MAX_WAITING_WIDTH if spec.look != NORMAL else MAX_WIDTH, self.scale
            )
        room = max_width - 2 * _scaled(PADDING, self.scale)
        if spec.locked:
            room -= _scaled(LOCK_SIZE[0] + LOCK_GAP, self.scale)
        return fit_text(
            self._font,
            spec.text,
            ink,
            room,
            _scaled(FONT_SIZE, self.scale),
            _scaled(MIN_FONT_SIZE, self.scale),
        )

    def _lock(self, ink: tuple[int, int, int]) -> pygame.Surface:
        width, height = (_scaled(n, self.scale) for n in LOCK_SIZE)
        return _padlock(width, height, ink)


def _shrunk(big: pygame.Surface, size: tuple[int, int]) -> pygame.Surface:
    return pygame.transform.smoothscale(big, size)


def _arrow(direction: str, size: int, ink: tuple[int, int, int]) -> pygame.Surface:
    """A solid arrow (a shaft and a head) pointing `direction`, `size` px square."""
    big = size * SUPERSAMPLE
    canvas = pygame.Surface((big, big), pygame.SRCALPHA)
    mid = big // 2
    shaft = big // 8
    head = big * 5 // 12
    pygame.draw.polygon(
        canvas,
        ink,
        [
            (mid, 0),  # up: the tip, then clockwise
            (big - big // 12, head + big // 12),
            (mid + shaft, head + big // 12),
            (mid + shaft, big),
            (mid - shaft, big),
            (mid - shaft, head + big // 12),
            (big // 12, head + big // 12),
        ],
    )
    turns = {"up": 0, "left": 1, "down": 2, "right": 3}[direction]
    return _shrunk(pygame.transform.rotate(canvas, 90 * turns), (size, size))


def _padlock(width: int, height: int, ink: tuple[int, int, int]) -> pygame.Surface:
    """A small closed padlock: a rounded body with a shackle over it."""
    big_w, big_h = width * SUPERSAMPLE, height * SUPERSAMPLE
    canvas = pygame.Surface((big_w, big_h), pygame.SRCALPHA)
    body_top = big_h * 9 // 20
    thickness = max(2, big_w // 7)
    pygame.draw.rect(
        canvas,
        ink,
        (0, body_top, big_w, big_h - body_top),
        border_radius=max(2, big_w // 6),
    )
    shackle = pygame.Rect(big_w // 5, 0, big_w * 3 // 5, body_top * 2)
    pygame.draw.arc(canvas, ink, shackle, 0, 3.14159265, thickness)
    pygame.draw.line(
        canvas,
        ink,
        (shackle.left + thickness // 2, shackle.centery),
        (shackle.left + thickness // 2, body_top),
        thickness,
    )
    pygame.draw.line(
        canvas,
        ink,
        (shackle.right - thickness // 2 - 1, shackle.centery),
        (shackle.right - thickness // 2 - 1, body_top),
        thickness,
    )
    return _shrunk(canvas, (width, height))


class KeyCaps(GameObject):
    """One row's keycaps (type `key_caps` in `config/panels.yaml`): a child of the
    row, as large as the row, drawing the keycaps `specs()` returns left to right
    from `caps_x` in, each centered on the row's height."""

    def __init__(
        self,
        parent: Transform,
        pos: Any,
        size: tuple[int, int],
        *,
        renderer: KeycapRenderer,
        specs: Callable[[], list[CapSpec]],
        caps_x: int,
    ) -> None:
        super().__init__()
        self.rect.size = size
        self.rect.set_parent(parent)
        self.rect.set_position(pos)
        self._renderer = renderer
        self._specs = specs
        self._caps_x = caps_x

    def _caps(self) -> list[tuple[pygame.Surface, pygame.Rect]]:
        """Each keycap's picture and where it is drawn now (screen px). When the
        keycaps together are wider than the row has room for, the first one (the
        player's key, with the longest name) is made narrower."""
        scale = self._renderer.scale
        specs = self._specs()
        images = [self._renderer.render(spec) for spec in specs]
        gap = _scaled(GAP, scale)
        left = self.rect.x + self._caps_x
        room = self.rect.right - _scaled(RIGHT_MARGIN, scale) - left
        excess = sum(i.get_width() for i in images) + gap * (len(images) - 1) - room
        if excess > 0:
            images[0] = self._renderer.render(
                specs[0], max(images[0].get_width() - excess, _scaled(MIN_WIDTH, scale))
            )
        caps = []
        for image in images:
            rect = image.get_rect(midleft=(left, self.rect.centery))
            caps.append((image, rect))
            left = rect.right + gap
        return caps

    def cap_rects(self) -> list[pygame.Rect]:
        """Where each keycap is drawn now (screen px)."""
        return [rect for _, rect in self._caps()]

    def draw(self, surface: pygame.Surface) -> None:
        if not self.active:
            return
        for image, rect in self._caps():
            surface.blit(image, rect, special_flags=ALPHA_BLIT)


def make_key_caps_factory(
    renderer: KeycapRenderer,
    specs_for: Callable[[str], list[CapSpec]],
) -> Callable[[dict, Transform], KeyCaps]:
    """The panel loader's factory for `type: key_caps`. `specs_for(action)` says
    which keycaps the row of `action` shows now; `renderer` draws them at the
    loader's UI scale (which scales `size` and `position`, not `caps_x`)."""

    def make(cfg: dict, parent: Transform) -> KeyCaps:
        action = cfg["action"]
        return KeyCaps(
            parent,
            cfg["position"],
            tuple(cfg["size"]),
            renderer=renderer,
            specs=lambda: specs_for(action),
            caps_x=_scaled(cfg["caps_x"], renderer.scale),
        )

    return make
