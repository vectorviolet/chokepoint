"""The skills' buttons in a battle's bottom-right corner, and the air strike's
upgrade panel above its button.

Drawn in code, not from config/panels.yaml: a round button with a clock-style
cooldown sweep has no panel object. All sizes are those of the authored
1920x1080 layout times `ui_scale`, measured from the canvas's bottom-right
corner, so the bar follows the UI scale and a resize. Looks and clicks only:
what a click does is app.skill_events'.

`rect` and `visible` are what ui.hud_slide moves and hides: everything of the
button is placed from `rect`. A second skill would take the slot to the left
(`SKILLS`).
"""

import math
import weakref

import pygame
from pygamine import ALPHA_BLIT, AssetManager, nine_slice_scale
from pygamine.util.localization import tr

from app.key_bindings import TOWER_ACTIONS, KeyBindings
from app.key_names import key_label
from domain.air_strike import TRACKS
from gameplay.air_strike import AirStrikeControl
from ui.game_hud import grayed
from ui.keycaps import fit_text
from ui.tower_info import lighter
from util.text import money

# The skills, rightmost first, by the key that uses each.
SKILLS = ("air_strike",)
# What handle_event() reports clicked; else a track of the upgrade panel.
SKILL = "skill"
ARROW = "arrow"

# Authored px (ui_scale 1).
RADIUS = 68
SLOT_WIDTH = 190
MARGIN = 36  # from the canvas's right and bottom edges
PRICE_HEIGHT = 40  # the price under a locked button
BADGE_RADIUS = 20
ARROW_RADIUS = 24
PANEL_WIDTH = 540
PANEL_PADDING = 22
TITLE_HEIGHT = 54
ROW_HEIGHT = 66
BUY_SIZE = (158, 52)
BUTTON_CORNER = 9  # the nine-slice corner of the buttons' picture
PIP_SIZE = (20, 22)  # five fit between a row's name and its button
PIP_GAP = 7
PIPS_X = 222
RING_WIDTH = 7
RING_STEPS = 180  # how finely the cooldown's ring fills
PULSE_MS = 700

DARK = (45, 48, 52)  # the unlocked button
DARK_LIT = (68, 73, 80)  # under the mouse, when a click would do something
RING_DIM = (82, 96, 94)  # the part of the ring the cooldown hasn't filled
GREEN_LIT = (48, 196, 140)
GRAY = (110, 110, 110)
RIM = (235, 245, 240)
AIM_RIM = (255, 205, 40)
PANEL_BG = (50, 50, 50, 215)
PIP_ON = (255, 205, 40)
PIP_OFF = (105, 105, 105)
WHITE = (255, 255, 255)
LABEL = (200, 200, 200)
MONEY_OK = (0, 255, 0)
MONEY_SHORT = (255, 40, 40)


class _Button:
    """What a tooltip hovers: the round button where it is now.

    It holds the bar weakly: pygamine's localization keeps every tooltip for
    good, and a strong chain from there to the bar would keep the whole Game."""

    def __init__(self, bar: "SkillBar") -> None:
        self._bar = weakref.ref(bar)

    @property
    def active(self) -> bool:
        bar = self._bar()
        return bar is not None and bar.visible

    @property
    def rect(self) -> pygame.Rect:
        bar = self._bar()
        return pygame.Rect(0, 0, 0, 0) if bar is None else bar.button_rect


class SkillBar:
    def __init__(
        self,
        assets: AssetManager,
        strike: AirStrikeControl,
        key_bindings: KeyBindings,
        canvas: tuple[int, int],
        ui_scale: float,
    ) -> None:
        self._assets = assets
        self._strike = strike
        self._key_bindings = key_bindings
        self.visible = True  # ui.hud_slide hides it
        self.aiming = False
        self.reduce_flashing = False
        self.button = _Button(self)
        self.layout(canvas, ui_scale)
        self.reset()

    def reset(self) -> None:
        """A new or loaded run."""
        self.is_open = False  # the upgrade panel
        self._pressed: str | None = None
        self._mouse: tuple | None = None
        self._pulse_left = 0.0
        self._was_ready = self._strike.state.is_ready

    # ── layout ────────────────────────────────────────────────────────────────

    def _px(self, value: float) -> int:
        return max(1, round(value * self._scale))

    def layout(
        self,
        canvas: tuple[int, int],
        ui_scale: float,
        keep_clear: pygame.Rect | None = None,
    ) -> None:
        """`keep_clear`: the control panel, which the upgrade panel stands
        beside when there is no room under it."""
        self._canvas = canvas
        self._scale = ui_scale
        radius, margin = self._px(RADIUS), self._px(MARGIN)
        overhang = self._px(ARROW_RADIUS) // 2
        size = (
            2 * radius + 2 * overhang,
            2 * radius + overhang + self._px(PRICE_HEIGHT),
        )
        self.rect = pygame.Rect((0, 0), size)
        self.rect.bottomright = (canvas[0] - margin + overhang, canvas[1] - margin // 2)
        self._fonts: dict[tuple[str, int], pygame.font.Font] = {}
        self._texts: dict[tuple, pygame.Surface] = {}
        # The cooldown's ring as last drawn: (step, surface).
        self._ring: tuple[int, pygame.Surface] | None = None
        self._plates: dict[tuple, pygame.Surface] = {}
        self._panel_inset = 0  # how far left of the button's edge the panel is
        if keep_clear is not None and self.panel_rect.colliderect(keep_clear):
            self._panel_inset = self.rect.right - keep_clear.left + self._px(10)
        self._buy_looks = self._make_buy_looks()
        self._icons = self._make_icons()

    @property
    def button_rect(self) -> pygame.Rect:
        radius = self._px(RADIUS)
        overhang = self._px(ARROW_RADIUS) // 2
        return pygame.Rect(
            self.rect.left + overhang, self.rect.top + overhang, 2 * radius, 2 * radius
        )

    @property
    def arrow_rect(self) -> pygame.Rect:
        """The up-arrow on the button's upper right; only once unlocked."""
        radius = self._px(ARROW_RADIUS)
        rect = pygame.Rect(0, 0, 2 * radius, 2 * radius)
        rect.topright = self.rect.topright
        return rect

    @property
    def panel_rect(self) -> pygame.Rect:
        height = TITLE_HEIGHT + ROW_HEIGHT * len(TRACKS) + PANEL_PADDING
        rect = pygame.Rect(0, 0, self._px(PANEL_WIDTH), self._px(height))
        rect.bottomright = (
            self.rect.right - self._panel_inset,
            self.rect.top - self._px(12),
        )
        return rect

    def buy_rect(self, track: str) -> pygame.Rect:
        panel = self.panel_rect
        rect = pygame.Rect((0, 0), (self._px(BUY_SIZE[0]), self._px(BUY_SIZE[1])))
        row = TITLE_HEIGHT + ROW_HEIGHT * TRACKS.index(track) + ROW_HEIGHT / 2
        rect.midright = (
            panel.right - self._px(PANEL_PADDING),
            panel.top + self._px(row),
        )
        return rect

    # ── input ─────────────────────────────────────────────────────────────────

    def open_panel(self) -> None:
        self.is_open = True

    def close_panel(self) -> None:
        self.is_open = False

    def open_allowed(self, unlocked: bool) -> None:
        if not unlocked:
            self.close_panel()

    def cancel_press(self) -> None:
        """Something came between a press and its release."""
        self._pressed = None

    def clear_hover(self) -> None:
        self._mouse = None

    def target_at(self, position: tuple) -> str | None:
        """SKILL, ARROW or a track whose buy button is at `position`."""
        if not self.visible:
            return None
        if self.is_open:
            for track in TRACKS:
                if self.buy_rect(track).collidepoint(position):
                    return track
        if self._strike.state.unlocked and self.arrow_rect.collidepoint(position):
            return ARROW
        button = self.button_rect
        if math.dist(button.center, position) <= button.width / 2:
            return SKILL
        return None

    def is_over(self, position: tuple) -> bool:
        """Whether `position` is on the bar, so the map beneath takes no click."""
        if not self.visible:
            return False
        if self.is_open and self.panel_rect.collidepoint(position):
            return True
        return self.target_at(position) is not None

    def is_usable_at(self, position: tuple) -> bool:
        """Whether a click at `position` would do something (the hand cursor)."""
        target = self.target_at(position)
        if target is None:
            return False
        if target == ARROW:
            return True
        if target != SKILL:
            return self._strike.next_price(target) is not None
        state = self._strike.state
        if not state.unlocked:
            return self._can_pay(self._strike.config.price)
        return self.aiming or state.is_ready

    def handle_event(self, event, position: tuple) -> tuple[bool, str | None]:
        """(whether the event was the bar's, what a finished click was on).
        A click is a left press and release on the same thing."""
        if event.type == pygame.MOUSEMOTION:
            self._mouse = position
        if event.type == pygame.WINDOWFOCUSLOST:
            self.cancel_press()
        if event.type not in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            return False, None
        self._mouse = position
        if event.button != 1:
            return False, None
        if event.type == pygame.MOUSEBUTTONDOWN:
            self._pressed = self.target_at(position)
            return self.is_over(position), None
        pressed, self._pressed = self._pressed, None
        clicked = self.target_at(position)
        return self.is_over(position), clicked if clicked == pressed else None

    def update(self, frame_ms: float) -> None:
        ready = self._strike.state.is_ready
        if ready and not self._was_ready and not self.reduce_flashing:
            self._pulse_left = PULSE_MS
        self._was_ready = ready
        self._pulse_left = max(0.0, self._pulse_left - frame_ms)

    # ── drawing ───────────────────────────────────────────────────────────────

    def _can_pay(self, price: int) -> bool:
        return self._strike.money >= price

    def _font(self, key: str, size: int) -> pygame.font.Font:
        font = self._fonts.get((key, size))
        if font is None:
            font = pygame.font.Font(self._assets.font_path(key), size)
            self._fonts[(key, size)] = font
        return font

    def _text(
        self, text: str, key: str, size: int, color, max_width: int = 10_000
    ) -> pygame.Surface:
        cache_key = (text, key, size, color, max_width)
        image = self._texts.get(cache_key)
        if image is None:
            image = self._texts[cache_key] = fit_text(
                lambda points: self._font(key, points),
                text,
                color,
                max_width,
                self._px(size),
                self._px(size / 2),
            )
        return image

    def _make_buy_looks(self) -> dict[str, pygame.Surface]:
        size = (self._px(BUY_SIZE[0]), self._px(BUY_SIZE[1]))
        corner = min(BUTTON_CORNER, size[1] // 2)
        button = nine_slice_scale(self._assets.get_image("btn"), size, corner)
        maxed = pygame.transform.smoothscale(
            self._assets.get_image("btn_max"), (self._px(104), self._px(52))
        )
        full = pygame.Surface(size, pygame.SRCALPHA)
        full.blit(maxed, maxed.get_rect(center=full.get_rect().center))
        return {
            "normal": button,
            "lit": lighter(button),
            "short": grayed(button),
            "maxed": full,
        }

    def _make_icons(self) -> dict[int | None, pygame.Surface]:
        """The button's planes, nose up: each Bombs level's picture, by its
        number, and under None the first one grayed, for the locked button."""
        size = self._px(RADIUS * 1.35)
        first = self._strike.config.sprites[0]
        icons: dict[int | None, pygame.Surface] = {}
        for sprite in set(self._strike.config.sprites):
            plane = self._assets.get_image(f"tower_4_lvl{sprite}")
            plane = pygame.transform.rotate(plane, 90)
            icons[sprite] = pygame.transform.smoothscale(plane, (size, size))
        icons[None] = grayed(icons[first])
        return icons

    @property
    def icon(self) -> pygame.Surface:
        """The plane the player has now."""
        state = self._strike.state
        if not state.unlocked:
            return self._icons[None]
        return self._icons[self._strike.config.sprites[state.levels["bombs"] - 1]]

    def draw(self, surface: pygame.Surface) -> None:
        if self.rect.top >= self._canvas[1]:
            return  # slid out
        state = self._strike.state
        button = self.button_rect
        self._draw_button(surface, button)
        self._draw_badge(surface, button)
        if state.unlocked:
            self._draw_arrow(surface)
        else:
            self._draw_price(surface, button)
        if self.is_open:
            self._draw_panel(surface)

    def _draw_button(self, surface: pygame.Surface, button: pygame.Rect) -> None:
        state = self._strike.state
        radius = button.width // 2
        cooling = state.cooldown_left_ms > 0
        pygame.draw.circle(surface, self._button_fill(), button.center, radius)
        icon = self.icon
        if cooling:  # dimmed behind the seconds
            icon = icon.copy()
            icon.fill((110, 110, 110, 255), special_flags=pygame.BLEND_RGBA_MULT)
        surface.blit(icon, icon.get_rect(center=button.center))
        if cooling:
            self._draw_cooldown(surface, button)
        else:
            self._draw_ring(surface, button)
        if self._pulse_left > 0:
            done = 1 - self._pulse_left / PULSE_MS
            grow = self._px(4 + 16 * done)
            pygame.draw.circle(
                surface,
                RIM,
                button.center,
                radius + grow,
                max(1, self._px(8 * (1 - done))),
            )

    def _button_fill(self) -> tuple[int, int, int]:
        """Dark once unlocked (never gray, which means unavailable); gray
        while locked. Lighter under the mouse when a click would do something."""
        state = self._strike.state
        hovered = self._mouse is not None and self.target_at(self._mouse) == SKILL
        if state.unlocked:
            return DARK_LIT if hovered and (self.aiming or state.is_ready) else DARK
        if hovered and self._can_pay(self._strike.config.price):
            return (135, 135, 135)
        return GRAY

    def _draw_ring(self, surface: pygame.Surface, button: pygame.Rect) -> None:
        """The ring that tells the state: thin and light while locked, green
        when ready, yellow while aiming."""
        color, width = RIM, 4
        if self.aiming:
            color, width = AIM_RIM, RING_WIDTH
        elif self._strike.state.unlocked:
            color, width = GREEN_LIT, RING_WIDTH
        pygame.draw.circle(
            surface, color, button.center, button.width // 2, self._px(width)
        )

    def _draw_cooldown(self, surface: pygame.Surface, button: pygame.Rect) -> None:
        state = self._strike.state
        total = max(state.cooldown_total_ms, state.cooldown_left_ms)
        step = math.ceil(RING_STEPS * state.cooldown_left_ms / total)
        radius = button.width // 2
        width = self._px(RING_WIDTH)
        pygame.draw.circle(surface, RING_DIM, button.center, radius, width)
        surface.blit(self._filled_ring(step, button.width), button)
        seconds = math.ceil(state.cooldown_left_ms / 1000)
        label = self._text(str(seconds), "anton", 58, WHITE)
        surface.blit(label, label.get_rect(center=button.center))

    def _filled_ring(self, step: int, size: int) -> pygame.Surface:
        """The green part of the ring with `step` of RING_STEPS still to run:
        clockwise from the top. It is the ready ring with the rest cut away, so
        a full one is that ring, pixel for pixel. Only the last is kept: the
        step changes a few times a second at most."""
        if self._ring is not None and self._ring[0] == step:
            return self._ring[1]
        image = pygame.Surface((size, size), pygame.SRCALPHA)
        center, radius = (size // 2, size // 2), size // 2
        pygame.draw.circle(image, GREEN_LIT, center, radius, self._px(RING_WIDTH))
        if step > 0:  # a wedge from where the fill ends back to the top
            done = 1 - step / RING_STEPS
            points: list[tuple[float, float]] = [center]
            for i in range(step + 1):
                angle = math.tau * (done + i / RING_STEPS) - math.pi / 2
                points.append(
                    (
                        center[0] + 1.5 * radius * math.cos(angle),
                        center[1] + 1.5 * radius * math.sin(angle),
                    )
                )
            pygame.draw.polygon(image, (0, 0, 0, 0), points)
        self._ring = (step, image)
        return image

    def _draw_badge(self, surface: pygame.Surface, button: pygame.Rect) -> None:
        """The key that uses the skill, as on the tower bar."""
        radius = self._px(BADGE_RADIUS)
        key = self._key_bindings.key_for(TOWER_ACTIONS[-1])
        label = self._text(key_label(key), "anton", 24, WHITE, button.width)
        badge = pygame.Rect(
            0, 0, max(2 * radius, label.get_width() + radius), 2 * radius
        )
        inset = button.width * 0.12
        badge.center = (round(button.left + inset), round(button.top + inset))
        pygame.draw.rect(surface, (30, 30, 30), badge, border_radius=radius)
        pygame.draw.rect(surface, WHITE, badge, self._px(2), border_radius=radius)
        surface.blit(label, label.get_rect(center=badge.center))

    def _draw_arrow(self, surface: pygame.Surface) -> None:
        arrow = self.arrow_rect
        radius = arrow.width // 2
        hovered = self._mouse is not None and self.target_at(self._mouse) == ARROW
        pygame.draw.circle(
            surface, GREEN_LIT if hovered else (45, 45, 45), arrow.center, radius
        )
        pygame.draw.circle(
            surface, AIM_RIM if self.is_open else RIM, arrow.center, radius, self._px(3)
        )
        x, y = arrow.center
        wide, tall = radius * 0.5, radius * 0.3
        pygame.draw.lines(
            surface,
            WHITE,
            False,
            [(x - wide, y + tall), (x, y - tall), (x + wide, y + tall)],
            self._px(5),
        )

    def _draw_price(self, surface: pygame.Surface, button: pygame.Rect) -> None:
        price = self._strike.config.price
        color = MONEY_OK if self._can_pay(price) else MONEY_SHORT
        label = self._text(money(price), "fira_sans_bold", 24, color)
        plate = label.get_rect(midtop=(button.centerx, button.bottom + self._px(4)))
        plate = plate.inflate(self._px(20), self._px(4))
        self._fill(surface, plate, (30, 30, 30, 200))
        surface.blit(label, label.get_rect(center=plate.center))

    def _fill(self, surface: pygame.Surface, rect: pygame.Rect, color) -> None:
        plate = self._plates.get((rect.size, color))
        if plate is None:
            plate = self._plates[(rect.size, color)] = pygame.Surface(
                rect.size, pygame.SRCALPHA
            )
            plate.fill(color)
        surface.blit(plate, rect, special_flags=ALPHA_BLIT)

    def _draw_panel(self, surface: pygame.Surface) -> None:
        panel = self.panel_rect
        padding = self._px(PANEL_PADDING)
        self._fill(surface, panel, PANEL_BG)
        title = self._text(
            tr("air_strike.title"),
            "fira_sans_bold",
            32,
            WHITE,
            panel.width - 2 * padding,
        )
        surface.blit(
            title,
            title.get_rect(
                midleft=(
                    panel.left + padding,
                    panel.top + self._px(TITLE_HEIGHT / 2 + 4),
                )
            ),
        )
        for track in TRACKS:
            self._draw_row(surface, track, panel.left + padding)

    def _draw_row(self, surface: pygame.Surface, track: str, left: int) -> None:
        buy = self.buy_rect(track)
        name = self._text(
            tr(f"air_strike.{track}"),
            "fira_sans",
            27,
            LABEL,
            self._px(PIPS_X - PANEL_PADDING - 8),
        )
        surface.blit(name, name.get_rect(midleft=(left, buy.centery)))
        level = self._strike.state.levels[track]
        for i in range(self._strike.config.max_level(track) - 1):
            pip = pygame.Rect(0, 0, self._px(PIP_SIZE[0]), self._px(PIP_SIZE[1]))
            x = self.panel_rect.left + self._px(PIPS_X + i * (PIP_SIZE[0] + PIP_GAP))
            pip.midleft = (x, buy.centery)
            pygame.draw.rect(
                surface, PIP_ON if i < level - 1 else PIP_OFF, pip, 0, self._px(5)
            )
        self._draw_buy(surface, track, buy)

    def _draw_buy(self, surface: pygame.Surface, track: str, buy: pygame.Rect) -> None:
        price = self._strike.next_price(track)
        if price is None:
            surface.blit(self._buy_looks["maxed"], buy, special_flags=ALPHA_BLIT)
            return
        short = not self._can_pay(price)
        hovered = self._mouse is not None and self.target_at(self._mouse) == track
        look = "short" if short else "lit" if hovered else "normal"
        surface.blit(self._buy_looks[look], buy, special_flags=ALPHA_BLIT)
        color = MONEY_SHORT if short else WHITE
        label = self._text(money(price), "fira_sans_bold", 26, color, buy.width - 8)
        surface.blit(label, label.get_rect(center=buy.center))
