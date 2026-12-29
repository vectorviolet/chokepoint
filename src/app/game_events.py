import logging
import math

import pygame

from pygamine.util.localization import tr

from pygamine import web
from app import keyboard_camera
from app.menu_actions import CONFIRM, action_of
from gameplay.towers.wrecks import repair_all
from ui.obstacle_info import CLEAR_BUTTON
from ui.tower_info import SELL_BUTTON, UPGRADE_BUTTON
from util.constants import GAME_SPEEDS

logger = logging.getLogger(__name__)

# After switching the music off in the browser, how long (ms) and how often (ms) the
# pause is repeated: a track that is still starting plays on despite a pause that came
# before it was ready (see GameEventsMixin._hold_music_paused).
WEB_REPAUSE_MS = 10_000
WEB_REPAUSE_INTERVAL_MS = 250

# A position outside the map, for a press the camera must not take.
OUTSIDE_MAP = (-1, -1)

# A right press that moved is still a click (it cancels) when it was released within
# this long (ms of real time) and the cursor never got farther than this (canvas px)
# from where the button went down. Anything longer or farther is a drag: it only pans.
RIGHT_CLICK_MAX_MS = 200
RIGHT_CLICK_MAX_PX = 80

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

    # Web only: until when the pause is repeated after a switch off (None: not
    # repeating), and when the next one is due (see _hold_music_paused).
    _repause_until: int | None = None
    _next_repause: int = 0
    # The tower or obstacle panel button the left button was pressed on, and what
    # the panel showed: (button, tower or obstacle). None once that press is over or
    # cut off.
    _action_press: tuple | None = None
    # When the right button went down (real time) and where (canvas px). The time is
    # None once that press can't be a quick click any more: it was cut off
    # (Game._end_drag_without_release) or got too far (_note_right_press_distance).
    _right_press_ms: int | None = None
    _right_press_pos: tuple[float, float] = (0.0, 0.0)

    def activate(self, button, event, *, sound: bool = True) -> bool:
        """True when the button was activated (click, or the confirm action on
        the focused button).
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
            and action_of(event) == CONFIRM
            and getattr(button, "focused", False)
        )
        if activated and sound:
            self.play_click(button)
        return activated

    def play_click(self, button) -> None:
        """The button's `on_click_sound`, or the default click."""
        sound = getattr(button, "on_click_sound", None) or self.click_sound_path
        if sound is not None:
            self.audio.play_sfx(str(sound))

    def _handle_main_menu_event(self, event) -> None:
        panel = self.panel_manager["main_menu"]
        if self.activate(panel["play"], event):
            if self._has_saved_game():
                self.play_page.open()
            else:
                self.select_save_slot(1)
                self._start_new_game()
        elif self.activate(panel["credits"], event):
            self.panel_manager["credits"][
                "credits_scroller"
            ].reset()  # replay from the top
            self.menu_controllers["credits"].focus()  # on Back
            self.panel_manager.current_panel = "credits"
        elif self.activate(panel["settings"], event):
            self.settings_screen.open("main_menu")
        elif self.activate(panel["exit"], event):
            self.on_exit_request()

    def _open_thanks(self) -> None:
        """The web build's Exit: a "Thanks for playing" screen instead of
        quitting (a browser tab can't be closed by the game)."""
        self.panel_manager.current_panel = "thanks"

    def _handle_thanks_event(self, event) -> None:
        panel = self.panel_manager["thanks"]
        if self.activate(panel["thanks_rate"], event):
            web.open_in_new_tab(self.itch_url)
        elif self.activate(panel["thanks_back"], event):
            self.panel_manager.current_panel = "main_menu"

    def _handle_credits_event(self, event) -> None:
        panel = self.panel_manager["credits"]
        if self.activate(panel["back"], event):
            self.panel_manager.current_panel = "main_menu"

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

    def _handle_game_event(self, event) -> None:
        if self.victory_panel.is_open:
            self._handle_victory_popup_event(event)
            return
        if self.game_over_panel.is_open:
            self._handle_gameover_popup_event(event)
            return
        if self.pause_panel.is_open:
            self._handle_pause_menu_event(event)
            return
        if self.sell_question.is_open:
            self._handle_sell_question_event(event)
            return
        if self._handle_select_all(event) or self._handle_area_key(event):
            return
        panel = self.panel_manager["game"]
        if self.activate(panel["menu_button"], event):
            self._open_pause_menu()
            return
        if self._handle_aim_wheel(event):
            return  # the wheel turns the route: it doesn't zoom too
        if self.key_bindings.is_action(event, "hide_hud"):
            self.hud_slide.toggle()
        ended_drag = self._pass_to_camera(event)
        if not (
            self._handle_area_drag(event, ended_drag)
            or self._handle_skill_event(event, ended_drag)
        ):
            self.tower_controller.handle_event(
                event, self.mouse.position, ended_drag=ended_drag
            )
        self._end_aim_for_placement()
        self._handle_tower_action_buttons(event)
        self._handle_tower_action_keys(event)
        self._handle_clear_button(event)
        self._handle_area_menu(event)
        self._handle_repair_all_button(event)
        self._handle_start_pause(event)
        self._handle_auto_pause_toggle(event)
        self._handle_keep_placing_toggle(event)
        self._handle_speed_toggle(event)

    def _pass_to_camera(self, event) -> bool:
        """Zooms and drag-pans the map. True when `event` is the release that ended
        a right-drag, which is no right-click: it must not cancel the placement,
        the selection or the air strike's aim."""
        position = self._canvas_position(event)
        starts_on_hud = (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 3
            and self.tower_controller.is_over_ui(position)
        )
        # A right press on the HUD starts no drag: the camera is told it was
        # outside the map, which also drops any press or drag it still held.
        if event.type == pygame.MOUSEMOTION and not self._right_dragged:
            # Where the map is if this motion turns the press into a drag.
            self._drag_start_center = keyboard_camera.center_of(self.camera)
        self.camera.handle_event(event, OUTSIDE_MAP if starts_on_hud else position)
        if self.camera.is_dragging:
            self._right_dragged = True
        self._note_right_press_distance(event, position)
        if event.type != pygame.MOUSEBUTTONUP or event.button != 3:
            return False
        if not self._right_dragged:
            return False
        if not self._is_quick_right_press():
            return True
        if (
            self.aiming
            or self._live_box is not None
            or self.tower_controller.has_something_to_cancel()
        ):
            # The click cancels something: undo the little pan it made. (With
            # nothing to cancel, the pan stays.)
            self.camera.center_on(self._drag_start_center)
        return False

    def _note_right_press_distance(self, event, position: tuple) -> None:
        """A right press that once got too far from its start is no click any more,
        even if the cursor comes back before the release."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            self._right_press_pos = position
        elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            if math.dist(position, self._right_press_pos) > RIGHT_CLICK_MAX_PX:
                self._right_press_ms = None

    def _is_quick_right_press(self) -> bool:
        """Whether the right press being released was short enough to be a click
        (never one that got too far, or that a popup, another page or a lost focus
        cut off)."""
        pressed_at = self._right_press_ms
        return (
            pressed_at is not None
            and pygame.time.get_ticks() - pressed_at <= RIGHT_CLICK_MAX_MS
        )

    # ── pause menu ───────────────────────────────────────────────────────────

    def _handle_pause_menu_event(self, event) -> None:
        """While the pause menu is open it takes all of the game panel's
        input: the rest of the HUD, the map and the hotkeys wait."""
        self.pause_panel.handle_event(event, self.mouse.position)
        panel = self.panel_manager["game"]
        if self.activate(panel["pause_back"], event):
            self._close_pause_menu()
        elif self.activate(panel["pause_settings"], event):
            self.settings_screen.open("game")
        elif self.activate(panel["pause_music"], event):
            self._toggle_music()
        elif self.activate(panel["pause_main_menu"], event):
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
        self._leave_run_for_main_menu(save=True)

    def _leave_run_for_main_menu(self, *, save: bool) -> None:
        """Every way out of a run to the main menu: stop it, save it unless
        `save` is False (a lost run isn't continuable), show the main menu.
        What a path closes first (the pause menu, the victory popup) is its
        own; Esc on an open popup leaves it open, and the next Continue or
        New game closes it."""
        logger.info("Left the run at wave %d", self.game_state.level)
        self._set_started(False)
        if save:
            self._save_game()
        self.panel_manager.current_panel = "main_menu"

    def _set_started(self, started: bool) -> None:
        self.game_state.is_started = started
        self.panel_manager["game"]["start_pause_button_icon"].set_state(
            "pause" if started else None
        )

    def _handle_victory_popup_event(self, event) -> None:
        self.victory_panel.handle_event(event, self.mouse.position)
        panel = self.panel_manager["game"]
        if self.activate(panel["victory_continue"], event):
            self.victory_panel.close()
            self._set_started(True)
        elif self.activate(panel["victory_play_again"], event):
            self.victory_panel.close()
            self._start_new_game()
        elif self.activate(panel["victory_main_menu"], event):
            self.victory_panel.close()
            self._leave_run_for_main_menu(save=True)

    def _handle_gameover_popup_event(self, event) -> None:
        self.game_over_panel.handle_event(event, self.mouse.position)
        panel = self.panel_manager["game"]
        if self.activate(panel["gameover_play_again"], event):
            self.game_over_panel.close()
            self._start_new_game()
        elif self.activate(panel["gameover_main_menu"], event):
            self.game_over_panel.close()
            self._leave_run_for_main_menu(save=False)

    def _is_plain_press(self, event, action: str) -> bool:
        """A fresh press of a key of `action` (Settings > KEYS): not a key
        repeat, and not with Ctrl, Alt or Meta held (Alt+Shift switches the
        keyboard layout on Windows). What the hotkeys with a button of their
        own use."""
        chord = pygame.KMOD_CTRL | pygame.KMOD_ALT | pygame.KMOD_META
        return (
            self.key_bindings.is_action(event, action)
            and not getattr(event, "repeat", False)
            and not getattr(event, "mod", 0) & chord
        )

    def _handle_tower_action_buttons(self, event) -> None:
        """The tower info panel's upgrade (a wreck's: repair) and sell buttons.
        A button acts only on a release over it that ends a press on it, with the
        same tower's panel up and the press never cut off in between (see
        _drop_cut_off_press)."""
        panel = self.panel_manager["game"]
        buttons = (panel[UPGRADE_BUTTON], panel[SELL_BUTTON])
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for button in buttons:
                if button.active and button.is_mouse_over(self.mouse.position):
                    self._action_press = (button, self.tower_info.tower)
        clicked = [b for b in buttons if self.activate(b, event, sound=False)]
        if not clicked or self._action_press != (clicked[0], self._selected_tower()):
            return
        self._act_on_selected_tower(clicked[0], sell=clicked[0] is buttons[1])

    def _handle_tower_action_keys(self, event) -> None:
        """The keys of the tower panel's two buttons (E: upgrade or repair, X:
        sell), under the same rules as the other hotkeys. They also work while
        the panel is hidden with the HUD."""
        for action, name in (
            ("upgrade_tower", UPGRADE_BUTTON),
            ("sell_tower", SELL_BUTTON),
        ):
            if self._is_plain_press(event, action):
                if self._selected_tower() is not None:
                    self._action_press = None  # a mouse press held meanwhile is over
                button = self.panel_manager["game"][name]
                self._act_on_selected_tower(button, sell=name == SELL_BUTTON)

    def _act_on_selected_tower(self, button, *, sell: bool) -> None:
        """Upgrades (repairs) or sells the selected tower, for a click on
        `button` or its key; nothing while a tower is being placed."""
        if self.tower_controller.is_construct_mode():
            return
        if sell:
            self.tower_controller.sell_selected()  # its coin clink is the sound
        elif self.tower_controller.upgrade_or_repair_selected():
            self.play_click(button)
        # At once, so a second press in the same frame meets the new state.
        self.tower_info.show(self._selected_tower())

    def _handle_clear_button(self, event) -> None:
        """The obstacle panel's Clear button, under the same press rule as the
        tower panel's."""
        button = self.panel_manager["game"][CLEAR_BUTTON]
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if button.active and button.is_mouse_over(self.mouse.position):
                self._action_press = (button, self.obstacle_info.obstacle)
        if not self.activate(button, event, sound=False):
            return
        if self._action_press != (button, self.game_state.selected_obstacle):
            return
        if self.tower_controller.clear_selected_obstacle():  # its thud is the sound
            self.obstacle_info.show(None)

    def _drop_cut_off_press(self) -> None:
        """Forgets the press on a tower, obstacle or area menu button once something has come
        between it and its release: a popup or another page, the panel hidden
        (Tab, placing) or rebuilt, or another selection. A left press or release
        anywhere and a lost focus end it too (Game.handle_event and update()).

        The same for a press on the map that is to launch the air strike: a
        popup, another page or the end of the aiming forgets it. And for a drag
        on the map: a popup, another page or the aiming cancels its box."""
        elsewhere = self.panel_manager.current_panel != "game" or self._any_popup_open()
        if elsewhere or not self.aiming:
            self._aim_press = False
        if elsewhere or self.aiming:
            self._cut_off_area_drag()
        if self._action_press is None:
            return
        button, subject = self._action_press
        state = self.game_state
        if (
            elsewhere
            or button not in self.panel_manager["game"].values()
            or not (button.active and button.visible)
            or (
                self._selected_tower() or state.selected_obstacle or state.selected_area
            )
            is not subject
        ):
            self._action_press = None

    def _handle_repair_all_button(self, event) -> None:
        """The HUD's Repair all button, or a press of its key (R): the same
        action either way (_repair_all). Like the other hotkeys, the key works
        while the HUD is hidden, ignores key repeat and Ctrl/Alt/Meta chords,
        and waits while a popup or the pause menu has the input."""
        button = self.panel_manager["game"]["repair_all_button"]
        is_hotkey = self._is_plain_press(event, "repair_all")
        if self.activate(button, event, sound=False) or is_hotkey:
            self._repair_all(button)

    def _repair_all(self, button) -> None:
        """Repairs the wrecks (of the selected area, if there is one: the area
        menu's Repair all is the same action), the cheapest first, as many as the money covers,
        with the button's click sound. Refused, the denied sound; the money
        flashes only when there is a wreck and the money is what's missing."""
        wrecks = self._repair_scope()
        if not repair_all(wrecks, self.game_state):
            if wrecks:
                self._deny_purchase()
            else:
                self.audio.play_sfx(str(self.assets.sound_path("denied")))
            return
        self.play_click(button)

    def _handle_start_pause(self, event) -> None:
        panel = self.panel_manager["game"]
        button = panel["start_pause_button"]
        # Its key (Space) is the keyboard shortcut for the same toggle the button does
        # -- there's no keyboard-focus system driving "game"-panel buttons
        # (unlike main_menu/play_menu's MenuController), so this is checked
        # directly rather than routed through activate()'s focused-Space
        # path, which only fires for a button that already has focus.
        is_hotkey = self.key_bindings.is_action(event, "start_pause")
        if not (self.activate(button, event) or is_hotkey):
            return
        if is_hotkey:
            self.play_click(button)
        self._set_started(not self.game_state.is_started)

    def _handle_auto_pause_toggle(self, event) -> None:
        """The HUD's hourglass (or a plain press of its key, P): auto-pause
        between waves on/off, a global setting saved at once (like the music
        toggle)."""
        button = self.panel_manager["game"]["auto_pause_button"]
        is_hotkey = self._is_plain_press(event, "pause_after_round")
        if not (self.activate(button, event) or is_hotkey):
            return
        if is_hotkey:
            self.play_click(button)
        self.auto_pause = not self.auto_pause
        self._refresh_auto_pause_button()
        self.save_settings()

    def _refresh_auto_pause_button(self) -> None:
        self.panel_manager["game"]["auto_pause_button"].set_state(
            "enabled" if self.auto_pause else None
        )

    def _handle_keep_placing_toggle(self, event) -> None:
        """The HUD's keep-placing toggle (or a press of its key, Shift): while on,
        placement mode stays on after a placement while another tower of
        the same type is affordable. A global setting saved at once, like
        auto-pause. Holding its key does nothing more than the press, and only
        a plain press counts: not with Ctrl, Alt or Meta held (Alt+Shift
        switches the keyboard layout on Windows)."""
        button = self.panel_manager["game"]["keep_placing_button"]
        is_hotkey = self._is_plain_press(event, "keep_placing")
        if not (self.activate(button, event) or is_hotkey):
            return
        if is_hotkey:
            self.play_click(button)
        self.keep_placing = not self.keep_placing
        self.save_settings()

    def _refresh_keep_placing_button(self) -> None:
        self.panel_manager["game"]["keep_placing_button"].set_state(
            "enabled" if self.keep_placing else None
        )

    def _deny_purchase(self, tower_type: int | None = None) -> None:
        """A tower, the air strike or its upgrade, or a tower's upgrade or repair the player
        can't afford was asked for: a short "denied" sound and a red flash of the money counter,
        which peeks back if the HUD is hidden."""
        self.audio.play_sfx(str(self.assets.sound_path("denied")))
        self.hud.flash_money()
        self.hud_slide.peek("money")

    def _handle_speed_toggle(self, event) -> None:
        """The HUD's speed button, or a plain press of its key (F)."""
        panel = self.panel_manager["game"]
        button = panel["speed_toggle_button"]
        is_hotkey = self._is_plain_press(event, "game_speed")
        if not (self.activate(button, event) or is_hotkey):
            return
        if is_hotkey:
            self.play_click(button)
        # x1 -> x2 -> x4 -> x1; an unknown speed goes back to x1.
        speed = self.game_state.speed
        index = GAME_SPEEDS.index(speed) if speed in GAME_SPEEDS else -1
        next_speed = GAME_SPEEDS[(index + 1) % len(GAME_SPEEDS)]
        self.game_state.speed = next_speed
        button.set_state(SPEED_BUTTON_STATES[next_speed])

    def _toggle_music(self) -> None:
        """The menus' music button and the pause menu's Music: one switch,
        shown the same everywhere and saved with the settings at once. After a
        muted start the track was never started: the first switch on starts it."""
        if self.audio.is_music_paused and not self._music_started:
            self._start_music()
        else:
            self.audio.toggle_music()
        if web.is_web() and self.audio.is_music_paused:
            now = pygame.time.get_ticks()
            self._repause_until = now + WEB_REPAUSE_MS
            self._next_repause = now + WEB_REPAUSE_INTERVAL_MS
        self.refresh_music_toggles()
        self.save_settings()

    def _hold_music_paused(self) -> None:
        """Each update(). In the browser a track that was started a moment ago
        (the first switch on) starts playing by itself once it is ready, even if
        the music was switched off meanwhile: pygbag's pause only reaches a track
        that is playing. So for WEB_REPAUSE_MS after a switch off the pause is
        repeated, until the music is switched on again."""
        if self._repause_until is None:
            return
        now = pygame.time.get_ticks()
        if not self.audio.is_music_paused or now >= self._repause_until:
            self._repause_until = None
        elif now >= self._next_repause:
            pygame.mixer.music.pause()
            self._next_repause = now + WEB_REPAUSE_INTERVAL_MS

    def refresh_music_toggles(self) -> None:
        paused = self.audio.is_music_paused
        for tab in self.panel_manager.keys():
            panel = self.panel_manager[tab]
            if "music_toggle_icon" in panel:  # the menus' icon buttons
                panel["music_toggle_icon"].set_state("paused" if paused else None)
            if "pause_music_text" in panel:  # the pause menu's Music button
                panel["pause_music_text"].set_text(
                    tr("pause.music_off" if paused else "pause.music_on")
                )
