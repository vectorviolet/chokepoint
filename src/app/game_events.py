import pygame

from pygamine.util.localization import localization, tr

from app import ui_steps
from app.camera_settings import percent_from_slider, slider_from_percent
from app.settings_tabs import DEFAULT_TAB, SETTINGS_TABS
from pygamine import web
from util.constants import GAME_SPEEDS

# A position outside the map, for a press the camera must not take.
OUTSIDE_MAP = (-1, -1)

# The speed button's state at each game speed (None: its x1 look).
SPEED_BUTTON_STATES: dict[int, str | None] = {1: None, 2: "x2_active", 4: "x4_active"}
assert set(SPEED_BUTTON_STATES) == set(GAME_SPEEDS)  # one look per speed


class GameEventsMixin:
    """Per-panel input dispatch for Game.

    Game owns a `self.handlers` dict mapping panel name → handler; the base
    `handle_event` looks up the current panel and routes to the matching
    method on this mixin. Each handler reads from `self.panel_manager`
    and mutates game state via the surrounding Game.
    """

    def _activate(self, button, event, *, sound: bool = True) -> bool:
        """True when the button was activated (click or focused-Space/Enter).
        Plays the button's click sound on success, unless `sound` is False
        (the caller then decides, e.g. a refused purchase plays "denied").
        A button that isn't active (hidden with its tab or panel) never is."""
        if not button.active:
            # A press that began while the button was shown must not complete
            # later, when it's shown again. is_clicked() with no cursor
            # position never activates, and a mouse release clears the press.
            button.is_clicked(event, None)
            return False
        activated = button.is_clicked(event, self.mouse.position) or (
            event.type == pygame.KEYUP
            and event.key in (pygame.K_SPACE, pygame.K_RETURN)
            and getattr(button, "focused", False)
        )
        if activated and sound:
            self._play_click(button)
        return activated

    def _play_click(self, button) -> None:
        """The button's `on_click_sound`, or the default click."""
        sound = getattr(button, "on_click_sound", None) or self.click_sound_path
        if sound is not None:
            self.audio.play_sfx(str(sound))

    def _handle_main_menu_event(self, event) -> None:
        panel = self.panel_manager["main_menu"]
        if self._activate(panel["play"], event):
            if self._has_saved_game():
                self.panel_manager.current_panel = "play_menu"
            else:
                self._start_new_game()
        elif self._activate(panel["credits"], event):
            self.panel_manager["credits"][
                "credits_scroller"
            ].reset()  # replay from the top
            self.panel_manager.current_panel = "credits"
        elif self._activate(panel["settings"], event):
            self._open_settings("main_menu")
        elif self._activate(panel["exit"], event):
            self.on_exit_request()

    def _open_thanks(self) -> None:
        """The web build's Exit: a "Thanks for playing" screen instead of
        quitting (a browser tab can't be closed by the game)."""
        self.panel_manager.current_panel = "thanks"

    def _handle_thanks_event(self, event) -> None:
        panel = self.panel_manager["thanks"]
        if self._activate(panel["thanks_rate"], event):
            web.open_in_new_tab(self.itch_url)
        elif self._activate(panel["thanks_back"], event):
            self.panel_manager.current_panel = "main_menu"

    def _handle_play_menu_event(self, event) -> None:
        panel = self.panel_manager["play_menu"]
        if self._activate(panel["continue_game"], event):
            self._load_game()
        elif self._activate(panel["new_game"], event):
            self._start_new_game()
        elif self._activate(panel["back"], event):
            self.panel_manager.current_panel = "main_menu"

    def _handle_credits_event(self, event) -> None:
        panel = self.panel_manager["credits"]
        if self._activate(panel["back"], event):
            self.panel_manager.current_panel = "main_menu"

    def _handle_settings_event(self, event) -> None:
        panel = self.panel_manager["settings"]
        self.settings_tabs.note_press(event, self.mouse.position)
        if self._activate(panel["back"], event):
            self._leave_settings()
        elif self._activate(panel["reset"], event):
            self._reset_settings()
        else:
            self._handle_settings_tab_event(panel, event)

    def _handle_settings_tab_event(self, panel, event) -> None:
        """The tab buttons, then the rows' buttons, through SETTINGS_TABS.
        Every tab's buttons are asked, so a hidden one forgets a stale press;
        `_activate` only lets the shown ones through; rows this platform
        hides (`visible_rows`) are never active."""
        for tab in SETTINGS_TABS:
            if self._activate(panel[tab.button], event):
                self._show_settings_tab(tab.key)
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
            return self._activate(panel[row.button], event)
        if self._activate(panel[row.area], event):
            return True
        return event.type == pygame.KEYUP and self._activate(panel[row.button], event)

    def _open_settings(self, return_panel: str) -> None:
        """Opens Settings on its first tab; Back leads to `return_panel`."""
        self._settings_return_panel = return_panel
        self.panel_manager.current_panel = "settings"
        self._update_frame_rate()  # the window may have moved to another monitor
        self._show_settings_tab(DEFAULT_TAB, focus_tab=True)

    def _leave_settings(self) -> None:
        """Settings' Back (and Esc there): save, then return to where the
        screen was opened from -- the main menu, or the pause menu."""
        self._apply_ui_scale()  # a rebuild still waiting happens now
        self._save_settings()
        self.panel_manager.current_panel = self._settings_return_panel
        self._settings_return_panel = "main_menu"

    def _cycle_window_size(self, step: int) -> None:
        self.cycle_resolution(step)
        self._refresh_window_size_label()

    def _cycle_window_mode(self, step: int) -> None:
        self.cycle_window_mode(step)
        self._refresh_window_mode_label()
        self._refresh_window_size_label()

    def _cycle_frame_rate(self, step: int) -> None:
        """The Frame rate row's `<` / `>`: the previous / next entry, wrapping."""
        self._set_frame_rate(self._frame_rate_options.step(self.frame_rate, step))

    def _cycle_ui_scale(self, step: int) -> None:
        """The UI scale row's `<` / `>`: the previous / next step, wrapping (the
        panels follow after a short wait, see `_choose_ui_scale`)."""
        self._choose_ui_scale(ui_steps.cycle(self.ui_scale_step, step))

    def _cycle_language(self, step: int) -> None:
        """The Language row's `<` / `>`: the previous / next language, wrapping."""
        codes = list(localization.languages())
        self.set_language(
            codes[(codes.index(localization.language) + step) % len(codes)]
        )

    def _toggle_setting(self, key: str) -> None:
        """A checkbox row's click or Enter/Space: flips toggle `key`."""
        self.set_toggle(key, not self.toggles[key])

    def _on_volume_changed(self, volume, value: float) -> None:
        """A Settings volume slider moved (`volume`: a VolumeSetting row)."""
        getattr(self.audio, volume.setter)(value)
        self._refresh_volume_label(volume)
        # GameAudio keeps its own channels in step; the bell's channel 2 is
        # the game's, so a bell already ringing follows master/SFX here.
        self.life_lost_feedback.apply_volume()

    def _canvas_position(self, event) -> tuple[float, float]:
        """Where the mouse is for `event`, in canvas coordinates: a button or
        motion event's own position (`mouse.position` is only read once per
        frame, before the events are pumped, so it can be a motion behind), the
        live position for the wheel, converted by the mouse's offset and scale
        like `Mouse.update()` does."""
        if event.type in (
            pygame.MOUSEBUTTONDOWN,
            pygame.MOUSEBUTTONUP,
            pygame.MOUSEMOTION,
        ):
            raw = event.pos
        elif event.type == pygame.MOUSEWHEEL:
            raw = pygame.mouse.get_pos()
        else:
            return self.mouse.position
        scale_x, scale_y = self.mouse.scale
        offset_x, offset_y = self.mouse.offset
        return ((raw[0] - offset_x) * scale_x, (raw[1] - offset_y) * scale_y)

    def _on_speed_changed(self, speed, value: float) -> None:
        """A CONTROLS speed slider moved (`speed`: a SpeedSetting row): the
        stored value is the nearest step, and the slider's head moves onto it."""
        percent = percent_from_slider(value)
        self.set_camera_speed(speed.key, percent)
        self.panel_manager["settings"][speed.slider].set_value(
            slider_from_percent(percent)
        )
        self._refresh_speed_label(speed)

    def _handle_game_event(self, event) -> None:
        if self._victory_popup_open:
            self._handle_victory_popup_event(event)
            return
        if self._gameover_popup_open:
            self._handle_gameover_popup_event(event)
            return
        if self.pause_panel.is_open:
            self._handle_pause_menu_event(event)
            return
        panel = self.panel_manager["game"]
        if self._activate(panel["menu_button"], event):
            self._open_pause_menu()
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
            self.hud_slide.toggle()
        position = self._canvas_position(event)
        starts_on_hud = (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 3
            and self.tower_controller.is_over_ui(position)
        )
        # A right press on the HUD starts no drag: the camera is told it was
        # outside the map, which also drops any press or drag it still held.
        self.camera.handle_event(event, OUTSIDE_MAP if starts_on_hud else position)
        if self.camera.is_dragging:
            self._right_dragged = True
        # A right-button release that ended a drag pan is not a right-click:
        # it must not cancel the placement or the selection.
        ended_drag = (
            event.type == pygame.MOUSEBUTTONUP
            and event.button == 3
            and self._right_dragged
        )
        self.tower_controller.handle_event(
            event, self.mouse.position, ended_drag=ended_drag
        )
        self._handle_upgrade_plane_button(event)
        self._handle_start_pause(event)
        self._handle_auto_pause_toggle(event)
        self._handle_keep_placing_toggle(event)
        self._handle_speed_toggle(event)

    # ── pause menu ───────────────────────────────────────────────────────────

    def _handle_pause_menu_event(self, event) -> None:
        """While the pause menu is open it takes all of the game panel's
        input: the rest of the HUD, the map and the hotkeys wait."""
        panel = self.panel_manager["game"]
        if self._activate(panel["pause_back"], event):
            self._close_pause_menu()
        elif self._activate(panel["pause_settings"], event):
            self._open_settings("game")
        elif self._activate(panel["pause_music"], event):
            self._toggle_music()
        elif self._activate(panel["pause_main_menu"], event):
            self._leave_game_for_main_menu()

    def _open_pause_menu(self) -> None:
        """Opens the pause menu and pauses the game, remembering whether it
        was running so that closing the menu puts it back as it was."""
        if self.pause_panel.is_open:
            return
        self._resume_on_unpause = self.game_state.is_started
        self._set_started(False)
        self.pause_panel.open()

    def _close_pause_menu(self) -> None:
        if not self.pause_panel.is_open:
            return
        self.pause_panel.close()
        self._paused_by_focus_loss = False
        if self._resume_on_unpause:
            self._set_started(True)
        self._resume_on_unpause = False

    def _leave_game_for_main_menu(self) -> None:
        """The pause menu's Main menu: what the HUD menu button did before
        the pause menu -- pause, save the run, go to the main menu."""
        self.pause_panel.close()
        self._paused_by_focus_loss = False
        self._resume_on_unpause = False
        self.game_state.is_started = False
        self._save_game()
        self.panel_manager.current_panel = "main_menu"

    def _set_started(self, started: bool) -> None:
        self.game_state.is_started = started
        self.panel_manager["game"]["start_pause_button_icon"].set_state(
            "pause" if started else None
        )

    def _handle_victory_popup_event(self, event) -> None:
        panel = self.panel_manager["game"]
        if self._activate(panel["victory_continue"], event):
            self._close_victory_popup()
            self.game_state.is_started = True
            panel["start_pause_button_icon"].set_state("pause")
        elif self._activate(panel["victory_play_again"], event):
            self._close_victory_popup()
            self._start_new_game()
        elif self._activate(panel["victory_main_menu"], event):
            self._close_victory_popup()
            self.game_state.is_started = False
            self._save_game()
            self.panel_manager.current_panel = "main_menu"

    def _handle_gameover_popup_event(self, event) -> None:
        panel = self.panel_manager["game"]
        if self._activate(panel["gameover_play_again"], event):
            self._close_gameover_popup()
            self._start_new_game()
        elif self._activate(panel["gameover_main_menu"], event):
            self._close_gameover_popup()
            self.panel_manager.current_panel = "main_menu"

    @staticmethod
    def _is_plain_press(event, *keys) -> bool:
        """A fresh press of one of `keys`: not a key repeat, and not with Ctrl,
        Alt or Meta held (Alt+Shift switches the keyboard layout on Windows).
        What the hotkeys with a button of their own use."""
        chord = pygame.KMOD_CTRL | pygame.KMOD_ALT | pygame.KMOD_META
        return (
            event.type == pygame.KEYDOWN
            and event.key in keys
            and not getattr(event, "repeat", False)
            and not getattr(event, "mod", 0) & chord
        )

    def _handle_upgrade_plane_button(self, event) -> None:
        """The HUD's plane-upgrade button, or a U press: the same action
        either way (_upgrade_planes). Like the other hotkeys, U works while
        the HUD is hidden, ignores key repeat and Ctrl/Alt/Meta chords, and
        waits while a popup or the pause menu has the input (they return
        before this is reached)."""
        button = self.panel_manager["game"]["upgrade_plane_button"]
        is_hotkey = self._is_plain_press(event, pygame.K_u)
        if self._activate(button, event, sound=False) or is_hotkey:
            self._upgrade_planes(button)

    def _upgrade_planes(self, button) -> None:
        """The plane upgrade from the button or the U key: buys the upgrade with
        its click sound, or plays the denied sound and flashes the money
        counter if it's unaffordable. Nothing at all once it's bought (the
        button is grayed)."""
        if self.game_state.planes_upgraded:
            return  # maxed: grayed, and a click does nothing (not even a sound)
        if not self._buy_plane_upgrade():
            self._deny_purchase()  # the denied sound only, like a refused tower pick
            return
        self._play_click(button)

    def _buy_plane_upgrade(self) -> bool:
        """The plane upgrade: every plane flies at level 2 from now on, for its
        price. False, and nothing changes, if it's already bought or not
        affordable. The HUD button and the balance simulator both buy it
        through here."""
        if self.game_state.planes_upgraded:
            return False
        price = self.tower_config.plane_upgrade_price
        if self.game_state.money < price:
            return False
        # plane_level first: the money listener then shows the plane's buy
        # button in its lvl2 look and the plane-upgrade button maxed.
        self.game_state.plane_level = 2
        self.game_state.decrease_money(price)
        return True

    def _handle_start_pause(self, event) -> None:
        panel = self.panel_manager["game"]
        button = panel["start_pause_button"]
        # Space is the keyboard shortcut for the same toggle the button does
        # -- there's no keyboard-focus system driving "game"-panel buttons
        # (unlike main_menu/play_menu's MenuController), so this is checked
        # directly rather than routed through _activate()'s focused-Space
        # path, which only fires for a button that already has focus.
        is_hotkey = event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE
        if not (self._activate(button, event) or is_hotkey):
            return
        if is_hotkey:
            self._play_click(button)
        self.game_state.is_started = not self.game_state.is_started
        panel["start_pause_button_icon"].set_state(
            "pause" if self.game_state.is_started else None
        )

    def _handle_auto_pause_toggle(self, event) -> None:
        """The HUD's hourglass: auto-pause between waves on/off, a global
        setting saved at once (like the music toggle)."""
        if not self._activate(self.panel_manager["game"]["auto_pause_button"], event):
            return
        self.auto_pause = not self.auto_pause
        self._refresh_auto_pause_button()
        self._save_settings()

    def _refresh_auto_pause_button(self) -> None:
        self.panel_manager["game"]["auto_pause_button"].set_state(
            "enabled" if self.auto_pause else None
        )

    def _handle_keep_placing_toggle(self, event) -> None:
        """The HUD's keep-placing toggle (or a Shift press): while on,
        placement mode stays on after a placement while another tower of
        the same type is affordable. A global setting saved at once, like
        auto-pause. Holding Shift does nothing more than the press, and only
        a plain Shift press counts: not with Ctrl, Alt or Meta held (Alt+Shift
        switches the keyboard layout on Windows)."""
        button = self.panel_manager["game"]["keep_placing_button"]
        is_hotkey = self._is_plain_press(event, pygame.K_LSHIFT, pygame.K_RSHIFT)
        if not (self._activate(button, event) or is_hotkey):
            return
        if is_hotkey:
            self._play_click(button)
        self.keep_placing = not self.keep_placing
        self._save_settings()

    def _refresh_keep_placing_button(self) -> None:
        self.panel_manager["game"]["keep_placing_button"].set_state(
            "enabled" if self.keep_placing else None
        )

    def _deny_purchase(self, tower_type: int | None = None) -> None:
        """A tower (or the plane upgrade) the player can't afford was
        picked: a short "denied" sound and a red flash of the money counter,
        which peeks back if the HUD is hidden."""
        self.audio.play_sfx(str(self.assets.sound_path("denied")))
        self.hud.flash_money()
        self.hud_slide.peek("money")

    def _handle_speed_toggle(self, event) -> None:
        panel = self.panel_manager["game"]
        button = panel["speed_toggle_button"]
        if not self._activate(button, event):
            return
        # x1 -> x2 -> x4 -> x1; an unknown speed goes back to x1.
        speed = self.game_state.speed
        index = GAME_SPEEDS.index(speed) if speed in GAME_SPEEDS else -1
        next_speed = GAME_SPEEDS[(index + 1) % len(GAME_SPEEDS)]
        self.game_state.speed = next_speed
        button.set_state(SPEED_BUTTON_STATES[next_speed])

    def _toggle_music(self) -> None:
        """The menus' music button and the pause menu's Music: one switch,
        shown the same everywhere and saved with the settings at once."""
        self.audio.toggle_music()
        self._refresh_music_toggles()
        self._save_settings()

    def _refresh_music_toggles(self) -> None:
        paused = self.audio.is_music_paused
        for tab in self.panel_manager.keys():
            panel = self.panel_manager[tab]
            if "music_toggle_icon" in panel:  # the menus' icon buttons
                panel["music_toggle_icon"].set_state("paused" if paused else None)
            if "pause_music_text" in panel:  # the pause menu's Music button
                panel["pause_music_text"].set_text(
                    tr("pause.music_off" if paused else "pause.music_on")
                )
