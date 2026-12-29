"""The area selection's menu (#294), at the tower info panel's place: a heading with
what is selected and a button per action that has something to do, each with how
many it affects and the total price. What a click does is app.area_events'.

The objects are declared in config/panels.yaml (`area_menu_*` on the game panel,
of the two types `area_factories()` registers), so the HUD's slide, the clicks,
the hand cursor and the popups treat them like any other button. Their contents
are drawn here in code, and `AreaMenu` places the buttons one below the other.

The buttons never move under the pointer: while the change of what is offered
(a wreck repaired, a tower hit) would put another button under it, the old
places stay, with a gap where an action has gone.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

import pygame
from pygamine import ALPHA_BLIT, AssetManager, GameObject, PanelManager, Transform
from pygamine.util.localization import tr

from app.key_bindings import KeyBindings
from app.key_caps import cap_for
from gameplay.area import ACTIONS, BUY, CLEAR, REPAIR, SELL, UPGRADE, Area, Contents
from gameplay.bulk import Offer
from ui.area_icons import action_icon
from ui.area_text import FREE_TILE, OBSTACLE, content_counts, offer_text, sold_text
from ui.dark_widgets import (
    BUTTON_RADIUS,
    CARD_FILL,
    CARD_RADIUS,
    DANGER_FILL,
    LIGHT,
    SECONDARY_FILL,
    WHITE,
    Boxes,
    DarkButton,
)
from ui.keycaps import TOOLTIP_SCALE, CapSpec, KeycapRenderer, fit_text
from util.text import money

BACKGROUND: Final = "area_menu_bg"
BUTTONS: Final = {action: f"area_menu_{action}" for action in ACTIONS}
AREA_MENU_OBJECTS: Final = (BACKGROUND, *BUTTONS.values())

# The key each action has (Settings > KEYS), shown on its button.
KEYS: Final = {UPGRADE: "upgrade_tower", REPAIR: "repair_all", SELL: "sell_tower"}

REFUSED_FILL: Final = (74, 77, 82, 255)  # gray: the money covers none
PARTIAL: Final = (255, 184, 77)  # the money covers only some
SHORT_PRICE: Final = (255, 150, 140)
RULE: Final = (255, 255, 255, 110)

# The layout, in the authored 1920x1080 layout's px.
PADDING: Final = 15
TITLE_Y: Final = 14
COUNTS_Y: Final = 50
COUNTS_LINE: Final = 28
HEADER_GAP: Final = 12  # between the counts and the first button
BUTTON_GAP: Final = 10
CAPTION_HEIGHT: Final = 40
RULE_GAP: Final = 12  # above and below the line over Sell all
MIN_TEXT: Final = 0.6  # a text too wide shrinks to this share, then is cut
TITLE_SIZE: Final = 27
TEXT_SIZE: Final = 21
BUTTON_TEXT_SIZE: Final = 25


class Writer:
    """Text at a UI scale, in Fira Sans; keeps its fonts. It must not keep the
    asset manager: panel objects can outlive their Game (the tooltips' language
    listeners hold them), and would keep every image loaded."""

    def __init__(self, assets: AssetManager, scale: float) -> None:
        self._paths = {
            bold: assets.font_path("fira_sans_bold" if bold else "fira_sans")
            for bold in (False, True)
        }
        self._scale = scale
        self._fonts: dict[tuple[bool, int], pygame.font.Font] = {}

    def px(self, value: float) -> int:
        return max(1, round(value * self._scale))

    def _font(self, bold: bool, size: int) -> pygame.font.Font:
        font = self._fonts.get((bold, size))
        if font is None:
            font = pygame.font.Font(self._paths[bold], size)
            self._fonts[(bold, size)] = font
        return font

    def render(
        self, text: str, size: float, color, room: int, bold: bool = False
    ) -> pygame.Surface:
        """`text` in at most `room` px (screen)."""
        return fit_text(
            lambda points: self._font(bold, points),
            text,
            color,
            room,
            self.px(size),
            self.px(size * MIN_TEXT),
        )


@dataclass(frozen=True)
class ButtonText:
    """What one button says."""

    price: str
    detail: str
    title: str = ""  # a buy button has none
    key: CapSpec | None = None
    total: str = ""  # the price of all of them, when the money is short
    is_partial: bool = False
    is_refused: bool = False


class AreaButton(DarkButton):
    """An action's button: an icon, the name with its key, the price, and the count
    under them. `is_cell`: a buy button, one above the other in a square."""

    def __init__(
        self,
        parent: Transform,
        cfg: dict,
        assets: AssetManager,
        writer: Writer,
        keycaps: KeycapRenderer,
        scale: float,
    ) -> None:
        self.action: str = cfg["action"]
        self._base_fill = DANGER_FILL if self.action == SELL else SECONDARY_FILL
        super().__init__(
            parent,
            cfg["position"],
            tuple(cfg["size"]),
            cfg.get("anchor", "top-left"),
            scale=scale,
            fill=self._base_fill,
            radius=BUTTON_RADIUS,
        )
        self.is_cell = self.action in BUY.values()
        self._writer = writer
        self._keycaps = keycaps
        if self.is_cell:
            tower_type = next(t for t, name in BUY.items() if name == self.action)
            picture = assets.get_image(f"buy_tower_{tower_type}")
            size = writer.px(62)
            self._icon = pygame.transform.smoothscale(picture, (size, size))
        else:
            self._icon = action_icon(assets, self.action, writer.px(40))
        self.text: ButtonText | None = None
        self._face: pygame.Surface | None = None

    def show(self, text: ButtonText | None, mouse_pos: tuple) -> None:
        """Shows the button saying `text`, or hides it. Whether it is lit follows
        `mouse_pos` at once: it can appear or go without the mouse moving."""
        self.active = text is not None
        self._hovered = self.visible and self.is_mouse_over(mouse_pos)
        if text is None or text == self.text:
            return
        self.text = text
        self._fill = REFUSED_FILL if text.is_refused else self._base_fill
        self._face = None  # drawn again when shown

    @property
    def highlighted(self) -> bool:
        refused = self.text is not None and self.text.is_refused
        return super().highlighted and not refused  # gray is never lit

    def draw(self, surface: pygame.Surface) -> None:
        if not self.active or self.text is None:
            return
        super().draw(surface)
        if self._face is None:
            draw_face = self._draw_cell if self.is_cell else self._draw_row
            self._face = pygame.Surface(self.rect.size, pygame.SRCALPHA)
            draw_face(self._face, self.text)
        surface.blit(self._face, self.rect, special_flags=ALPHA_BLIT)

    def _colors(self, text: ButtonText) -> tuple:
        """Of the price and of the count."""
        price = SHORT_PRICE if text.is_refused else WHITE
        if text.is_partial:
            return price, PARTIAL
        return price, WHITE if self.action == SELL else LIGHT

    def _draw_row(self, face: pygame.Surface, text: ButtonText) -> None:
        write, px = self._writer.render, self._writer.px
        price_color, detail_color = self._colors(text)
        left, right = px(72), face.get_width() - px(17)
        top, bottom = px(30), px(66)  # the middles of the two lines
        face.blit(self._icon, self._icon.get_rect(center=(px(37), px(46))))

        price = write(text.price, BUTTON_TEXT_SIZE, price_color, right - left, True)
        place = price.get_rect(midright=(right, top))
        face.blit(price, place)
        room = place.left - px(8) - left
        cap = None
        if text.key is not None:
            cap = self._keycaps.render(text.key, px(110))
            room -= cap.get_width() + px(12)
        title = write(text.title, BUTTON_TEXT_SIZE, WHITE, room, True)
        place = title.get_rect(midleft=(left, top))
        face.blit(title, place)
        if cap is not None:
            face.blit(cap, cap.get_rect(midleft=(place.right + px(12), top)))

        total_left = right
        if text.total:
            total = write(text.total, TEXT_SIZE, LIGHT, (right - left) // 2)
            place = total.get_rect(midright=(right, bottom))
            face.blit(total, place)
            total_left = place.left - px(8)
        detail = write(text.detail, TEXT_SIZE, detail_color, total_left - left)
        face.blit(detail, detail.get_rect(midleft=(left, bottom)))

    def _draw_cell(self, face: pygame.Surface, text: ButtonText) -> None:
        write, px = self._writer.render, self._writer.px
        price_color, detail_color = self._colors(text)
        middle, room = face.get_width() // 2, face.get_width() - px(12)
        price = write(text.price, BUTTON_TEXT_SIZE, price_color, room, True)
        detail = write(text.detail, TEXT_SIZE, detail_color, room)
        for image, y in ((self._icon, 38), (price, 90), (detail, 118)):
            face.blit(image, image.get_rect(center=(middle, px(y))))


class AreaMenuBackground(GameObject):
    """The menu's card, with its heading, the caption over the buy buttons and the
    line over Sell all."""

    def __init__(
        self, parent: Transform, pos: Any, size: tuple[int, int], writer: Writer
    ) -> None:
        super().__init__()
        self.rect.size = size
        self.rect.set_parent(parent)
        self.rect.set_position(pos)
        self.writer = writer
        self.title = ""
        self.lines: tuple[str, ...] = ()
        self.caption = ""
        self.caption_y: int | None = None  # from the card's top; None: not shown
        self.rule_y: int | None = None
        self._boxes = Boxes()
        self._images: dict[tuple, pygame.Surface] = {}

    def set_heading(self, title: str, lines: tuple[str, ...], caption: str) -> None:
        if (title, lines, caption) != (self.title, self.lines, self.caption):
            self.title, self.lines, self.caption = title, lines, caption
            self._images.clear()

    def _write(self, text: str, size: float, color, bold: bool) -> pygame.Surface:
        image = self._images.get((text, size))
        if image is None:
            room = self.rect.width - 2 * self.writer.px(PADDING)
            image = self.writer.render(text, size, color, room, bold)
            self._images[(text, size)] = image
        return image

    def draw(self, surface: pygame.Surface) -> None:
        if not self.active:
            return
        px = self.writer.px
        self._boxes.draw(surface, self.rect, CARD_FILL, px(CARD_RADIUS))
        left, top = self.rect.left + px(PADDING + 4), self.rect.top
        surface.blit(
            self._write(self.title, TITLE_SIZE, WHITE, True), (left, top + px(TITLE_Y))
        )
        for i, line in enumerate(self.lines):
            y = top + px(COUNTS_Y + i * COUNTS_LINE)
            surface.blit(self._write(line, TEXT_SIZE, LIGHT, False), (left, y))
        if self.caption_y is not None:
            caption = self._write(self.caption, BUTTON_TEXT_SIZE - 2, WHITE, True)
            surface.blit(caption, (left, top + self.caption_y))
        if self.rule_y is not None:
            rule = pygame.Rect(left, top + self.rule_y, 0, px(2))
            rule.width = self.rect.right - px(PADDING + 4) - left
            self._boxes.draw(surface, rule, RULE, 0)


def area_factories(
    assets: AssetManager, scale: float
) -> dict[str, Callable[[dict, Transform], Any]]:
    """The panel loader's factories for the menu's two object types, at the
    loader's UI scale."""
    writer = Writer(assets, scale)
    keycaps = KeycapRenderer(
        str(assets.font_path("fira_sans_bold")), TOOLTIP_SCALE * scale
    )

    def button(cfg: dict, parent: Transform) -> AreaButton:
        return AreaButton(parent, cfg, assets, writer, keycaps, scale)

    def background(cfg: dict, parent: Transform) -> AreaMenuBackground:
        return AreaMenuBackground(parent, cfg["position"], tuple(cfg["size"]), writer)

    return {"area_button": button, "area_menu_background": background}


class AreaMenu:
    """Fills in, places and shows or hides the menu's objects."""

    def __init__(self, panel_manager: PanelManager, key_bindings: KeyBindings) -> None:
        self._key_bindings = key_bindings
        self._area: Area | None = None
        self.rebind(panel_manager)

    def rebind(self, panel_manager: PanelManager) -> None:
        """Pick up the objects of a freshly (re)built game panel; the next `show()`
        fills them in."""
        panel = panel_manager["game"]
        self._background: AreaMenuBackground = panel[BACKGROUND]
        self.buttons: dict[str, AreaButton] = {
            action: panel[name] for action, name in BUTTONS.items()
        }
        self._order: tuple[str, ...] = ()  # the actions that have a place
        self._header_lines = 0
        self.hide()

    def hide(self) -> None:
        self._area = None
        self._background.active = False
        for button in self.buttons.values():
            button.show(None, (-1, -1))

    @property
    def pointed(self) -> str | None:
        """The action under the mouse."""
        return next(
            (a for a, b in self.buttons.items() if b.active and b.hovered), None
        )

    # ── every frame ───────────────────────────────────────────────────────────

    def show(
        self,
        area: Area,
        contents: Contents,
        offers: dict[str, Offer],
        mouse_pos: tuple,
    ) -> None:
        """The menu for `area`. Cheap to call every frame: only a changed text is
        drawn again."""
        counts = content_counts(contents)
        towers = [text for noun, text in counts if noun not in (OBSTACLE, FREE_TILE)]
        ground = [text for noun, text in counts if noun in (OBSTACLE, FREE_TILE)]
        lines = tuple(", ".join(part) for part in (towers, ground) if part)
        title = tr("area.whole_map") if area.whole_map else tr("area.title")
        self._background.set_heading(title, lines, tr("area.buy"))
        self._place(area, tuple(offers), len(lines), mouse_pos)
        self._background.active = True
        for action, button in self.buttons.items():
            offer = offers.get(action) if action in self._order else None
            text = None if offer is None else self._text(action, offer, contents)
            button.show(text, mouse_pos)

    def _text(self, action: str, offer: Offer, contents: Contents) -> ButtonText:
        # Refused, the price is the cheapest one's: what is missing.
        price = money(offer.cheapest if offer.is_refused else offer.price)
        detail = offer_text(action, offer)
        title = total = ""
        if action in BUY.values():
            if offer.is_partial:  # there is no room for the noun
                detail = tr("area.of", count=offer.count, total=len(offer.targets))
        else:
            title = tr(f"area.{action}")
            if offer.is_partial:
                total = tr("area.all", price=money(offer.full_price))
            elif action == UPGRADE:
                detail = tr("area.one_level_each", towers=detail)
            elif action == SELL:
                price, detail = tr("area.refund", price=price), sold_text(contents)
        return ButtonText(
            price=price,
            detail=detail,
            title=title,
            key=self._key_cap(action),
            total=total,
            is_partial=offer.is_partial,
            is_refused=offer.is_refused,
        )

    def _key_cap(self, action: str) -> CapSpec | None:
        name = KEYS.get(action)
        if name is None:
            return None
        return cap_for(self._key_bindings.key_for(name), locked=False)

    # ── the layout ────────────────────────────────────────────────────────────

    def _place(
        self, area: Area, order: tuple[str, ...], lines: int, mouse_pos: tuple
    ) -> None:
        """Puts a button for each of `order` one below the other, unless that would
        put another button under the pointer (a new area always starts afresh)."""
        if area is not self._area:
            self._area = area
        elif (order, lines) == (self._order, self._header_lines):
            return
        elif self._swaps_under(mouse_pos, order, lines):
            # The old places, and a place for what is offered only now.
            order = tuple(a for a in ACTIONS if a in order or a in self._order)
            lines = self._header_lines
            if order == self._order or self._swaps_under(mouse_pos, order, lines):
                return
        self._order, self._header_lines = order, lines
        background, px = self._background, self._background.writer.px
        places, caption_y, rule_y, height = self._layout(order, lines)
        for action, (x, y) in places.items():
            self.buttons[action].rect.topleft = (
                background.rect.left + x,
                background.rect.top + y,
            )
        background.caption_y, background.rule_y = caption_y, rule_y
        background.rect.height = height + px(PADDING)

    def _swaps_under(
        self, mouse_pos: tuple, order: tuple[str, ...], lines: int
    ) -> bool:
        """Whether the new places would change which button is at `mouse_pos`."""
        origin = self._background.rect.topleft
        now = after = None
        places = self._layout(order, lines)[0]
        for action, button in self.buttons.items():
            if action in self._order and button.rect.collidepoint(mouse_pos):
                now = action
            if action in places:
                x, y = places[action]
                moved = pygame.Rect((origin[0] + x, origin[1] + y), button.rect.size)
                if moved.collidepoint(mouse_pos):
                    after = action
        return now != after

    def _layout(
        self, order: tuple[str, ...], lines: int
    ) -> tuple[dict[str, tuple[int, int]], int | None, int | None, int]:
        """The buttons' places from the card's corner, the caption's and the
        line's y (None: not shown), and where the last button ends."""
        px = self._background.writer.px
        left = px(PADDING)
        y = px(COUNTS_Y + lines * COUNTS_LINE + HEADER_GAP)
        places: dict[str, tuple[int, int]] = {}
        caption_y = rule_y = None
        for action in (UPGRADE, REPAIR, CLEAR):
            if action in order:
                places[action] = (left, y)
                y += self.buttons[action].rect.height + px(BUTTON_GAP)
        cells = [action for action in BUY.values() if action in order]
        if cells:
            caption_y = y
            y += px(CAPTION_HEIGHT)
            # Spread over the row buttons' width, so both edges line up.
            row, cell = self.buttons[SELL].rect.width, self.buttons[cells[0]].rect.width
            for i, action in enumerate(cells):
                places[action] = (left + round(i * (row - cell) / (len(BUY) - 1)), y)
            y += self.buttons[cells[0]].rect.height + px(BUTTON_GAP)
        if SELL in order:
            if places:
                rule_y = y + px(RULE_GAP - BUTTON_GAP)
                y = rule_y + px(2) + px(RULE_GAP)
            places[SELL] = (left, y)
            y += self.buttons[SELL].rect.height + px(BUTTON_GAP)
        return places, caption_y, rule_y, y - px(BUTTON_GAP)
