"""The Settings page: its panel objects, labels, tabs, keyboard focus and clicks.

`SettingsScreen` is what `Game` used to do for Settings in its own body and in
`GameEventsMixin`. `Game` owns one (`game.settings_screen`) and keeps what the
rest of the game also uses: the values themselves (`toggles`, `camera_speeds`,
`frame_rate`, `ui_scale_step`, the volumes on `audio`), saving and resetting
them, and the panels' (re)build. The screen shows and changes those values
through `Game`'s public methods and owns only the page's own state: the open
tab, where Back leads, the tabs object and the keyboard controller.

To add a tab, add it to `SETTINGS_TABS` (with its rows' `handler` names, which
are methods of this class) and its objects to `config/panels.yaml`; nothing here
lists the tabs.
"""

from functools import partial
from typing import TYPE_CHECKING

import pygame
from pygamine import MenuController, logs, web
from pygamine.util.localization import localization, tr

from app import ui_steps
from app.camera_settings import (
    SPEED_SETTINGS,
    SpeedSetting,
    percent_from_slider,
    slider_from_percent,
)
from app.key_caps import specs_for
from app.keys_navigation import neighbor
from app.key_names import key_label
from app.key_rebinder import KeyRebinder
from app.settings_tabs import (
    CHECKED,
    DEFAULT_TAB,
    SETTINGS_TABS,
    SettingsTabs,
    hidden_rows,
)
from app.volume_settings import VOLUME_SETTINGS, VolumeSetting
from ui.keycaps import CapSpec, KeyCaps
from util.constants import FULLSCREEN_POLL_FRAMES

if TYPE_CHECKING:
    from app.game import Game

# The swap question's objects in panels.yaml: shown together, over the page.
KEYS_DIALOG_OBJECTS = (
    "keys_dialog_overlay",
    "keys_dialog_box",
    "keys_dialog_used_text",
    "keys_dialog_ask_text",
    "keys_dialog_yes",
    "keys_dialog_yes_text",
    "keys_dialog_no",
    "keys_dialog_no_text",
)


# The mouse wheel also arrives as presses of these buttons; it is not a click.
_WHEEL_BUTTONS = (4, 5)


def _is_click_press(event) -> bool:
    """A mouse button going down, not a wheel tick."""
    return event.type == pygame.MOUSEBUTTONDOWN and event.button not in _WHEEL_BUTTONS


class SettingsScreen:
    """Settings' page state and behavior, for one `Game`.

    From `Game` it uses `panel_manager`, `mouse`, `audio`, `assets`,
    `life_lost_feedback`, `toggles`, `camera_speeds`, `frame_rate`,
    `frame_rate_options`, `ui_scale_step`, the window (`resolution`,
    `window_mode`, `cycle_resolution`, `cycle_window_mode`), and the methods
    `activate`, `menu_controller`, `refresh_music_toggles`, `set_toggle`,
    `set_language`, `set_camera_speed`, `set_frame_rate`, `update_frame_rate`,
    `choose_ui_scale`, `apply_ui_scale`, `left_button_down`,
    `note_saved_settings`, `save_settings` and `save_settings_if_changed`, and its
    `key_bindings` (the KEYS tab's rows).
    """

    def __init__(self, game: "Game") -> None:
        self.game = game
        self.tab = DEFAULT_TAB  # the open tab (kept over resizes)
        self.return_panel = "main_menu"  # where Back leads
        # Frames since the Fullscreen row last asked the browser.
        self._fullscreen_poll = 0
        # The page's tabs and rows, over the current panel objects: `bind()`
        # makes it, again after each rebuild of the panels.
        self.tabs: SettingsTabs
        # The keyboard navigation over the open tab; None until the first
        # `build_controller()`.
        self.controller: MenuController | None = None
        # The KEYS tab's waiting row and swap question; the question has its own
        # keyboard navigation (Yes, No) while it is open.
        self.rebinder = KeyRebinder(game.key_bindings)
        self._question_controller: MenuController | None = None

    # ── binding to the panel ──────────────────────────────────────────────────

    def bind(self) -> None:
        """(Re-)applies live audio/window state to the settings panel's
        sliders and labels -- needed both at startup and after a canvas
        resize rebuilds those objects from scratch."""
        game = self.game
        self._refresh_window_size_label()
        self._refresh_window_mode_label()
        self.refresh_frame_rate_label()
        self.refresh_ui_scale_label()
        self._apply_platform_rows()
        self._refresh_language_label()
        settings_panel = game.panel_manager["settings"]
        self.tabs = SettingsTabs(settings_panel, self.tab)
        for volume in VOLUME_SETTINGS:
            slider = settings_panel[volume.slider]
            slider.set_value(getattr(game.audio, volume.getter)())
            slider.on_change = partial(self._on_volume_changed, volume)
            self._refresh_volume_label(volume)
        for speed in SPEED_SETTINGS:
            settings_panel[speed.slider].set_value(
                slider_from_percent(game.camera_speeds[speed.key])
            )
            settings_panel[speed.slider].on_change = partial(
                self._on_speed_changed, speed
            )
            self._refresh_speed_label(speed)
        game.refresh_music_toggles()
        self.refresh_toggle_boxes()
        self._question_controller = None  # its buttons are new objects
        self._refresh_question()

    def build_controller(self, focus=None) -> None:
        """The Settings keyboard controller over the open tab's focus order
        (tabs, that tab's row buttons, Back, Reset). Rebuilt on every tab
        change; `focus` (a button) keeps the focus where it was."""
        previous = self.controller
        if previous is not None:
            for button in previous.buttons:
                button.focused = False
        controller = self.game.menu_controller(self.tabs.focus_order())
        if focus is not None and focus in controller.buttons:
            controller.buttons[0].focused = False
            focus.focused = True
        self.controller = controller
        self.tabs.refresh(self.game.mouse.position)  # the lit row and tab follow

    def focused_button(self) -> str | None:
        """Name of the Settings button the keyboard focus is on, if any."""
        assert self.controller is not None
        focused = self.controller.focused
        return None if focused is None else self.tabs.name_of(focused)

    def show_tab(self, key: str, *, focus_tab: bool = False) -> None:
        """Opens Settings tab `key`; the keyboard focus stays on the button it
        was on if that is still in the new order (or moves to the tab button)."""
        self.game.apply_ui_scale()  # a rebuild still waiting happens now, before the tab
        self.cancel_binding(everything=True)
        assert self.controller is not None
        focus = self.controller.focused
        self.tabs.select(key)
        self.tab = key
        if focus_tab:
            focus = self.game.panel_manager["settings"][self.tabs.tab(key).button]
        self.build_controller(focus)

    # ── opening, leaving, per frame ───────────────────────────────────────────

    def open(self, return_panel: str) -> None:
        """Opens Settings on its first tab; Back leads to `return_panel`."""
        self.return_panel = return_panel
        self.cancel_binding(everything=True)
        self.game.note_saved_settings()  # only a change made here is saved
        self.game.panel_manager.current_panel = "settings"
        self.game.update_frame_rate()  # the window may have moved to another monitor
        self.show_tab(DEFAULT_TAB, focus_tab=True)

    def leave(self) -> None:
        """Settings' Back (and Esc there): save (a last time; the page already
        saves each change, see `update`), then return to where the screen was
        opened from -- the main menu, or the pause menu."""
        self.game.apply_ui_scale()  # a rebuild still waiting happens now
        self.cancel_binding(everything=True)
        self.game.save_settings()
        self.game.panel_manager.current_panel = self.return_panel
        self.return_panel = "main_menu"

    def update(self) -> None:
        """Once per frame while Settings is the open page: refreshes the tabs and
        saves any change. This is the page's one place that saves after a
        change, so no handler needs its own save call, and the browser (where
        the tab can close at any moment) never loses one. A change waits while the
        left mouse button is really down (a slider saves once, when released;
        a release that got lost doesn't block it) and while a
        KEYS row waits for a key or the swap question is open (it saves once the
        question is answered)."""
        if not self.game.left_button_down and not self.rebinder.busy:
            self.game.save_settings_if_changed()
        self.tabs.refresh(self.game.mouse.position)
        # Picks up F11-triggered mode changes. In the browser this asks
        # the page, so it polls (a click refreshes at once; Esc out of
        # fullscreen shows within FULLSCREEN_POLL_FRAMES).
        self._fullscreen_poll = (self._fullscreen_poll + 1) % FULLSCREEN_POLL_FRAMES
        if not web.is_web() or self._fullscreen_poll == 0:
            self._refresh_window_mode_label()

    # ── labels ────────────────────────────────────────────────────────────────

    def _refresh_window_size_label(self) -> None:
        w, h = self.game.resolution
        self.game.panel_manager["settings"]["window_size_value_text"].set_text(
            f"{w}x{h}"
        )

    def _refresh_window_mode_label(self) -> None:
        """The window mode row's value. In the browser that row is the
        Fullscreen checkbox: checked when the mode the engine reports is
        fullscreen, which is the requested one at once and the browser's real
        state once it has answered (so a refusal ends up unchecked again)."""
        game = self.game
        settings = game.panel_manager["settings"]
        if web.is_web():
            on = game.window_mode == "fullscreen"
            settings["window_mode_check_button"].set_state(CHECKED if on else None)
        else:
            text = tr(f"settings.window_mode_{game.window_mode}")
            settings["window_mode_value_text"].set_text(text)

    def refresh_frame_rate_label(self) -> None:
        entry = self.game.frame_rate_options.entry(self.game.frame_rate)
        if entry.cap is None:
            text = tr("settings.frame_rate_no_limit")
        elif entry.is_screen:
            text = tr("settings.frame_rate_screen", rate=entry.cap)
        else:
            text = str(entry.cap)
        self.game.panel_manager["settings"]["frame_rate_value_text"].set_text(text)

    def refresh_ui_scale_label(self) -> None:
        self.game.panel_manager["settings"]["ui_scale_value_text"].set_text(
            f"{self.game.ui_scale_step}%"
        )

    def _apply_platform_rows(self) -> None:
        """Hides the rows this platform doesn't show (`hidden_rows()`: in the
        browser Window size, since the canvas has a fixed size, Frame rate, since
        the browser paces the frames, Skip intro, since there is no splash, and
        Logs, since there are no log files). In the browser the window mode row
        also becomes the Fullscreen toggle (its caption is set here, in code, so
        it follows the language through `refresh_language`); on the desktop it
        keeps its arrows, and the browser's checkbox and click area are
        hidden."""
        settings = self.game.panel_manager["settings"]
        for row in hidden_rows():
            settings[f"{row}_row"].active = False
        if not web.is_web():
            settings["window_mode_check_button"].active = False
            settings["window_mode_row_button"].active = False
            return
        for name in ("back_button", "next_button", "value_text"):
            settings[f"window_mode_{name}"].active = False
        settings["window_mode_label_text"].set_text(
            tr("settings.window_mode_fullscreen")
        )

    def refresh_toggle_boxes(self) -> None:
        """Checks the box of every ON toggle and empties the rest."""
        settings = self.game.panel_manager["settings"]
        for key, on in self.game.toggles.items():
            settings[f"{key}_check_button"].set_state(CHECKED if on else None)

    def _refresh_language_label(self) -> None:
        """The language row shows the current language's own name (its
        `_meta.name`, written in capitals in the language file)."""
        name = localization.languages()[localization.language]
        self.game.panel_manager["settings"]["language_value_text"].set_text(name)

    def refresh_language(self) -> None:
        """Re-sets the page's texts the game builds in code (the labels,
        the browser's Fullscreen caption), in the current language."""
        self._refresh_window_mode_label()
        self.refresh_frame_rate_label()
        self._apply_platform_rows()
        self._refresh_language_label()

    def _refresh_volume_label(self, volume: VolumeSetting) -> None:
        self.game.panel_manager["settings"][volume.label].set_text(
            f"{round(getattr(self.game.audio, volume.getter)() * 100)}%"
        )

    def _refresh_speed_label(self, speed: SpeedSetting) -> None:
        self.game.panel_manager["settings"][speed.label].set_text(
            f"{self.game.camera_speeds[speed.key]}%"
        )

    # ── events ────────────────────────────────────────────────────────────────

    def handle_event(self, event) -> None:
        """Everything Settings does with an event once the panel's own widgets
        have seen it: the swap question when it is open, a key for the row that
        waits for one, the keyboard controller, the checkbox under a moving
        mouse, then the buttons."""
        assert self.controller is not None
        if self.rebinder.question is not None:
            self._handle_question_event(event)
            return
        if self._capture_key(event) or self.rebinder.holds_back(event):
            return
        if _is_click_press(event):
            self._cancel_wait_unless_on_its_row()
        if not self._move_on_keys_tab(event):
            self.controller.handle_event(event, self.game.mouse.position)
        if event.type == pygame.MOUSEMOTION:
            self._focus_hovered_checkbox()
        self._handle_buttons(event)

    # ── the KEYS tab: moving the focus, waiting for a key, the swap question ──

    def _move_on_keys_tab(self, event) -> bool:
        """On the KEYS tab the arrows and W/S move the focus by position
        (`app/keys_navigation.py`), not down the list as on the other tabs
        (`MenuController`). True if `event` was such a key."""
        if self.tab != "keys" or event.type != pygame.KEYUP:
            return False
        assert self.controller is not None
        current = self.controller.focused
        if current is None:
            return False
        settings = self.game.panel_manager["settings"]
        here = self.tabs.name_of(current)
        name = neighbor(here, event.key)
        if name is None:
            return False
        target = settings[name]
        self._focus(target, moves_down=target.rect.y > settings[here].rect.y)
        for button in self.controller.buttons:
            if button is not target:
                button.clear_hover()
        return True

    def _focus(self, target, *, moves_down: bool) -> None:
        """Gives `target` the keyboard focus, with the menus' switch sound."""
        assert self.controller is not None
        sound = "switch_down" if moves_down else "switch_up"
        self.game.audio.play_sfx(str(self.game.assets.sound_path(sound)))
        for button in self.controller.buttons:
            button.focused = button is target

    def _start_binding(self, action: str) -> None:
        """A rebindable row's click or Enter/Space (`SettingsRow.handler`): the
        row waits for the next key (a second click on it cancels)."""
        self.rebinder.start(action)

    def cancel_binding(self, *, everything: bool = False) -> bool:
        """Ends a wait or the swap question with no change (Esc, a tab change,
        leaving Settings, a lost window focus); `everything` also forgets the
        key still held back. True if something was waiting or asked."""
        was_busy = self.rebinder.busy
        if everything:
            self.rebinder.reset()
        else:
            self.rebinder.cancel()
        if was_busy:
            self._refresh_question()
        return was_busy

    @property
    def is_rebinding(self) -> bool:
        """A row waits for a key or the swap question is open."""
        return self.rebinder.busy

    def _capture_key(self, event) -> bool:
        """The key press a waiting row takes (a key repeat is not a press).
        True if `event` was one."""
        if (
            event.type != pygame.KEYDOWN
            or self.rebinder.waiting is None
            or getattr(event, "repeat", False)
        ):
            return False
        self.rebinder.press(event.key)
        self._refresh_question()
        return True

    def _cancel_wait_unless_on_its_row(self) -> None:
        """A mouse press anywhere but the waiting row cancels the wait (a press
        on it is a second click, which cancels it on release)."""
        waiting = self.rebinder.waiting
        if waiting is None:
            return
        row = self.game.panel_manager["settings"][f"{waiting}_key_button"]
        if not row.is_mouse_over(self.game.mouse.position):
            self.cancel_binding()

    def _handle_question_event(self, event) -> None:
        """Input while the swap question is open: Yes and No by mouse or keys
        (W/S, the arrows, Enter, Space); a press anywhere else is No."""
        if self.rebinder.holds_back(event):
            return
        settings = self.game.panel_manager["settings"]
        yes, no = settings["keys_dialog_yes"], settings["keys_dialog_no"]
        assert self._question_controller is not None
        self._question_controller.handle_event(event, self.game.mouse.position)
        if self.game.activate(yes, event):
            self._answer_question(True)
        elif self.game.activate(no, event):
            self._answer_question(False)
        elif _is_click_press(event) and not (
            yes.is_mouse_over(self.game.mouse.position)
            or no.is_mouse_over(self.game.mouse.position)
        ):
            self._answer_question(False)

    def _answer_question(self, swap: bool) -> None:
        self.rebinder.answer(swap)
        self._refresh_question()

    def _refresh_question(self) -> None:
        """Shows or hides the swap question's dialog to match the rebinder (also
        after the panels are rebuilt), with the names it asks about."""
        settings = self.game.panel_manager["settings"]
        question = self.rebinder.question
        for name in KEYS_DIALOG_OBJECTS:
            settings[name].active = question is not None
        if question is None:
            self._question_controller = None
            for name in ("keys_dialog_yes", "keys_dialog_no"):
                settings[name].focused = False
            return
        settings["keys_dialog_used_text"].set_params(
            name=key_label(question.key),
            action=tr(f"settings.key_{question.other}"),
        )
        if self._question_controller is None:
            self._question_controller = self.game.menu_controller(
                [settings["keys_dialog_yes"], settings["keys_dialog_no"]]
            )

    def key_caps(self, name: str, part: str = "row") -> list[CapSpec]:
        """The keycaps a KEYS `key_caps` object shows now (`key_caps.specs_for`)."""
        return specs_for(self.game.key_bindings, self.rebinder, name, part)

    def is_over_fixed_key(self, position: tuple[float, float]) -> bool:
        """Whether `position` is on a gray keycap of the shown KEYS tab."""
        return any(
            rect.collidepoint(position)
            for obj in self.game.panel_manager["settings"].values()
            if isinstance(obj, KeyCaps)
            for rect in obj.fixed_rects()
        )

    def question_object_ids(self) -> set[int]:
        """The swap question's objects: while it is open they alone take the
        mouse (the hand cursor), nothing behind them."""
        settings = self.game.panel_manager["settings"]
        return {id(settings[name]) for name in KEYS_DIALOG_OBJECTS}

    def _handle_buttons(self, event) -> None:
        panel = self.game.panel_manager["settings"]
        self.tabs.note_press(event, self.game.mouse.position)
        if self.game.activate(panel["back"], event):
            self.leave()
        elif self.game.activate(panel["reset"], event):
            self.game.reset_settings()
        else:
            self._handle_tab_event(panel, event)

    def _handle_tab_event(self, panel, event) -> None:
        """The tab buttons, then the rows' buttons, through SETTINGS_TABS.
        Every tab's buttons are asked, so a hidden one forgets a stale press;
        `activate` only lets the shown ones through; rows this platform
        hides (`visible_rows`) are never active."""
        for tab in SETTINGS_TABS:
            if self.game.activate(panel[tab.button], event):
                self.show_tab(tab.key)
                return
        for tab in SETTINGS_TABS:
            for row in tab.visible_rows:
                if self._row_activated(panel, row, event):
                    getattr(self, row.handler)(row.arg)
                    return

    def _row_activated(self, panel, row, event) -> bool:
        """Whether `row` was activated. A checkbox row's mouse click goes to its
        click area (the whole row, the box included, so one click switches it
        once); only the keys go to the box, the keyboard's stop."""
        if row.area is None:
            return self.game.activate(panel[row.button], event)
        if self.game.activate(panel[row.area], event):
            return True
        return event.type == pygame.KEYUP and self.game.activate(
            panel[row.button], event
        )

    def _focus_hovered_checkbox(self) -> None:
        """A mouse move over a checkbox row (anywhere on it, not only its box)
        gives the keyboard focus to the row's box, as a move onto a button gives
        it that button: Enter and Space then act on the lit row, never on
        wherever the focus was left. Only a move does this, so the keyboard
        isn't pulled back to a row under a resting mouse."""
        game = self.game
        assert self.controller is not None
        box = self.tabs.checkbox_under(game.mouse.position)
        if box is None or box.focused:
            return
        buttons = list(self.controller.buttons)
        current = self.controller.focused
        later = current is not None and buttons.index(box) > buttons.index(current)
        self._focus(box, moves_down=later)

    # ── the rows' handlers (`SettingsRow.handler` names) ──────────────────────

    def _cycle_window_size(self, step: int) -> None:
        self.game.cycle_resolution(step)
        self._refresh_window_size_label()

    def _cycle_window_mode(self, step: int) -> None:
        self.game.cycle_window_mode(step)
        self._refresh_window_mode_label()
        self._refresh_window_size_label()

    def _cycle_frame_rate(self, step: int) -> None:
        """The Frame rate row's `<` / `>`: the previous / next entry, wrapping."""
        game = self.game
        game.set_frame_rate(game.frame_rate_options.step(game.frame_rate, step))

    def _cycle_ui_scale(self, step: int) -> None:
        """The UI scale row's `<` / `>`: the previous / next step, wrapping (the
        panels follow after a short wait, see `Game.choose_ui_scale`)."""
        self.game.choose_ui_scale(ui_steps.cycle(self.game.ui_scale_step, step))

    def _cycle_language(self, step: int) -> None:
        """The Language row's `<` / `>`: the previous / next language, wrapping."""
        codes = list(localization.languages())
        self.game.set_language(
            codes[(codes.index(localization.language) + step) % len(codes)]
        )

    @staticmethod
    def _open_logs_folder(_arg: int | str) -> None:
        """The Logs row's button: shows the session logs in the file manager."""
        logs.open_logs_folder()

    def _toggle_setting(self, key: str) -> None:
        """A checkbox row's click or Enter/Space: flips toggle `key`."""
        self.game.set_toggle(key, not self.game.toggles[key])

    def _on_volume_changed(self, volume: VolumeSetting, value: float) -> None:
        """A Settings volume slider moved (`volume`: a VolumeSetting row)."""
        getattr(self.game.audio, volume.setter)(value)
        self._refresh_volume_label(volume)
        # GameAudio keeps its own channels in step; the bell's channel 2 is
        # the game's, so a bell already ringing follows master/SFX here.
        self.game.life_lost_feedback.apply_volume()

    def _on_speed_changed(self, speed: SpeedSetting, value: float) -> None:
        """A CONTROLS speed slider moved (`speed`: a SpeedSetting row): the
        stored value is the nearest step, and the slider's head moves onto it."""
        percent = percent_from_slider(value)
        self.game.set_camera_speed(speed.key, percent)
        self.game.panel_manager["settings"][speed.slider].set_value(
            slider_from_percent(percent)
        )
        self._refresh_speed_label(speed)
