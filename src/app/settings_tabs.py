"""The Settings screen's tabs (DISPLAY, AUDIO, GAME, CONTROLS, KEYS).

Each tab is a button (`tab_<key>_button`) plus a group object (`<key>_tab`)
in config/panels.yaml; a tab's rows are row objects (`<name>_row`, one line of
the page, the setting's name, value and buttons as its children) whose
`parent:` is that group, so showing or hiding the group shows or hides the
rows (a hidden object takes no events and isn't drawn). Layout lives in
panels.yaml; this module only says which rows each tab has, in order, which are
hidden on a platform, and lights the tab and row the mouse or keyboard is on.

To fill a tab that has no rows yet: copy a row in panels.yaml into the tab's
group (`parent: <key>_tab`, its own y), list its name in that tab's `row_names`
and its buttons in `rows` below (each with the Game method that handles it), and
set `shown=True`. Its tab button then appears and the tab opens like the others.
"""

from dataclasses import dataclass

import pygame

from app.camera_settings import DRAG_SPEED, SCROLL_SPEED
from app.key_bindings import (
    KEY_ROWS,
    TOWER_ROWS,
    MOVE_ACTIONS,
    TOWER_ACTIONS,
    is_fixed_action,
)
from app.volume_settings import VOLUME_SETTINGS
from pygamine import logs, web
from ui.settings_backdrop import HOT, IDLE, OPEN, TAB_TEXT_COLORS

DEFAULT_TAB = "display"

# A checkbox button's state when its setting is on (None: empty), see
# `settings_check_button` in config/panels.yaml.
CHECKED = "checked"


# The ON/OFF settings: one checkbox row each (`<key>_row`, `<key>_label_text`,
# `<key>_check_button` and the click area `<key>_row_button` in panels.yaml), with
# the shipped default under `gameplay:` in config/settings.yaml. They are loaded,
# saved, reset and shown from this one list (Game.toggles); a row's tab lists them
# with toggle_rows().
TOGGLE_SETTINGS = (
    "skip_intro",
    "pause_on_focus_loss",
    "show_tower_ranges_while_placing",
    "hide_tower_panel_while_placing",
    "show_fps",
    "reduce_flashing",
    "version_label",
    "edge_scroll",
    "drag_pan",
)


@dataclass(frozen=True)
class SettingsRow:
    """A keyboard-focusable, clickable button of a tab's row and what it does."""

    button: str  # its object in the settings panel
    handler: str  # name of the SettingsScreen method called as handler(arg)
    arg: int | str  # the step of a `<` (-1) or `>` (1) button, or a toggle's key
    # A checkbox row's click area (an invisible object over the whole row): the
    # mouse clicks it, the keyboard focuses `button` (the box), so a click
    # anywhere on the row, the box included, switches it once.
    area: str | None = None
    # "web" or "desktop": the row exists on that platform only (None: both).
    platform: str | None = None

    @property
    def name(self) -> str:
        """The row it is in: `window_size` for `window_size_back_button`."""
        return self.button.rsplit("_", 2)[0]

    @property
    def is_arrow(self) -> bool:
        """A `<` or `>` button."""
        return self.arg in (-1, 1) and self.area is None


def toggle_rows(*keys: str) -> tuple[SettingsRow, ...]:
    """The checkbox of each toggle in `keys`, top to bottom."""
    assert all(key in TOGGLE_SETTINGS for key in keys)
    return tuple(
        SettingsRow(
            f"{key}_check_button",
            "_toggle_setting",
            key,
            area=f"{key}_row_button",
        )
        for key in keys
    )


@dataclass(frozen=True)
class SettingsTab:
    key: str
    shown: bool  # False: no rows yet, so the tab button stays hidden
    # The tab's rows by name (`<name>_row` in panels.yaml), top to bottom: the
    # sliders' rows too, which have no buttons.
    row_names: tuple[str, ...] = ()
    # The tab's buttons, top to bottom (a slider row has none).
    rows: tuple[SettingsRow, ...] = ()
    # Rows with nothing to click or focus (locked keys): never lit.
    static_rows: tuple[str, ...] = ()
    # Invisible objects a thin line is drawn above (a group of keys that isn't
    # the first), and buttons that are lit on their own (they are in no row).
    ruled: tuple[str, ...] = ()
    lit_keys: tuple[str, ...] = ()

    @property
    def visible_row_names(self) -> tuple[str, ...]:
        """The rows this platform shows (all but `hidden_rows()`)."""
        hidden = hidden_rows()
        return tuple(name for name in self.row_names if name not in hidden)

    @property
    def visible_rows(self) -> tuple[SettingsRow, ...]:
        """The buttons this platform shows, which the keyboard focus visits."""
        platform = "web" if web.is_web() else "desktop"
        hidden = hidden_rows()
        return tuple(
            row
            for row in self.rows
            if row.platform in (None, platform) and row.name not in hidden
        )

    @property
    def button(self) -> str:
        return f"tab_{self.key}_button"

    @property
    def group(self) -> str:
        return f"{self.key}_tab"


# The rows the browser build hides: Window size (the canvas has a fixed size),
# Frame rate (the browser paces the frames and the engine ignores the cap there)
# and Skip intro (the web build never shows the splash). Their buttons leave the
# keyboard order and the click dispatch, and the rows below close up.
WEB_HIDDEN_ROWS = ("window_size", "frame_rate", "skip_intro")

# The row with the Logs button, hidden where there is no logs folder to open
# (the browser, Android, or a session without a log file).
LOGS_ROW = "logs"


def hidden_rows() -> tuple[str, ...]:
    """The rows this platform doesn't show."""
    hidden: tuple[str, ...] = WEB_HIDDEN_ROWS if web.is_web() else ()
    if not logs.can_open_logs_folder():
        hidden = (*hidden, LOGS_ROW)
    return hidden


# DISPLAY on desktop: window size, window mode, UI scale, frame rate, then the toggles. In the
# browser the canvas has a fixed size and there are no window modes: the size
# row is hidden (SettingsScreen._refresh_window_size_label) and the window mode row
# becomes a Fullscreen checkbox (its own objects, the same handler).
_WINDOW_MODE_ROW = (
    SettingsRow(
        "window_mode_back_button", "_cycle_window_mode", -1, platform="desktop"
    ),
    SettingsRow("window_mode_next_button", "_cycle_window_mode", 1, platform="desktop"),
    SettingsRow(
        "window_mode_check_button",
        "_cycle_window_mode",
        1,
        area="window_mode_row_button",
        platform="web",
    ),
)
_FRAME_RATE_ROW = (
    SettingsRow("frame_rate_back_button", "_cycle_frame_rate", -1),
    SettingsRow("frame_rate_next_button", "_cycle_frame_rate", 1),
)
_UI_SCALE_ROW = (
    SettingsRow("ui_scale_back_button", "_cycle_ui_scale", -1),
    SettingsRow("ui_scale_next_button", "_cycle_ui_scale", 1),
)
_DISPLAY_TOGGLES = toggle_rows("show_fps", "reduce_flashing", "version_label")


def checkbox_row_objects(name: str) -> tuple[str, ...]:
    """The panel objects of the checkbox row `name` in panels.yaml."""
    return (
        f"{name}_row",
        f"{name}_row_button",
        f"{name}_label_text",
        f"{name}_check_button",
    )


def row_objects(name: str) -> tuple[str, ...]:
    """The panel objects of the `< value >` row `name` in panels.yaml."""
    return (
        f"{name}_row",
        *(
            f"{name}_{part}"
            for part in (
                "label_text",
                "back_button",
                "back_button_text",
                "value_text",
                "next_button",
                "next_button_text",
            )
        ),
    )


def close_hidden_rows(objects: dict) -> None:
    """Moves the rows below a hidden row (`hidden_rows()`) up, in every tab, so the
    visible rows close up (`objects`: the settings panel's object definitions
    from panels.yaml, before they are built). Each hidden row's own pitch (the
    distance to the row below it) is taken out. A row's children move with it.
    A tab in columns (KEYS) closes up each column on its own."""
    hidden = hidden_rows()
    for tab in SETTINGS_TABS:
        positions = {name: objects[f"{name}_row"]["position"] for name in tab.row_names}
        columns: dict[int, list[str]] = {}
        for name, position in positions.items():
            columns.setdefault(position[0], []).append(name)
        for names in columns.values():
            ys = [positions[name][1] for name in names]
            taken_out = 0
            for index, name in enumerate(names):
                if name in hidden:
                    if index + 1 < len(ys):
                        taken_out += ys[index + 1] - ys[index]
                else:
                    positions[name][1] = ys[index] - taken_out


_GAME_TOGGLES = toggle_rows(
    "skip_intro",
    "pause_on_focus_loss",
    "show_tower_ranges_while_placing",
    "hide_tower_panel_while_placing",
)
_LANGUAGE_ROW = (
    SettingsRow("language_back_button", "_cycle_language", -1),
    SettingsRow("language_next_button", "_cycle_language", 1),
)

_LOGS_ROW = (SettingsRow("logs_open_button", "_open_logs_folder", 0),)

_CONTROLS_TOGGLES = toggle_rows("edge_scroll", "drag_pan")

# KEYS: on the left the camera and tower keys in two groups, one stop per key;
# under them a row per action on towers; on the right one row per
# other action, a locked row (Esc, F11) with no stop.
_GROUP_KEYS = (*MOVE_ACTIONS, *TOWER_ACTIONS)
_KEYS_ROWS = tuple(
    SettingsRow(f"{name}_key_button", "_start_binding", name)
    for name in (*_GROUP_KEYS, *TOWER_ROWS, *KEY_ROWS)
    if not is_fixed_action(name)
)

SETTINGS_TABS = (
    SettingsTab(
        "display",
        shown=True,
        row_names=(
            "window_size",
            "window_mode",
            "ui_scale",
            "frame_rate",
            "show_fps",
            "reduce_flashing",
            "version_label",
        ),
        rows=(
            SettingsRow("window_size_back_button", "_cycle_window_size", -1),
            SettingsRow("window_size_next_button", "_cycle_window_size", 1),
            *_WINDOW_MODE_ROW,
            *_UI_SCALE_ROW,
            *_FRAME_RATE_ROW,
            *_DISPLAY_TOGGLES,
        ),
    ),
    SettingsTab(
        "audio",
        shown=True,
        row_names=tuple(volume.key for volume in VOLUME_SETTINGS),
    ),
    SettingsTab(
        "game",
        shown=True,
        row_names=(
            "skip_intro",
            "pause_on_focus_loss",
            "show_tower_ranges_while_placing",
            "hide_tower_panel_while_placing",
            "language",
            LOGS_ROW,
        ),
        rows=(*_GAME_TOGGLES, *_LANGUAGE_ROW, *_LOGS_ROW),
    ),
    SettingsTab(
        "controls",
        shown=True,
        row_names=(
            "edge_scroll",
            SCROLL_SPEED.key,
            "drag_pan",
            DRAG_SPEED.key,
        ),
        rows=_CONTROLS_TOGGLES,
    ),
    SettingsTab(
        "keys",
        shown=True,
        row_names=(*KEY_ROWS, *TOWER_ROWS),
        rows=_KEYS_ROWS,
        static_rows=tuple(name for name in KEY_ROWS if is_fixed_action(name)),
        ruled=("tower_keys_group",),
        lit_keys=tuple(f"{name}_key_button" for name in _GROUP_KEYS),
    ),
)

# Not part of a tab: always there, last in the keyboard order.
FIXED_BUTTONS = ("back", "reset")

_OFFSCREEN = (-1, -1)


class RowStop:
    """The one keyboard stop of a `< value >` or slider row (a checkbox, the
    Logs button and a KEYS key are stops themselves). It has no picture: the
    backdrop lights its row, and a list's `arrows` show as focused with it."""

    def __init__(self, name: str, row, arrows: tuple = ()) -> None:
        self.name = name
        self.rect = row.rect
        self.arrows = arrows
        self.focused = False

    @property
    def is_slider(self) -> bool:
        return not self.arrows

    def is_mouse_over(self, position) -> bool:
        """Over an arrow: the switch sound, as moving onto a button. The rest of
        the row takes the focus silently (`SettingsTabs.refresh`)."""
        return any(arrow.is_mouse_over(position) for arrow in self.arrows)

    def clear_hover(self) -> None:
        for arrow in self.arrows:
            arrow.clear_hover()


class SettingsTabs:
    """Which tab of the settings panel is open, and what that shows."""

    def __init__(self, panel, active: str) -> None:
        self.panel = panel
        self.backdrop = panel["settings_backdrop"]
        self.active = active
        # Whether the mouse or the keyboard moved last: the one that did lights
        # the row and tab (never both, so one row is lit at a time).
        self.mouse_mode = False
        self.modal = False  # a popup is over the page: nothing on it is lit
        self._mouse_position: tuple[float, float] | None = None
        # The row whose slider a held mouse press began on: it stays the lit
        # row until the button is released, wherever the pointer goes.
        self._dragged_row: str | None = None
        # Each shown tab's row stops by name, top to bottom.
        self._stops = {t.key: self._row_stops(t) for t in SETTINGS_TABS if t.shown}
        # Every stop's name, by the object: it outlives a panel rebuild.
        self._names = {
            id(stop): name
            for stops in self._stops.values()
            for name, stop in stops.items()
        }
        for name in (*(t.button for t in SETTINGS_TABS), *FIXED_BUTTONS):
            self._names[id(panel[name])] = name
        self.select(active)

    def _row_stops(self, tab: SettingsTab) -> dict:
        """The keyboard stops of `tab`'s rows: one per row (KEYS: one per key),
        named by its button, or by the row for a list or slider."""
        rows = tab.visible_rows
        if tab.key == "keys":
            return {row.button: self.panel[row.button] for row in rows}
        stops = {}
        for name in tab.visible_row_names:
            own = [row for row in rows if row.name == name]
            if own and not own[0].is_arrow:
                stops[own[0].button] = self.panel[own[0].button]
            else:
                arrows = tuple(self.panel[row.button] for row in own)
                stops[name] = RowStop(name, self.panel[f"{name}_row"], arrows)
        return stops

    @staticmethod
    def tab(key: str) -> SettingsTab:
        return next(t for t in SETTINGS_TABS if t.key == key)

    def select(self, key: str) -> None:
        """Opens tab `key`: shows its rows only, hides the rest, highlights its
        button and hides the buttons of tabs that aren't shown yet."""
        assert self.tab(key).shown, f"settings tab {key!r} is hidden"
        self.active = key
        self._dragged_row = None
        for tab in SETTINGS_TABS:
            is_open = tab.key == key
            self.panel[tab.group].active = is_open
            button = self.panel[tab.button]
            button.active = tab.shown
            button.set_state("selected" if is_open else None)
            if not is_open:
                for stop in self._stops.get(tab.key, {}).values():
                    stop.focused = False
                for row in tab.visible_rows:
                    self.panel[row.button].focused = False
                    self._clear_hover(self.panel[row.button])
                    if row.area is not None:
                        self._clear_hover(self.panel[row.area])
        self.refresh()

    @staticmethod
    def _clear_hover(button) -> None:
        """A hidden button gets no mouse events, so tell it the mouse left;
        otherwise it would still show its hover look when its tab reopens."""
        button.handle_event(
            pygame.event.Event(pygame.MOUSEMOTION, pos=_OFFSCREEN), _OFFSCREEN
        )

    def note_press(self, event, mouse_position: tuple[float, float]) -> None:
        """Tracks a held press on a slider (`mouse_position` is where the mouse
        is): while it lasts that slider's row stays the lit one."""
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self._dragged_row = None
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._dragged_row = next(
                (
                    name
                    for name in self.tab(self.active).visible_row_names
                    if f"{name}_slider" in self.panel
                    and self.panel[f"{name}_slider"].is_mouse_over(mouse_position)
                ),
                None,
            )

    def note_input(self, event) -> None:
        """Tells which device moved last (any mouse event or any key), on any
        page: opening Settings with the keyboard must not light a row because
        the mouse was last used on an earlier visit."""
        if event.type in (
            pygame.MOUSEMOTION,
            pygame.MOUSEBUTTONDOWN,
            pygame.MOUSEBUTTONUP,
        ):
            self.mouse_mode = True
        elif (
            event.type in (pygame.KEYDOWN, pygame.KEYUP)
            and event.key != pygame.K_F11  # a window command, not the menus' input
        ):
            self.mouse_mode = False

    def refresh(self, mouse_position: tuple[float, float] | None = None) -> None:
        """Updates what the backdrop draws and the tab texts' colors: the open tab,
        the row under the mouse or holding the keyboard focus (the mouse's, when
        it moved last and is over a row or tab; else the focus's: one at a time),
        and the tab under the mouse or focused. A row the mouse lights takes the
        keyboard focus, so Enter and Space never act on anything but the lit
        row. Called every frame while Settings is open, and when a tab opens."""
        if mouse_position is not None:
            self._mouse_position = mouse_position
        tab = self.tab(self.active)
        row_names = tab.visible_row_names
        rows = [self.panel[f"{name}_row"].rect for name in row_names]
        shown = [t for t in SETTINGS_TABS if t.shown]
        hot_tab, hot_row, hot_key = self._hot(tab, row_names, rows, shown)
        looks = []
        for t in shown:
            look = OPEN if t.key == self.active else HOT if t.key == hot_tab else IDLE
            self.panel[f"{t.button}_text"].set_color(TAB_TEXT_COLORS[look])
            looks.append((self.panel[t.button].rect, look))
        self.backdrop.show(
            looks,
            rows,
            hot_row,
            rules=[self.panel[name].rect for name in tab.ruled],
            hot_key=None if hot_key is None else self.panel[hot_key].rect,
            hot_tab=next(
                (self.panel[t.button].rect for t in shown if t.key == hot_tab), None
            ),
        )

    def _hot(
        self,
        tab: SettingsTab,
        row_names: tuple[str, ...],
        rows: list[pygame.Rect],
        shown,
    ) -> tuple[str | None, int | None, str | None]:
        """The lit tab key, row index and group key (None for each that isn't):
        the mouse's when it moved last and is over one, else the focus's."""
        self._light_arrows()
        if self.modal:
            return None, None, None
        hot_tab, hot_row = self._hot_under_mouse(tab, row_names, rows, shown)
        hot_key = self._key_under_mouse(tab)
        if hot_tab is None and hot_row is None and hot_key is None:
            hot_tab, hot_row = self._hot_at_focus(tab, row_names, shown)
            hot_key = next(
                (name for name in tab.lit_keys if self.panel[name].focused), None
            )
        return hot_tab, hot_row, hot_key

    def _key_under_mouse(self, tab: SettingsTab) -> str | None:
        """The group key the mouse is over, when the mouse moved last."""
        mouse = self._mouse_position
        if not self.mouse_mode or mouse is None or self._dragged_row is not None:
            return None
        return next(
            (name for name in tab.lit_keys if self.panel[name].is_mouse_over(mouse)),
            None,
        )

    def _hot_under_mouse(
        self,
        tab: SettingsTab,
        row_names: tuple[str, ...],
        rows: list[pygame.Rect],
        shown,
    ) -> tuple[str | None, int | None]:
        """The tab key and the row index lit by the mouse: the row of a held
        slider, else (when the mouse moved last) the tab and the row under it.
        None for each that isn't lit."""
        hot_tab: str | None = None
        hot_row: int | None = None
        mouse = self._mouse_position
        if self._dragged_row in row_names:
            hot_row = row_names.index(self._dragged_row)
        elif self.mouse_mode and mouse is not None:
            hot_tab = next(
                (t.key for t in shown if self.panel[t.button].is_mouse_over(mouse)),
                None,
            )
            hot_row = next(
                (i for i, rect in enumerate(rows) if rect.collidepoint(mouse)), None
            )
            if hot_row is not None and row_names[hot_row] in tab.static_rows:
                hot_row = None  # nothing to click there
            self._focus_row_under_mouse(row_names, hot_row)
        return hot_tab, hot_row

    def _hot_at_focus(
        self, tab: SettingsTab, row_names: tuple[str, ...], shown
    ) -> tuple[str | None, int | None]:
        """The tab key and the row index of the keyboard-focused button (None
        for each it isn't on)."""
        hot_tab: str | None = None
        hot_row: int | None = None
        focused = next((b for b in self.focus_order() if b.focused), None)
        if focused is not None:
            name = self.name_of(focused)
            hot_tab = next((t.key for t in shown if t.button == name), None)
            row = self._row_of(name)
            if row in row_names:
                hot_row = row_names.index(row)
        return hot_tab, hot_row

    def _row_of(self, stop_name: str) -> str | None:
        """The row of the open tab that the stop `stop_name` is in, or None."""
        for row in self.tab(self.active).visible_rows:
            if row.button == stop_name:
                return row.name
        return stop_name if stop_name in self._stops[self.active] else None

    def checkbox_under(self, mouse_position: tuple[float, float]):
        """The box of the open tab's checkbox row whose click area (the whole
        row) the mouse is over, or None."""
        return next(
            (
                self.panel[row.button]
                for row in self.tab(self.active).visible_rows
                if row.area is not None
                and self.panel[row.area].is_mouse_over(mouse_position)
            ),
            None,
        )

    def _focus_row_under_mouse(
        self, row_names: tuple[str, ...], hot_row: int | None
    ) -> None:
        """Gives the row the mouse lights the keyboard focus (when the pointer
        is on its name, value or slider, which the controller doesn't see)."""
        if hot_row is None:
            return
        lit = row_names[hot_row]
        stop = next(
            (
                s
                for name, s in self._stops[self.active].items()
                if self._row_of(name) == lit
            ),
            None,
        )
        if stop is None or stop.focused:
            return
        for other in self.focus_order():
            other.focused = other is stop

    def _light_arrows(self) -> None:
        """A list row's arrows look focused while the keyboard is on the row."""
        for stops in self._stops.values():
            for stop in stops.values():
                if isinstance(stop, RowStop):
                    for arrow in stop.arrows:
                        arrow.focused = stop.focused and not self.mouse_mode

    def stop_names(self) -> list[str]:
        """The open tab's row stops, top to bottom."""
        return list(self._stops[self.active])

    def stop(self, name: str):
        """The stop called `name` in `focus_order()`, or None."""
        return next((s for s in self.focus_order() if self.name_of(s) == name), None)

    def focus_order(self) -> list:
        """The keyboard's stops: the shown tab buttons, the open tab's rows
        (rows of other tabs never), then Back and Reset."""
        tabs = [self.panel[t.button] for t in SETTINGS_TABS if t.shown]
        rows = list(self._stops[self.active].values())
        return [*tabs, *rows, *(self.panel[name] for name in FIXED_BUTTONS)]

    def name_of(self, stop) -> str:
        """The name of one of the stops."""
        return self._names[id(stop)]
