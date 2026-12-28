"""The air strike's input: its button and key, aiming, launching and its
upgrade panel. A mixin of Game, like app.game_events."""

from typing import TYPE_CHECKING, Any

import pygame

from app.key_bindings import TOWER_ACTIONS
from ui.game_cursor import BUY_BUTTON, PLACE
from ui.skill_bar import ARROW, SKILL

if TYPE_CHECKING:
    from app.game import Game

# The fourth tower key is the skill's: the action keeps its saved name, so a
# player's rebind survives.
STRIKE_ACTION = TOWER_ACTIONS[-1]
UPGRADES_ACTION = "upgrade_planes"  # likewise: it opens the upgrade panel


class SkillEventsMixin:
    """`self` is the Game."""

    def _handle_skill_event(self: Any, event, ended_drag: bool) -> bool:
        """The game panel's events that are the air strike's. True when this one
        was used up: the placement controller must not act on it too."""
        self.skill_bar.open_allowed(self.strike.state.unlocked)
        aimed_press = self._note_aim_press(event)
        if self._handle_skill_keys(event) or self._handle_skill_bar(event):
            return True
        if event.type != pygame.MOUSEBUTTONUP:
            return False
        if event.button == 3 and self.aiming and not ended_drag:
            self.aiming = False
            return True
        if event.button != 1 or not self._is_on_map(self.mouse.position):
            return False
        self.skill_bar.close_panel()  # a click on the map puts the panel away
        if not (self.aiming and aimed_press):
            return False  # it takes a whole click on the map to launch
        self._launch_strike(self.mouse.position)
        return True

    def _note_aim_press(self: Any, event) -> bool:
        """Keeps whether the left button went down on the map while aiming; on
        its release, gives that and forgets it. Game._drop_cut_off_press forgets
        it too, once something comes between the two."""
        if getattr(event, "button", None) != 1:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN:
            self._aim_press = self.aiming and self._is_on_map(self.mouse.position)
            return False
        if event.type != pygame.MOUSEBUTTONUP:
            return False
        pressed, self._aim_press = self._aim_press, False
        return pressed

    def _is_on_map(self: Any, position: tuple) -> bool:
        if not self.game_area.collidepoint(position):
            return False
        if self.tower_controller.is_over_ui(position):
            return False
        world = self.camera.screen_to_world(position)
        return (
            0 <= world.x <= self.tilemap.map_width
            and 0 <= world.y <= self.tilemap.map_height
        )

    def _handle_skill_keys(self: Any, event) -> bool:
        if self._is_plain_press(event, STRIKE_ACTION):
            self._use_strike()
            return True
        if self._is_plain_press(event, UPGRADES_ACTION):
            self._toggle_upgrades()
            return True
        return False

    def _handle_skill_bar(self: Any, event) -> bool:
        """The button, the up-arrow and the panel's buy buttons."""
        used, clicked = self.skill_bar.handle_event(event, self.mouse.position)
        if clicked == SKILL:
            self._use_strike()
        elif clicked == ARROW:
            self._toggle_upgrades()
        elif clicked is not None:
            self._upgrade_strike(clicked)
        return used

    def _use_strike(self: Any) -> None:
        """The skill's button or key: unlocks it, else starts or stops aiming.
        While it cools down the click is refused."""
        state = self.strike.state
        if not state.unlocked:
            if self.strike.unlock():
                self.play_click(None)
            else:
                self._deny_purchase()
        elif self.aiming:
            self.aiming = False
        elif state.is_ready:
            self.tower_controller.cancel()  # no placement, no selection
            self.skill_bar.close_panel()
            self.aiming = True
            radius = self.strike.config.radius[state.levels["bombs"] - 1]
            self.bomb_impacts.prepare(radius, self.camera)
            self.play_click(None)
        else:
            self.audio.play_sfx(str(self.assets.sound_path("denied")))

    def _toggle_upgrades(self: Any) -> None:
        if not self.strike.state.unlocked:
            return
        if not self.hud_slide.groups["skill"].shown:
            return  # no panel to open: leave the placement or the aiming alone
        if self.skill_bar.is_open:
            self.skill_bar.close_panel()
            return
        self.aiming = False
        self.tower_controller.buying_tower_type = 0
        self.skill_bar.open_panel()

    def _upgrade_strike(self: Any, track: str) -> None:
        if self.strike.next_price(track) is None:
            return  # maxed: nothing, not even a sound
        if self.strike.upgrade(track):
            self.play_click(None)
        else:
            self._deny_purchase()

    def _handle_aim_wheel(self: Any, event) -> bool:
        if not self.aiming or event.type != pygame.MOUSEWHEEL or not event.y:
            return False
        # One step a notch, whatever the event counts.
        self.strike.state.turn(1 if event.y < 0 else -1)
        return True

    def _end_aim_for_placement(self: Any) -> None:
        """Picking a tower ends the aiming: the two exclude each other."""
        if self.tower_controller.is_construct_mode():
            self.aiming = False
            self.skill_bar.close_panel()

    def _launch_strike(self: Any, position: tuple) -> None:
        if self.strike.launch(self.camera.screen_to_world(position)):
            self.aiming = False
            self.play_click(None)

    def _reset_skill(self: Any) -> None:
        """A new or loaded run: nothing aimed, the panel closed."""
        self.aiming = False
        self._aim_press = False
        self.skill_bar.reset()

    def _update_skill(self: Any, frame_ms: float) -> None:
        game: Game = self
        if game.victory_panel.is_open or game.game_over_panel.is_open:
            self.aiming = False
            self.skill_bar.close_panel()
        if game._any_popup_open():
            self.skill_bar.cancel_press()
        if not game.hud_slide.groups["skill"].shown:
            self.skill_bar.close_panel()
        self.skill_bar.reduce_flashing = game.toggles["reduce_flashing"]
        self.skill_bar.aiming = self.aiming
        if self.aiming:
            self.strike_aim.update(frame_ms)
        self.skill_bar.update(frame_ms)

    def _battle_cursor_target(self: Any, position: tuple) -> str | None:
        """What the cursor is over in a battle with no popup (ui.game_cursor)."""
        if self.skill_bar.is_usable_at(position):
            return BUY_BUTTON
        if self.aiming and self._is_on_map(position):
            return PLACE
        return self.tower_controller.cursor_target(position)

    def _draw_strike_aim(self: Any, canvas: pygame.Surface) -> None:
        if not self.aiming or self._any_popup_open():
            return
        position = self.mouse.position
        if self._is_on_map(position):
            self.strike_aim.draw(canvas, self.camera, position)
