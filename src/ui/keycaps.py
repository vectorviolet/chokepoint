"""Drawn keycaps for the Settings > KEYS tab (no image assets).

A keycap is a light rounded key with a darker edge below it and the key's name in
Fira Sans Bold, as wide as the name needs (and cut or shrunk when a name is very
long), or of a fixed width in a group of keys. An arrow key shows a drawn arrow,
a fixed key is gray, and the key a row waits for is a yellow keycap.

`KeycapRenderer` draws and caches the keycaps for one UI scale; `KeyCaps` is the
panel object (type `key_caps` in `config/panels.yaml`) that draws one row's (or
one group key's) keycaps at their place. What to draw (`CapSpec`s) comes from a callback, so this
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
# A keycap of a fixed width (a group's) has less room beside its name, and the
# name can get smaller.
FIXED_PADDING: Final = 4
FIXED_MIN_FONT_SIZE: Final = 12
PROMPT_MARGIN: Final = 28  # a group's prompt ends this far from the column's edge
PROMPT_GAP: Final = 8  # and starts at least this far after the group's title
ARROW_SIZE: Final = 22
GAP: Final = 10  # between the keycaps of a row
RIGHT_MARGIN: Final = 16  # the keycaps stay this far from their row's right edge
SUPERSAMPLE: Final = 4  # the drawn symbols are drawn this much larger, then shrunk

CUT: Final = ".."


@dataclass(frozen=True)
class CapSpec:
    """One keycap: its name (or an arrow), whether it is fixed (gray), how it looks."""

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
        self._cache: dict[tuple[CapSpec, int | None, int | None], pygame.Surface] = {}

    def render(
        self, spec: CapSpec, max_width: int | None = None, width: int | None = None
    ) -> pygame.Surface:
        """The keycap of `spec`, at most `max_width` px wide (screen px; the
        default is the design's limit: a longer name shrinks, then is cut), or
        exactly `width` px wide (the name shrinks further, then is cut)."""
        key = (spec, max_width, width)
        surface = self._cache.get(key)
        if surface is None:
            surface = self._cache[key] = self._draw(spec, max_width, width)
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

    def _draw(
        self, spec: CapSpec, max_width: int | None, fixed: int | None
    ) -> pygame.Surface:
        scale = self.scale
        if spec.locked:
            face, edge, ink = LOCKED_FACE, LOCKED_EDGE, LOCKED_TEXT
        else:
            face, edge, ink = FACE_COLORS[spec.look], EDGE_COLORS[spec.look], TEXT_COLOR
        symbol = self._symbol(spec, ink, max_width, fixed)
        width = fixed
        if width is None:
            width = symbol.get_width() + 2 * _scaled(PADDING, scale)
            width = max(width, _scaled(MIN_WIDTH, scale))
        face_height = _scaled(HEIGHT, scale)
        edge_height = _scaled(EDGE, scale)
        radius = _scaled(RADIUS, scale)
        cap = pygame.Surface((width, face_height + edge_height), pygame.SRCALPHA)
        pygame.draw.rect(
            cap, edge, (0, edge_height, width, face_height), border_radius=radius
        )
        pygame.draw.rect(cap, face, (0, 0, width, face_height), border_radius=radius)
        drop = 0 if spec.arrow else _scaled(TEXT_DROP, scale)
        cap.blit(symbol, symbol.get_rect(center=(width // 2, face_height // 2 + drop)))
        return cap

    def _symbol(
        self,
        spec: CapSpec,
        ink: tuple[int, int, int],
        max_width: int | None,
        fixed: int | None,
    ) -> pygame.Surface:
        if spec.arrow is not None:
            return _arrow(spec.arrow, _scaled(ARROW_SIZE, self.scale), ink)
        padding, smallest = PADDING, MIN_FONT_SIZE
        if fixed is not None:
            padding, smallest = FIXED_PADDING, FIXED_MIN_FONT_SIZE
            max_width = fixed
        elif max_width is None:
            max_width = _scaled(
                MAX_WAITING_WIDTH if spec.look != NORMAL else MAX_WIDTH, self.scale
            )
        return fit_text(
            self._font,
            spec.text,
            ink,
            max_width - 2 * _scaled(padding, self.scale),
            _scaled(FONT_SIZE, self.scale),
            _scaled(smallest, self.scale),
        )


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


class KeyCaps(GameObject):
    """Keycaps (type `key_caps` in `config/panels.yaml`): a child of a row or of
    a group key, drawing the keycaps `specs()` returns, centered on its height:
    left to right from `caps_x` in, each `width` px wide if that is set. With
    `after` (the rect of a group's title) it is instead the group's prompt,
    right-aligned in what the title leaves free."""

    def __init__(
        self,
        parent: Transform,
        pos: Any,
        size: tuple[int, int],
        *,
        renderer: KeycapRenderer,
        specs: Callable[[], list[CapSpec]],
        caps_x: int,
        width: int | None = None,
        after: Callable[[], pygame.Rect] | None = None,
    ) -> None:
        super().__init__()
        self.rect.size = size
        self.rect.set_parent(parent)
        self.rect.set_position(pos)
        self._renderer = renderer
        self._specs = specs
        self._caps_x = caps_x
        self._width = width
        self._after = after

    def _caps(self) -> list[tuple[pygame.Surface, pygame.Rect]]:
        """Each keycap's picture and where it is drawn now (screen px). When the
        keycaps together are wider than the row has room for, the first one (the
        player's key, with the longest name) is made narrower."""
        scale = self._renderer.scale
        specs = self._specs()
        if self._after is not None:
            return [self._prompt(spec) for spec in specs]
        images = [self._renderer.render(spec, width=self._width) for spec in specs]
        gap = _scaled(GAP, scale)
        left = self.rect.x + self._caps_x
        room = self.rect.right - _scaled(RIGHT_MARGIN, scale) - left
        excess = sum(i.get_width() for i in images) + gap * (len(images) - 1) - room
        if excess > 0 and self._width is None:
            images[0] = self._renderer.render(
                specs[0], max(images[0].get_width() - excess, _scaled(MIN_WIDTH, scale))
            )
        caps = []
        for image in images:
            rect = image.get_rect(midleft=(left, self.rect.centery))
            caps.append((image, rect))
            left = rect.right + gap
        return caps

    def _prompt(self, spec: CapSpec) -> tuple[pygame.Surface, pygame.Rect]:
        """The prompt's picture and place: no wider than what is left after the
        group's title."""
        assert self._after is not None
        scale = self._renderer.scale
        right = self.rect.right - _scaled(PROMPT_MARGIN, scale)
        room = right - self._after().right - _scaled(PROMPT_GAP, scale)
        image = self._renderer.render(
            spec, min(room, _scaled(MAX_WAITING_WIDTH, scale))
        )
        return image, image.get_rect(midright=(right, self.rect.centery))

    def cap_rects(self) -> list[pygame.Rect]:
        """Where each keycap is drawn now (screen px)."""
        return [rect for _, rect in self._caps()]

    def fixed_rects(self) -> list[pygame.Rect]:
        """Where each gray (fixed) keycap is drawn now; none while hidden."""
        if not self.active:
            return []
        return [
            rect for spec, (_, rect) in zip(self._specs(), self._caps()) if spec.locked
        ]

    def draw(self, surface: pygame.Surface) -> None:
        if not self.active:
            return
        for image, rect in self._caps():
            surface.blit(image, rect, special_flags=ALPHA_BLIT)


def make_key_caps_factory(
    renderer: KeycapRenderer,
    specs_for: Callable[[str, str], list[CapSpec]],
    rect_of: Callable[[str], pygame.Rect],
) -> Callable[[dict, Transform], KeyCaps]:
    """The panel loader's factory for `type: key_caps`. `specs_for(action, part)`
    says which keycaps the object shows now and `rect_of(name)` is a settings
    object's rect (a prompt's `after:`); `renderer` draws the keycaps at the
    loader's UI scale (which scales `size` and `position`, not `caps_x` and
    `width`)."""

    def make(cfg: dict, parent: Transform) -> KeyCaps:
        action, part = cfg["action"], cfg.get("part", "row")
        width = cfg.get("width")
        title = cfg.get("after")
        return KeyCaps(
            parent,
            cfg["position"],
            tuple(cfg["size"]),
            renderer=renderer,
            specs=lambda: specs_for(action, part),
            caps_x=round(cfg["caps_x"] * renderer.scale),
            width=None if width is None else _scaled(width, renderer.scale),
            after=None if title is None else lambda: rect_of(title),
        )

    return make
