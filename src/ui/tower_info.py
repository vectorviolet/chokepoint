"""The tower info panel: a selected tower's record (kills, money earned) and
stats (range, minimum range, damage, fire rate, HP), each stat that an upgrade changes
shown as "current → next" until the tower is at its max level. A wreck shows
HP 0 and no previews: it can't be upgraded until repaired.

A selected plane (a flying tower) uses the same panel with some rows
relabeled: "Splash" (its bombs' blast radius) for Range, "Speed" (its
flight speed) for Blind spot, "Bombs" (bombs per second) for Fire rate,
and HP "-" with no bar, since planes have no HP. Its previews are for the
global plane upgrade (the plane-upgrade button), which every plane follows.

A ground tower's panel ends in its two buttons: upgrade (grayed with a red price
when the money is short, MAX at the top level; on a wreck the wrench and the
repair price) and sell. A plane's panel has neither. What a click on them does
is the game's (`GameEventsMixin._handle_tower_action_buttons`).

The panel's objects are declared in config/panels.yaml (`tower_info_*` on
the game panel), so they scale with the rest of the HUD; this module fills
in their text, toggles them on and off with the selection, and draws the
HP bar's fill (a ratio of the `tower_info_hp_bar` object's rect, colored
like the in-world HP bars).
"""

import pygame
from pygamine import PanelManager, clamp01
from pygamine.util.localization import localization, tr

from domain.game_state import GameState
from ui import hp_bar
from ui.game_hud import MAXED, grayed
from util.constants import TICKS_PER_SECOND, TILE_SIZE
from util.text import decimal, money

ARROW = "→"  # Anton and Fira Sans both have this glyph; the values use Anton

# Stat rows in display order: (key, label object, value object).
ROWS = ("kills", "earned", "range", "min_range", "damage", "fire_rate", "hp")

UPGRADE_BUTTON = "tower_info_upgrade_button"
SELL_BUTTON = "tower_info_sell_button"
# Shown only for a tower with actions (a ground tower): the bottom of the panel.
ACTION_OBJECTS = (
    "tower_info_actions_bg",
    UPGRADE_BUTTON,
    "tower_info_upgrade_icon",
    "tower_info_upgrade_price",
    "tower_info_upgrade_max",
    SELL_BUTTON,
    "tower_info_sell_icon",
    "tower_info_sell_price",
)
# The upgrade button's look while the money doesn't cover it, and its price's colors.
SHORT = "short"
# The look under the mouse: the button's own picture, this much lighter on each color
# channel. Small, so the white price stays readable on it.
LIT = "lit"
HOVER_LIFT = 16
PRICE_COLOR = (255, 255, 255, 255)
SHORT_PRICE_COLOR = (200, 40, 40, 255)

TOWER_INFO_OBJECTS = (
    "tower_info_bg",
    "tower_info_title_text",
    *(f"tower_info_{key}_label" for key in ROWS),
    *(f"tower_info_{key}_value" for key in ROWS),
    "tower_info_hp_bar",
    *ACTION_OBJECTS,
)

# The label column's text keys (config/lang), for ground towers and planes.
GROUND_LABELS = {key: f"tower_info.{key}" for key in ROWS}
PLANE_LABELS = {
    **GROUND_LABELS,
    "range": "tower_info.plane_range",  # the bombs' splash radius
    "min_range": "tower_info.plane_speed",
    "fire_rate": "tower_info.plane_bombs",  # "Bomb rate" runs into its value
}


def lighter(image: pygame.Surface) -> pygame.Surface:
    lit = image.copy()
    lit.fill((HOVER_LIFT,) * 3, special_flags=pygame.BLEND_RGB_ADD)
    return lit


def labels(tower) -> dict[str, str]:
    """The label texts for `tower`'s panel, keyed by row, in the current language."""
    keys = PLANE_LABELS if getattr(tower, "is_flying", False) else GROUND_LABELS
    return {row: tr(key) for row, key in keys.items()}


def fire_rate(reload_ms: int) -> float:
    """Shots per second from a ground tower's `speeds` entry in
    config/towers.yaml, which is the reload time in ms of game time between
    shots: 1000 ms / reload_ms. (A shot actually waits for the first tick
    *past* the reload time, so the true rate is a hair lower -- at most one
    TICK_MS, ~6 ms, per shot.)"""
    return 1000 / reload_ms


def bomb_rate(interval_ms: int) -> float:
    """Bombs per second (at x1) from a plane's drop interval (game ms,
    plane_tower.BOMB_DROP_INTERVAL_MS): 1000 / interval_ms. Like
    fire_rate(), the true rate is a hair lower, since a drop waits for the
    first tick past the interval. It doesn't change with the plane's level;
    the upgrade slows the plane down instead (speeds in
    config/towers.yaml), so it drops more bombs over the same stretch."""
    return 1000 / interval_ms


def flight_speed(px_per_tick: int) -> float:
    """A plane's flight speed in tiles per second at x1, from its `speeds`
    entry in config/towers.yaml (world px per tick)."""
    return px_per_tick * TICKS_PER_SECOND / TILE_SIZE


def _tiles(px: int) -> str:
    # A strike's splash radius need not be a round part of a tile.
    return decimal(round(px / TILE_SIZE, 2))


def _rate(reload_ms: int) -> str:
    return decimal(fire_rate(reload_ms), ".2f")


def _preview(current: str, upcoming: str | None, unit: str | None = None) -> str:
    """ "current" or, when an upgrade changes it, "current → next". `unit`
    is a language key whose text wraps the whole preview as `{value}`."""
    if upcoming is None or upcoming == current:
        text = current
    else:
        text = f"{current} {ARROW} {upcoming}"
    return text if unit is None else tr(unit, value=text)


def _title(tower) -> str:
    key = "tower_info.level_max" if tower.is_max_level() else "tower_info.level"
    return tr(key, level=tower.level, max_level=tower.max_level)


def stat_texts(tower) -> dict[str, str]:
    """The panel's title and value texts for a tower, keyed by row (plus
    "title"). At max level there's no next level and a wreck can't be upgraded,
    so neither shows previews."""
    now = tower.stats_at(tower.level)
    upgradable = not tower.is_max_level() and not tower.is_destroyed()
    nxt = tower.stats_at(tower.level + 1) if upgradable else None

    def preview(key: str, fmt, unit: str | None = None) -> str:
        return _preview(fmt(now[key]), fmt(nxt[key]) if nxt else None, unit)

    if getattr(tower, "is_flying", False):
        return _plane_texts(tower, now, nxt, preview)
    if now["max_hp"] is None:
        hp = "-"
    else:
        hp = _preview(
            f"{max(0, tower.hp)} / {now['max_hp']}",
            str(nxt["max_hp"]) if nxt else None,
        )
    if now["min_range"] or (nxt and nxt["min_range"]):
        min_range = preview("min_range", _tiles, "tower_info.tiles")
    else:
        min_range = "-"  # no blind spot (every tower but the heavy cannon)
    return {
        "title": _title(tower),
        "kills": str(tower.kills),
        "earned": money(tower.money_earned),
        "range": preview("range", _tiles, "tower_info.tiles"),
        "min_range": min_range,
        "damage": preview("damage", str),
        "fire_rate": preview("reload_ms", _rate, "tower_info.per_second"),
        "hp": hp,
    }


def _plane_texts(tower, now, nxt, preview) -> dict[str, str]:
    """stat_texts() for a plane: splash radius, flight speed and bomb rate
    in the range / blind spot / fire rate rows, and no HP."""
    return {
        "title": _title(tower),
        "kills": str(tower.shown_record[0]),
        "earned": money(tower.shown_record[1]),
        "range": preview("range", _tiles, "tower_info.tiles"),
        "min_range": preview(
            "reload_ms",
            lambda v: decimal(flight_speed(v), ".1f"),
            "tower_info.tiles_per_second",
        ),
        "damage": preview("damage", str),
        "fire_rate": tr(
            "tower_info.per_second",
            value=decimal(bomb_rate(tower.bomb_interval_ms), ".2f"),
        ),
        "hp": "-",
    }


class TowerInfoPanel:
    """Shows the selected tower's info on the game panel's `tower_info_*`
    objects, or hides them when nothing is selected."""

    def __init__(self, panel_manager: PanelManager, game_state: GameState) -> None:
        """game_state: the money the upgrade (repair) button's look follows."""
        self._game_state = game_state
        self.tower = None
        self._label_set: tuple[str, bool] | None = None
        self.rebind(panel_manager)

    def rebind(self, panel_manager: PanelManager) -> None:
        """Pick up the objects of a freshly (re)built game panel."""
        panel = panel_manager["game"]
        self._objects = [panel[name] for name in TOWER_INFO_OBJECTS]
        self._action_objects = [panel[name] for name in ACTION_OBJECTS]
        self._title = panel["tower_info_title_text"]
        self._values = {key: panel[f"tower_info_{key}_value"] for key in ROWS}
        self._labels = {key: panel[f"tower_info_{key}_label"] for key in ROWS}
        self._hp_bar = panel["tower_info_hp_bar"]
        self._bind_buttons(panel)
        self._label_set = None  # new label objects
        self.show(self.tower)

    def _bind_buttons(self, panel) -> None:
        self._upgrade_button = panel[UPGRADE_BUTTON]
        self._upgrade_icon = panel["tower_info_upgrade_icon"]
        self._upgrade_price = panel["tower_info_upgrade_price"]
        self._upgrade_max = panel["tower_info_upgrade_max"]
        self._sell_button = panel[SELL_BUTTON]
        self._sell_price = panel["tower_info_sell_price"]
        for button in (self._upgrade_button, self._sell_button):
            button.add_surface(LIT, lighter(button.images[None]))
        icon = self._upgrade_icon
        icon.add_surface(SHORT, grayed(icon.images[None]))
        icon.add_surface("wreck_short", grayed(icon.images["wreck"]))

    @property
    def is_open(self) -> bool:
        return self.tower is not None

    def show(self, tower) -> None:
        """Open the panel on `tower`, refreshing its texts, or close it with
        None. Cheap to call every frame: unchanged texts aren't re-rendered."""
        has_actions = tower is not None and tower.has_actions
        for obj in self._objects:  # a no-op when unchanged
            obj.active = tower is not None
        for obj in self._action_objects:
            obj.active = has_actions
        self.tower = tower
        # A hidden button gets no mouse motion, so it would come back still lit.
        for button in (self._upgrade_button, self._sell_button):
            if not (has_actions and button.visible):
                button.clear_hover()
        if tower is None:
            return
        self._show_buttons(tower)
        self._hp_bar.active = tower.max_hp is not None  # planes have no HP
        texts = stat_texts(tower)
        self._title.set_text(texts["title"])
        for key, obj in self._values.items():
            obj.set_text(texts[key])
        label_set = (localization.language, getattr(tower, "is_flying", False))
        if label_set != self._label_set:  # not every frame: they only change then
            self._label_set = label_set
            for key, text in labels(tower).items():
                self._labels[key].set_text(text)

    def _show_buttons(self, tower) -> None:
        """The upgrade (repair) and sell buttons' looks and prices; a tower
        without actions (a plane) has neither."""
        if not tower.has_actions:
            return
        wreck = tower.is_destroyed()
        maxed = not wreck and tower.is_max_level()
        self._upgrade_max.active = maxed
        self._upgrade_icon.active = self._upgrade_price.active = not maxed
        self._sell_price.set_text(money(tower.sell_price))
        # Worked out on every call, so it is right when the state changes under
        # a resting mouse (money runs short or comes in, MAX, a wreck).
        lit_sell = LIT if self._sell_button.hovered else None
        self._set_state(self._sell_button, lit_sell)
        if maxed:
            self._set_state(self._upgrade_button, MAXED)
            return
        price = tower.repair_price if wreck else tower.upgrade_price
        short = self._game_state.money < price
        lit = LIT if self._upgrade_button.hovered else None
        self._set_state(self._upgrade_button, SHORT if short else lit)
        icon_state = "wreck" if wreck else None
        if short:
            icon_state = "wreck_short" if wreck else SHORT
        self._set_state(self._upgrade_icon, icon_state)
        self._upgrade_price.set_text(money(price))
        self._upgrade_price.set_color(SHORT_PRICE_COLOR if short else PRICE_COLOR)

    @staticmethod
    def _set_state(obj, state) -> None:
        if obj.state != state:  # called every frame: skip needless redraws
            obj.set_state(state)

    def draw_hp_fill(self, surface: pygame.Surface) -> None:
        """The HP bar's fill, over its background object (drawn with the
        panel, so call this after the panel has been drawn)."""
        tower = self.tower
        if tower is None or tower.hp is None or not tower.max_hp:
            return
        ratio = clamp01(tower.hp / tower.max_hp)
        bar = self._hp_bar.rect
        fill = (bar.x, bar.y, round(bar.width * ratio), bar.height)
        pygame.draw.rect(surface, hp_bar.health_color(ratio), fill)
        pygame.draw.rect(surface, hp_bar.BORDER_COLOR, bar, 1)
