"""The area selection's input (#294): the drag on the map, Ctrl+A, the menu's buttons
and keys, and the question before Sell all. A mixin of Game, like app.game_events.
The rules are gameplay.area's.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import pygame
from pygamine.util.localization import tr

from gameplay.area import BUY, REPAIR, SELL, UPGRADE, WHOLE_MAP, Area
from gameplay.towers.wrecks import wrecks
from ui.area_overlay import AreaView
from ui.area_text import sell_question
from util.text import money

# A left press on the map becomes a box once the pointer has been this far (canvas
# px) from where it went down for a press longer than CLICK_MAX_MS (real time), or
# farther than CLICK_MAX_PX at once. A quick click that moved a little stays a
# click, like the right button's (app.game_events).
DRAG_MIN_PX = 12
CLICK_MAX_MS = 200
CLICK_MAX_PX = 80


@dataclass
class AreaDrag:
    """The left button, held since a press on the map."""

    tile: tuple[int, int]  # (row, col) pressed on: the box's fixed corner
    position: tuple[float, float]  # canvas px
    pressed_at: int  # ms of real time
    farthest: float = 0.0  # px from `position`
    is_box: bool = False
    is_canceled: bool = False  # its release does nothing


class AreaEventsMixin:
    """`self` is the Game."""

    _action_press: tuple | None  # app.game_events'
    _area_drag: AreaDrag | None = None
    _area_view: AreaView | None = None  # what the map shows of it (_update_area)
    _resume_after_question = False  # was the run going when the question opened?

    # ── the drag ──────────────────────────────────────────────────────────────

    def _handle_area_drag(self: Any, event, ended_drag: bool) -> bool:
        """Starts, follows, cancels and ends a box. True when `event` was the
        box's: then it is no click for anything else on the map."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._start_area_drag(self._canvas_position(event))
            return False
        drag = self._area_drag
        if drag is None:
            return False
        if event.type == pygame.MOUSEMOTION and not event.buttons[0]:
            self._cut_off_area_drag()  # the release never arrived
            return False
        if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            self._follow_area_drag(self._canvas_position(event))
        if event.type != pygame.MOUSEBUTTONUP:
            return False
        if event.button == 3 and drag.is_box and not ended_drag:
            was_canceled, drag.is_canceled = drag.is_canceled, True
            return not was_canceled  # a second one is an ordinary right click
        if event.button != 1:
            return False
        self._area_drag = None
        if drag.is_box and not drag.is_canceled:
            self._finish_box(self._box_area(drag, self._canvas_position(event)))
        return drag.is_box

    def _start_area_drag(self: Any, position: tuple) -> None:
        self._area_drag = None
        if self.aiming or not self._is_on_map(position):
            return
        tile = self._map_tile(position)
        self._area_drag = AreaDrag(tile, position, pygame.time.get_ticks())

    def _map_tile(self: Any, position: tuple) -> tuple[int, int]:
        """The tile at `position`, or the map's nearest one outside the map."""
        row, col = self.tower_controller.tile_at(position)
        rows, cols = self.tower_controller.grid_size
        return min(max(row, 0), rows - 1), min(max(col, 0), cols - 1)

    def _follow_area_drag(self: Any, position: tuple) -> None:
        """Turns the press into a box once it is no click any more."""
        drag = self._area_drag
        drag.farthest = max(drag.farthest, math.dist(position, drag.position))
        if drag.is_box or drag.farthest <= DRAG_MIN_PX:
            return
        held_ms = pygame.time.get_ticks() - drag.pressed_at
        if held_ms > CLICK_MAX_MS or drag.farthest > CLICK_MAX_PX:
            drag.is_box = True
            self.tower_controller.deselect()  # a tower being placed stays picked
            self.skill_bar.close_panel()

    @property
    def _live_box(self: Any) -> AreaDrag | None:
        """The box being dragged now."""
        drag = self._area_drag
        if drag is None or not drag.is_box or drag.is_canceled:
            return None
        return drag

    def _box_area(self: Any, drag: AreaDrag, position: tuple) -> Area:
        """From the pressed tile to the one at `position`."""
        return Area(drag.tile, self._map_tile(position))

    def _finish_box(self: Any, area: Area) -> None:
        """The button was let go: a picked tower fills the box, else it is
        selected (unless there is nothing in it)."""
        contents = self.area_rules.contents(area)
        if not self.tower_controller.is_construct_mode():
            self.game_state.selected_area = None if contents.is_empty else area
            return
        tower_type = self.tower_controller.buying_tower_type
        if not contents.free:
            return  # like a click on a tile that can't be built on
        if self.area_rules.run(BUY[tower_type], area):
            self.tower_controller.end_placement()
        else:
            self._deny_purchase()

    def _cut_off_area_drag(self: Any) -> None:
        """Something came between the press and its release (a popup, another page,
        a lost focus, the air strike's aiming): a box is canceled, and a press
        that is no box yet is forgotten."""
        drag = self._area_drag
        if drag is None:
            return
        if drag.is_box:
            drag.is_canceled = True
        else:
            self._area_drag = None

    # ── Ctrl+A ────────────────────────────────────────────────────────────────

    def _handle_select_all(self: Any, event) -> bool:
        """Selects every tower and wreck. True when `event` was the key, which
        then does nothing else, whatever A is bound to."""
        if not self.select_all_key.take(event):
            return False
        if self.area_rules.contents(WHOLE_MAP).is_empty:
            return True
        self._cut_off_area_drag()
        self.aiming = False
        self.tower_controller.cancel()
        self.game_state.selected_area = WHOLE_MAP
        return True

    # ── the menu ──────────────────────────────────────────────────────────────

    def _handle_area_menu(self: Any, event) -> None:
        """The menu's buttons, under the tower panel buttons' press rule."""
        area = self.game_state.selected_area
        for action, button in self.area_menu.buttons.items():
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if button.active and button.is_mouse_over(self.mouse.position):
                    self._action_press = (button, area)
            if not self.activate(button, event, sound=False):
                continue
            if area is not None and self._action_press == (button, area):
                self._run_area_action(action)
            return

    def _handle_area_key(self: Any, event) -> bool:
        """Upgrade's and Sell's keys while an area is selected (Repair's is
        _repair_all, as always). True when `event` was one."""
        if self.game_state.selected_area is None:
            return False
        for key, action in (("upgrade_tower", UPGRADE), ("sell_tower", SELL)):
            if self._is_plain_press(event, key):
                self._action_press = None  # a mouse press held meanwhile is over
                self._run_area_action(action)
                return True
        return False

    def _run_area_action(self: Any, action: str) -> None:
        """A click on `action`'s button or its key: refused without the money for
        even the cheapest, nothing at all with nothing to do."""
        area = self.game_state.selected_area
        offer = self.area_rules.offers(self.area_rules.contents(area)).get(action)
        if offer is None:
            return
        if offer.is_refused:
            self._deny_purchase()
        elif action == SELL:
            self._ask_sell_all()
        else:
            self.area_rules.run(action, area)
            if action in (UPGRADE, REPAIR):  # the others have a sound of their own
                self.play_click(None)
            self._update_area()  # so a second press meets the new state

    def _repair_scope(self: Any) -> list:
        """The wrecks Repair all repairs: the selected area's, or every one."""
        area = self.game_state.selected_area
        if area is None:
            return wrecks(self.towers)
        return list(self.area_rules.contents(area).wrecks)

    def _update_area(self: Any) -> None:
        """Every frame: what is selected, or being dragged, as it is now. A
        selection with nothing left in it ends."""
        self._area_view = None
        if self._area_drag is not None:
            self._follow_area_drag(self.mouse.position)
        if (drag := self._live_box) is not None:
            self._area_view = self._drag_view(self._box_area(drag, self.mouse.position))
        area = self.game_state.selected_area
        contents = None if area is None else self.area_rules.contents(area)
        if contents is None or contents.is_empty:
            self.game_state.selected_area = None
            self.area_menu.hide()
            return
        offers = self.area_rules.offers(contents)
        self.area_menu.show(area, contents, offers, self.mouse.position)
        pointed = self.area_menu.pointed
        self._area_view = AreaView(area, contents, pointed, offers.get(pointed))

    def _drag_view(self: Any, area: Area) -> AreaView:
        contents = self.area_rules.contents(area)
        tower_type = self.tower_controller.buying_tower_type
        if not tower_type:
            return AreaView(area, contents, label=True)
        offer = self.area_rules.buy_offer(tower_type, contents)
        return AreaView(area, contents, BUY[tower_type], offer, label=True)

    def _draw_area(self: Any, canvas: pygame.Surface) -> None:
        if self._area_view is not None:
            self.area_overlay.draw(canvas, self.camera, self._area_view, self.game_area)

    def _obstacles_cleared(self: Any, centers: list) -> None:
        self.place_sell_feedback.obstacle_cleared(*centers)

    # ── the question before Sell all ──────────────────────────────────────────

    def _ask_sell_all(self: Any) -> None:
        """Opens the question, with the run paused while it is open: what it says
        stays true, and nothing is lost to it in a fight."""
        self._resume_after_question = self.game_state.is_started
        self._set_started(False)
        self._write_sell_question()
        self.sell_question.open()

    def _write_sell_question(self: Any) -> None:
        area = self.game_state.selected_area
        if area is None:
            return
        contents = self.area_rules.contents(area)
        refund = self.area_rules.offers(contents)[SELL].price
        panel = self.panel_manager["game"]
        panel["sell_all_info_text"].set_text(sell_question(contents, area.whole_map))
        panel["sell_all_refund_text"].set_text(
            tr("area.sell_gain", price=money(refund))
        )

    def _close_sell_question(self: Any, *, resume: bool = True) -> None:
        if not self.sell_question.is_open:
            return
        self.sell_question.close()
        if resume and self._resume_after_question:
            self._set_started(True)
        self._resume_after_question = False

    def _handle_sell_question_event(self: Any, event) -> None:
        self.sell_question.handle_event(event, self.mouse.position)
        panel = self.panel_manager["game"]
        if self.activate(panel["sell_all_cancel"], event):
            self._close_sell_question()
        elif self.activate(panel["sell_all_confirm"], event, sound=False):
            self._close_sell_question()
            area = self.game_state.selected_area
            if area is not None:
                self.area_rules.run(SELL, area)  # its coin clink is the sound
                self._update_area()

    def _reset_area(self: Any) -> None:
        """A new or loaded run: no box, no selection, no question."""
        self._area_drag = None
        self._area_view = None
        self.game_state.selected_area = None
        self._close_sell_question(resume=False)
        self.area_menu.hide()
