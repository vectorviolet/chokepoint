"""What the Settings page draws that is not an image or a text: one dark panel
with a darker tab strip on its left, the look of the tabs (open, hovered or
focused, idle), thin lines between the setting rows (one column, or two side by
side on the KEYS tab) and the lighter highlight of the row under the mouse or
holding the keyboard focus.

Both objects are built from `config/panels.yaml` (types `settings_backdrop` and
`settings_tab`, registered by `Game`). The backdrop only draws: `SettingsTabs`
(`app/settings_tabs.py`) tells it which tabs and rows there are and which one is
lit, every frame. It is drawn first, so the tab texts, rows, arrows and sliders
sit on top. Everything it blits is cached and drawn with `ALPHA_BLIT`.

`scale` is the UI scale (`Game.ui_scale`): the loader scales sizes and
positions of the objects, the numbers here are the 1920x1080 layout's.
"""

from __future__ import annotations

from typing import Any, Callable, Final

import pygame

from pygamine import ALPHA_BLIT, GameObject, HoverableStateObject, Transform

# How a tab looks: not lit, under the mouse or holding the keyboard focus, or
# the open one.
IDLE: Final = "idle"
HOT: Final = "hot"
OPEN: Final = "open"

TAB_TEXT_COLORS: Final = {
    IDLE: (190, 195, 200),
    HOT: (255, 255, 255),
    OPEN: (255, 204, 0),
}
TAB_BACKGROUNDS: Final = {HOT: (255, 255, 255, 20), OPEN: (255, 255, 255, 36)}
OPEN_BAR_COLOR: Final = (255, 204, 0)  # the yellow bar on the open tab's left edge
OPEN_BAR_WIDTH: Final = 8
ROW_HIGHLIGHT: Final = (255, 255, 255, 34)
ROW_HIGHLIGHT_INSET: Final = (8, 3)  # px in from the row's sides and top/bottom
ROW_HIGHLIGHT_RADIUS: Final = 8
ROW_LINE: Final = (255, 255, 255, 56)
ROW_LINE_INSET: Final = 28  # px in from the row's sides


def _scaled(value: float, scale: float) -> int:
    return max(1, round(value * scale))


class SettingsBackdrop(GameObject):
    """The panel, the strip, the tab backgrounds and the row lines and highlight."""

    def __init__(
        self,
        parent: Transform,
        pos: Any,
        size: tuple[int, int],
        *,
        scale: float,
        color: tuple[int, ...],
        strip_color: tuple[int, ...],
        strip_width: int,
        radius: int,
    ) -> None:
        super().__init__()
        self.rect.size = size
        self.rect.set_parent(parent)
        self.rect.set_position(pos)
        self._scale = scale
        # What to draw, set by SettingsTabs: the shown tabs' rects with their
        # look, the visible rows' rects top to bottom and the lit row's index.
        self.tabs: list[tuple[pygame.Rect, str]] = []
        self.rows: list[pygame.Rect] = []
        self.hot_row: int | None = None
        self._cache: dict[tuple, pygame.Surface] = {}

        radius = _scaled(radius, scale)
        width, height = size
        self._panel = pygame.Surface(size, pygame.SRCALPHA)
        pygame.draw.rect(
            self._panel, color, (0, 0, width, height), border_radius=radius
        )
        self._strip = pygame.Surface(size, pygame.SRCALPHA)
        pygame.draw.rect(
            self._strip,
            strip_color,
            (0, 0, _scaled(strip_width, scale), height),
            border_top_left_radius=radius,
            border_bottom_left_radius=radius,
        )

    def show(
        self,
        tabs: list[tuple[pygame.Rect, str]],
        rows: list[pygame.Rect],
        hot_row: int | None,
    ) -> None:
        """Sets what the next draw shows (see the attributes)."""
        assert hot_row is None or 0 <= hot_row < len(rows), (hot_row, len(rows))
        self.tabs = tabs
        self.rows = rows
        self.hot_row = hot_row

    def _tint(
        self, size: tuple[int, int], color: tuple[int, ...], radius: int = 0
    ) -> pygame.Surface:
        """A cached translucent `size` rectangle (rounded with `radius`)."""
        key = (size, color, radius)
        surface = self._cache.get(key)
        if surface is None:
            surface = pygame.Surface(size, pygame.SRCALPHA)
            pygame.draw.rect(surface, color, surface.get_rect(), border_radius=radius)
            self._cache[key] = surface
        return surface

    def draw(self, surface: pygame.Surface) -> None:
        if not self.active:
            return
        surface.blit(self._panel, self.rect, special_flags=ALPHA_BLIT)
        surface.blit(self._strip, self.rect, special_flags=ALPHA_BLIT)
        for rect, look in self.tabs:
            if look == IDLE:
                continue
            tint = self._tint(rect.size, TAB_BACKGROUNDS[look])
            surface.blit(tint, rect, special_flags=ALPHA_BLIT)
            if look == OPEN:
                bar = pygame.Rect(
                    rect.topleft, (_scaled(OPEN_BAR_WIDTH, self._scale), rect.h)
                )
                surface.fill(OPEN_BAR_COLOR, bar)
        self._draw_rows(surface)

    def _draw_rows(self, surface: pygame.Surface) -> None:
        scale = self._scale
        line_inset = _scaled(ROW_LINE_INSET, scale)
        thickness = _scaled(1, scale)
        for index, row in enumerate(self.rows):
            if index == self.hot_row:
                inset_x, inset_y = (_scaled(n, scale) for n in ROW_HIGHLIGHT_INSET)
                box = row.inflate(-2 * inset_x, -2 * inset_y)
                tint = self._tint(
                    box.size, ROW_HIGHLIGHT, _scaled(ROW_HIGHLIGHT_RADIUS, scale)
                )
                surface.blit(tint, box, special_flags=ALPHA_BLIT)
            # A line above a row, except the first of a column (a tab in two
            # columns, KEYS, starts its second one at the top).
            if index > 0 and self.rows[index - 1].left == row.left:
                line = pygame.Rect(
                    row.left + line_inset, row.top, row.w - 2 * line_inset, thickness
                )
                surface.blit(
                    self._tint(line.size, ROW_LINE), line, special_flags=ALPHA_BLIT
                )


class SettingsTabButton(HoverableStateObject):
    """A tab's click target: no picture of its own (the backdrop draws the tab's
    look and a text child its name), but a real hoverable button, so the mouse,
    the keyboard focus, the hand cursor and `SettingsTabs`' "selected" state work as
    for any button."""

    def __init__(
        self, parent: Transform, pos: Any, size: tuple[int, int], anchor: str
    ) -> None:
        super().__init__(parent=parent, pos=pos, size=size, anchor=anchor)
        blank = pygame.Surface((1, 1), pygame.SRCALPHA)
        for state in (None, "selected"):
            self.add_surface(state, blank)

    def draw(self, surface: pygame.Surface) -> None:
        """Nothing to draw."""


def make_settings_backdrop_factory(
    scale: float,
) -> Callable[[dict, Transform], SettingsBackdrop]:
    """The panel loader's factory for `type: settings_backdrop`. `scale` is the
    loader's UI scale (it scales `size` and `position` itself, not the rest)."""

    def make(cfg: dict, parent: Transform) -> SettingsBackdrop:
        return SettingsBackdrop(
            parent,
            cfg["position"],
            tuple(cfg["size"]),
            scale=scale,
            color=tuple(cfg["color"]),
            strip_color=tuple(cfg["strip_color"]),
            strip_width=cfg["strip_width"],
            radius=cfg["radius"],
        )

    return make


def make_settings_tab_factory() -> Callable[[dict, Transform], SettingsTabButton]:
    """The panel loader's factory for `type: settings_tab`."""

    def make(cfg: dict, parent: Transform) -> SettingsTabButton:
        return SettingsTabButton(
            parent, cfg["position"], tuple(cfg["size"]), cfg.get("anchor", "top-left")
        )

    return make
