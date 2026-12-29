"""The dark look (#22, #284): translucent black cards, opaque dark popups and
their buttons, and the one "selected" look of the game, a yellow outline for the
mouse and the keyboard alike. All of it is drawn here in code.

The widgets are panel objects (the types of `dark_factories()` in
config/panels.yaml), hoverable ones: the mouse, the keyboard focus and the hand
cursor work as for any button. Their lit look is drawn over them. `scale` is the
UI scale: the loader scales sizes and positions, the line widths and radii here
are the 1920x1080 layout's.

The buttons: `main_button` (green, the one main action of a page or popup),
`dark_button` (every other action), `danger_button` (red, destroys something),
`row_button` (a control on a Settings row, whose outline is the row's),
`dark_card` and `dark_bin` (the Play page), `outlined_button` (a button picture:
the battle's control panel).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Final

import pygame

from pygamine import ALPHA_BLIT, GameObject, HoverableStateObject, Transform

CARD_FILL: Final = (0, 0, 0, 195)
LIT_FILL: Final = (255, 255, 255, 34)
OUTLINE: Final = (255, 204, 0, 255)  # the Settings page's yellow
OUTLINE_WIDTH: Final = 5
CARD_RADIUS: Final = 14
BUTTON_RADIUS: Final = 10
# The buttons' fills, opaque so their contrast doesn't depend on what is behind.
MAIN_FILL: Final = (14, 127, 80, 255)  # green, dark enough for white text
SECONDARY_FILL: Final = (52, 55, 60, 255)
DANGER_FILL: Final = (196, 32, 58, 255)
POPUP_FILL: Final = (12, 14, 16, 255)
POPUP_BORDER: Final = (255, 255, 255, 56)
LIGHT: Final = (190, 195, 200)
WHITE: Final = (255, 255, 255)
BIN_IDLE: Final = (150, 156, 162)
BIN_LIT_FILL: Final = DANGER_FILL
RING_WIDTH: Final = 4  # the outline around a button picture


def _scaled(value: float, scale: float) -> int:
    return max(1, round(value * scale))


class Boxes:
    """Cached translucent rounded rectangles, filled or (with `width`) outlines."""

    def __init__(self) -> None:
        self._cache: dict[tuple, pygame.Surface] = {}

    def draw(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        color: tuple[int, ...],
        radius: int,
        width: int = 0,
    ) -> None:
        key = (rect.size, color, radius, width)
        box = self._cache.get(key)
        if box is None:
            box = pygame.Surface(rect.size, pygame.SRCALPHA)
            pygame.draw.rect(box, color, box.get_rect(), width, border_radius=radius)
            self._cache[key] = box
        surface.blit(box, rect, special_flags=ALPHA_BLIT)


def block(objects, blocked: bool) -> None:
    """Puts a popup over `objects` (or takes it away): behind one, none of the
    widgets here is under the mouse or lit, and any other hover is dropped."""
    for obj in objects:
        if isinstance(obj, _Interactive):
            obj.blocked = blocked
        if blocked and isinstance(obj, HoverableStateObject):
            obj.clear_hover()


class _Interactive(HoverableStateObject):
    """A hoverable object that only takes part while it is shown: an inactive one
    is never under the mouse, so it can't be focused or clicked. `blocked`: a
    popup is over it."""

    blocked = False

    def is_mouse_over(self, mouse_pos) -> bool:
        return self.active and not self.blocked and super().is_mouse_over(mouse_pos)

    @property
    def highlighted(self) -> bool:
        return not self.blocked and super().highlighted


class DarkButton(_Interactive):
    """A dark rounded rectangle, lit by the mouse or the keyboard focus. Its
    texts are child objects."""

    def __init__(
        self,
        parent: Transform,
        pos: Any,
        size: tuple[int, int],
        anchor: str,
        *,
        scale: float,
        fill: tuple[int, ...] = CARD_FILL,
        radius: int = CARD_RADIUS,
        outline: bool = True,
    ) -> None:
        super().__init__(parent=parent, pos=pos, size=size, anchor=anchor)
        self.add_surface(None, pygame.Surface((1, 1), pygame.SRCALPHA))
        self._scale = scale
        self._fill = tuple(fill)
        self._radius = _scaled(radius, scale)
        self._outline = outline
        self._boxes = Boxes()

    def draw(self, surface: pygame.Surface) -> None:
        if not self.active:
            return
        self._boxes.draw(surface, self.rect, self._fill, self._radius)
        if not self.highlighted:
            return
        self._boxes.draw(surface, self.rect, LIT_FILL, self._radius)
        if self._outline:
            width = _scaled(OUTLINE_WIDTH, self._scale)
            self._boxes.draw(surface, self.rect, OUTLINE, self._radius, width)


class DarkCard(DarkButton):
    """A DarkButton that can stand empty (a plus is drawn on it), be `locked`
    (shown, but never lit or clicked) and leave a hole for a control lying on it
    (`cutout`): over that control the card isn't under the mouse, so only one of
    the two is lit and a click reaches one."""

    empty = False
    locked = False
    cutout: GameObject | None = None

    PLUS_LENGTH: Final = 84
    PLUS_WIDTH: Final = 12
    PLUS_OFFSET: Final = -53  # its center, from the card's

    def is_mouse_over(self, mouse_pos) -> bool:
        if self.locked or mouse_pos is None:
            return False
        hole = self.cutout
        if hole is not None and hole.active and hole.rect.collidepoint(mouse_pos):
            return False
        return super().is_mouse_over(mouse_pos)

    def draw(self, surface: pygame.Surface) -> None:
        super().draw(surface)
        if not (self.active and self.empty):
            return
        length = _scaled(self.PLUS_LENGTH, self._scale)
        width = _scaled(self.PLUS_WIDTH, self._scale)
        color = WHITE if self.highlighted else LIGHT
        x, y = self.rect.center
        center = (x, y + round(self.PLUS_OFFSET * self._scale))
        for size in ((length, width), (width, length)):
            bar = pygame.Rect((0, 0), size)
            bar.center = center
            pygame.draw.rect(surface, color, bar, border_radius=width // 3)


class BinButton(_Interactive):
    """Delete: a small bin, gray until lit, then white on red."""

    # The bin's lines in a 64x64 box.
    LINES: Final = (
        ((16, 20), (48, 20)),  # lid
        ((26, 20), (26, 13), (38, 13), (38, 20)),  # handle
        ((20, 21), (22, 51), (42, 51), (44, 21)),  # can
        ((28, 28), (28, 43)),  # ribs
        ((36, 28), (36, 43)),
    )

    def __init__(
        self,
        parent: Transform,
        pos: Any,
        size: tuple[int, int],
        anchor: str,
        *,
        scale: float,
    ) -> None:
        super().__init__(parent=parent, pos=pos, size=size, anchor=anchor)
        self.add_surface(None, pygame.Surface((1, 1), pygame.SRCALPHA))
        self._scale = scale
        self._boxes = Boxes()

    def draw(self, surface: pygame.Surface) -> None:
        if not self.active:
            return
        color = BIN_IDLE
        if self.highlighted:
            radius = _scaled(BUTTON_RADIUS, self._scale)
            self._boxes.draw(surface, self.rect, BIN_LIT_FILL, radius)
            width = _scaled(OUTLINE_WIDTH, self._scale)
            self._boxes.draw(surface, self.rect, OUTLINE, radius, width)
            color = WHITE
        ratio = self.rect.w / 64
        width = max(2, round(4 * ratio))
        for line in self.LINES:
            points = [
                (self.rect.x + x * ratio, self.rect.y + y * ratio) for x, y in line
            ]
            pygame.draw.lines(surface, color, False, points, width)


class OutlinedButton(_Interactive):
    """A button picture, lit by a yellow outline around it (inside it wouldn't
    show on the yellow one). Grayed (a `...disabled` state) it is never lit."""

    def __init__(
        self,
        parent: Transform,
        pos: Any,
        size: tuple[int, int],
        anchor: str,
        *,
        scale: float,
        image_path: Any,
        nine_slice: int,
    ) -> None:
        super().__init__(
            parent=parent,
            pos=pos,
            size=size,
            image_path=image_path,
            nine_slice=nine_slice,
            anchor=anchor,
        )
        self._scale = scale
        self._boxes = Boxes()

    def draw(self, surface: pygame.Surface) -> None:
        if not self.active:
            return
        state = self.state if self.state in self.images else None
        surface.blit(self.images[state], self.rect, special_flags=ALPHA_BLIT)
        if self.highlighted and not str(state).endswith("disabled"):
            width = _scaled(RING_WIDTH, self._scale)
            ring = self.rect.inflate(2 * width, 2 * width)
            radius = _scaled(BUTTON_RADIUS, self._scale)
            self._boxes.draw(surface, ring, OUTLINE, radius, width)


class DarkPopup(GameObject):
    """A popup's panel: opaque, so what is behind doesn't show through."""

    def __init__(
        self, parent: Transform, pos: Any, size: tuple[int, int], *, scale: float
    ) -> None:
        super().__init__()
        self.rect.size = size
        self.rect.set_parent(parent)
        self.rect.set_position(pos)
        self._scale = scale
        self._boxes = Boxes()

    def draw(self, surface: pygame.Surface) -> None:
        if not self.active:
            return
        radius = _scaled(CARD_RADIUS, self._scale)
        self._boxes.draw(surface, self.rect, POPUP_FILL, radius)
        width = _scaled(2, self._scale)
        self._boxes.draw(surface, self.rect, POPUP_BORDER, radius, width)


def dark_factories(
    scale: float, image_path: Callable[[str], Any]
) -> dict[str, Callable[[dict, Transform], Any]]:
    """The panel loader's factories for the types above. `scale` is the loader's
    UI scale (it scales `size` and `position` itself, not the rest);
    `image_path` resolves the asset keys of a picture's states."""

    def common(cfg: dict, parent: Transform) -> tuple:
        anchor = cfg.get("anchor", "top-left")
        return parent, cfg["position"], tuple(cfg["size"]), anchor

    def card(cfg: dict, parent: Transform) -> DarkCard:
        return DarkCard(*common(cfg, parent), scale=scale)

    def button(
        fill: tuple[int, ...], outline: bool = True
    ) -> Callable[[dict, Transform], DarkButton]:
        def make(cfg: dict, parent: Transform) -> DarkButton:
            return DarkButton(
                *common(cfg, parent),
                scale=scale,
                fill=fill,
                radius=BUTTON_RADIUS,
                outline=outline,
            )

        return make

    def bin_button(cfg: dict, parent: Transform) -> BinButton:
        return BinButton(*common(cfg, parent), scale=scale)

    def outlined(cfg: dict, parent: Transform) -> OutlinedButton:
        obj = OutlinedButton(
            *common(cfg, parent),
            scale=scale,
            image_path=cfg["asset"],
            nine_slice=cfg.get("nine_slice", 0),
        )
        for state, look in cfg.get("states", {}).items():
            obj.add_state(state, image_path(look["asset"]))
        return obj

    def popup(cfg: dict, parent: Transform) -> DarkPopup:
        return DarkPopup(parent, cfg["position"], tuple(cfg["size"]), scale=scale)

    return {
        "dark_card": card,
        "main_button": button(MAIN_FILL),
        "dark_button": button(SECONDARY_FILL),
        "danger_button": button(DANGER_FILL),
        "row_button": button(SECONDARY_FILL, outline=False),
        "dark_bin": bin_button,
        "outlined_button": outlined,
        "dark_popup": popup,
    }
