"""The Play page (#22): one dark card per save slot, its bin, Back and the
delete question.

A used card continues its run and an empty one starts a new run in its slot.
Nothing is ever overwritten: a run is only ever started in an empty slot, so
with every slot used the player deletes one first. A broken slot's card is
locked; only its bin works. Every run goes through `Game.select_save_slot()`.

The keyboard: left and right between the cards, up from a card to its bin and
on to the music button, down to Back. The mouse lights what it is over, and the
two move one focus, so one control is lit.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, cast

import pygame

from app.menu_actions import DOWN, LEFT, RIGHT, UP, ActionMenu
from app.save_slots import SLOTS, SlotState, SlotSummary
from pygamine.util.localization import tr
from ui.dark_widgets import BinButton, DarkCard
from ui.overlay_panel import OverlayPanel

if TYPE_CHECKING:
    from app.game import Game

MUSIC_BUTTON = "music_toggle_button"
POPUP_BUTTONS = ("delete_cancel", "delete_confirm")  # the first is focused
POPUP_OBJECTS = (
    "delete_overlay",
    "delete_popup_bg",
    "delete_title_text",
    "delete_info_text",
    "delete_warning_text",
    "delete_cancel",
    "delete_cancel_text",
    "delete_confirm",
    "delete_confirm_text",
)


def date_text(when: datetime) -> str:
    """`when`'s date, written the language's way (`format.date`)."""
    return tr(
        "format.date",
        year=f"{when.year}",
        month=f"{when.month:02d}",
        day=f"{when.day:02d}",
    )


def run_text(summary: SlotSummary) -> str:
    """One line about a slot's run, for the delete question."""
    if summary.state is SlotState.BROKEN:
        return tr("play.unreadable")
    parts = []
    if summary.wave is not None:
        parts.append(tr("play.round", level=summary.wave))
    if summary.saved_at is not None:
        parts.append(date_text(summary.saved_at))
    return "  ·  ".join(parts)


def latest(summaries: list[SlotSummary]) -> int:
    """The index of the run saved last (the first run if none is dated, the
    first slot if there is no run)."""
    used = [i for i, s in enumerate(summaries) if s.state is SlotState.USED]
    if not used:
        return 0
    return max(used, key=lambda i: summaries[i].saved_at or datetime.min)


class SlotMenu(ActionMenu):
    """The page's keyboard moves, by this table rather than by positions (the
    bins lie on their cards). `buttons`: the cards, the bins, Back, music."""

    def __init__(self, cards: list, bins: list, back: Any, music: Any, *args) -> None:
        self.cards: list[DarkCard] = cards
        self.bins: list[BinButton] = bins
        self._last_slot = 0  # where Up from Back returns to
        super().__init__([*cards, *bins, back, music], *args)

    def main_stop(self, slot: int) -> int:
        """The button index of slot index `slot`: its card, or its bin if the
        card is locked."""
        card = self.cards[slot]
        return slot + len(self.cards) if card.locked else slot

    def focus_slot(self, slot: int) -> None:
        self._last_slot = slot
        self.focus(self.main_stop(slot))

    def _target(self, here: int, direction: str) -> int | None:
        count = len(self.cards)
        back, music = 2 * count, 2 * count + 1
        if here == back:
            return self.main_stop(self._last_slot) if direction == UP else None
        if here == music:
            if direction == DOWN:
                return self.main_stop(self._last_slot)
            return self.main_stop(0) if direction == RIGHT else None
        slot, on_bin = here % count, here >= count
        self._last_slot = slot
        if direction in (LEFT, RIGHT):
            return self._beside(slot + (-1 if direction == LEFT else 1), on_bin)
        if direction == UP:
            return music if on_bin or not self.bins[slot].active else count + slot
        return self.main_stop(slot) if on_bin and not self.cards[slot].locked else back

    def _beside(self, slot: int, on_bin: bool) -> int | None:
        if slot < 0:
            return 2 * len(self.cards) + 1  # the music button, in the corner
        if slot >= len(self.cards):
            return None
        if on_bin and self.bins[slot].active:
            return len(self.cards) + slot
        return self.main_stop(slot)


class PlayPage:
    def __init__(self, game: Game) -> None:
        self.game = game
        self.summaries: list[SlotSummary] = []
        self.deleting: int | None = None  # the slot the question asks about
        self.popup: OverlayPanel | None = None
        self._menu: SlotMenu | None = None

    # ── building ─────────────────────────────────────────────────────────────

    def bind(self) -> None:
        """Picks up the objects of a freshly (re)built page, keeping the focus
        and an open question."""
        focus = None if self._menu is None else self._menu.focused_index()
        panel = self.game.panel_manager["play_menu"]
        self._cards = [cast(DarkCard, panel[f"slot{n}_card"]) for n in SLOTS]
        self._bins = [cast(BinButton, panel[f"slot{n}_delete"]) for n in SLOTS]
        for card, bin_button in zip(self._cards, self._bins):
            card.cutout = bin_button
        self._back = panel["back"]
        self._music = panel[MUSIC_BUTTON]
        self._menu = SlotMenu(
            self._cards,
            self._bins,
            self._back,
            self._music,
            self.game.audio,
            self.game.assets.sound_path("switch_up"),
            self.game.assets.sound_path("switch_down"),
        )
        popup = OverlayPanel(
            self.game.panel_manager,
            POPUP_OBJECTS,
            POPUP_BUTTONS,
            self.game.menu_controller,
            panel="play_menu",
        )
        if self.popup is not None and self.popup.menu is not None:
            assert popup.menu is not None
            popup.menu.focus(self.popup.menu.focused_index() or 0)
            popup.is_open = self.popup.is_open
        popup.rebind(self.game.panel_manager)
        self.popup = popup
        self._block_page(popup.is_open)
        self.refresh()
        if focus is not None:
            self._menu.focus(focus)
            self._keep_focus_usable()

    @property
    def menu(self) -> ActionMenu:
        """The keyboard menu of what is in front."""
        assert self._menu is not None and self.popup is not None
        if self.popup.is_open:
            assert self.popup.menu is not None
            return self.popup.menu
        return self._menu

    @property
    def open_popup(self) -> OverlayPanel | None:
        return self.popup if self.popup is not None and self.popup.is_open else None

    def popup_object_ids(self) -> set[int]:
        panel = self.game.panel_manager["play_menu"]
        return {id(panel[name]) for name in POPUP_OBJECTS}

    # ── showing ──────────────────────────────────────────────────────────────

    def open(self) -> None:
        """Shows the page, the focus on the run saved last."""
        assert self._menu is not None
        self._close_question()
        self.refresh()
        self._forget_presses()
        self._menu.focus_slot(latest(self.summaries))
        self.game.panel_manager.current_panel = "play_menu"

    def refresh(self) -> None:
        """Reads the slots and sets what each card shows (also after a language
        switch: the dates and the question are written here)."""
        self.summaries = self.game.save_slots.summaries()
        panel = self.game.panel_manager["play_menu"]
        for card, bin_button, summary in zip(self._cards, self._bins, self.summaries):
            n = summary.slot
            state = summary.state
            used = state is SlotState.USED
            broken = state is SlotState.BROKEN
            card.empty = state is SlotState.EMPTY
            card.locked = broken
            bin_button.active = not card.empty
            round_text = panel[f"slot{n}_round_text"]
            round_text.active = used and summary.wave is not None
            if summary.wave is not None:
                round_text.set_params(level=summary.wave)
            date = panel[f"slot{n}_date_text"]
            date.active = used and summary.saved_at is not None
            if summary.saved_at is not None:
                date.set_text(date_text(summary.saved_at))
            panel[f"slot{n}_new_text"].active = card.empty
            panel[f"slot{n}_mark_text"].active = broken
            panel[f"slot{n}_unreadable_text"].active = broken
        panel["slots_full_text"].active = all(
            s.state is not SlotState.EMPTY for s in self.summaries
        )
        if self.deleting is not None:
            summary = self.summaries[SLOTS.index(self.deleting)]
            panel["delete_info_text"].set_text(run_text(summary))
        self._keep_focus_usable()

    def _keep_focus_usable(self) -> None:
        """A focus left on a hidden bin or a locked card moves to its slot."""
        menu = self._menu
        assert menu is not None
        here = menu.focused_index()
        if here is None or here >= 2 * len(SLOTS):
            return
        button = cast(Any, menu.buttons[here])
        if not button.active or getattr(button, "locked", False):
            menu.focus_slot(here % len(SLOTS))

    # ── input ────────────────────────────────────────────────────────────────

    def handle_event(self, event: pygame.event.Event) -> None:
        game = self.game
        popup = self.popup
        assert popup is not None and self._menu is not None
        self.menu.handle_event(event, game.mouse.position)
        cancel, confirm = (game.panel_manager["play_menu"][n] for n in POPUP_BUTTONS)
        page = [*self._cards, *self._bins, self._back]
        live = [cancel, confirm] if popup.is_open else page
        for button in (*page, cancel, confirm):
            if button not in live:  # it still sees the release of its press
                button.is_clicked(event, game.mouse.position)
        if popup.is_open:
            self._unlight_behind()
        pressed = None
        for button in live:  # every one sees the event; one acts
            if game.activate(button, event, sound=False) and pressed is None:
                pressed = button
        if pressed is None:
            return
        game.play_click(pressed)
        self._act(pressed, cancel, confirm)

    def _act(self, button: Any, cancel: Any, confirm: Any) -> None:
        if button is cancel:
            self._close_question()
        elif button is confirm:
            self._delete()
        elif button is self._back:
            self.game.panel_manager.current_panel = "main_menu"
        elif button in self._bins:
            self._ask(SLOTS[self._bins.index(button)])
        else:
            self._play(SLOTS[self._cards.index(button)])

    def go_back(self) -> None:
        """Esc: ends the question, else leaves the page."""
        if self.open_popup is not None:
            self._close_question()
        else:
            self.game.panel_manager.current_panel = "main_menu"

    def _play(self, slot: int) -> None:
        """Continues `slot`'s run, or starts one there if it is empty (read
        again: the file decides, not what the card showed)."""
        game = self.game
        try:
            game.select_save_slot(slot)
        except ValueError:  # broken since the page was read
            self.refresh()
            return
        if game.save_slots.summary(slot).state is SlotState.EMPTY:
            game._start_new_game()
        else:
            game._load_game()

    # ── the delete question ──────────────────────────────────────────────────

    def _ask(self, slot: int) -> None:
        assert self.popup is not None and self._menu is not None
        self.deleting = slot
        self._menu.focus_slot(SLOTS.index(slot))
        self._menu.focus(len(SLOTS) + SLOTS.index(slot))  # back to the bin after
        self._block_page(True)
        self.popup.open()
        self.refresh()

    def _block_page(self, blocked: bool) -> None:
        """Whether the question is over the cards and bins."""
        for button in (*self._cards, *self._bins):
            button.blocked = blocked
            if blocked:
                button.clear_hover()
        if blocked:
            self._unlight_behind()

    def _unlight_behind(self) -> None:
        """Back and the music button are ordinary buttons, which the mouse
        lights even behind the question."""
        self._back.clear_hover()
        self._music.clear_hover()

    def _close_question(self) -> None:
        assert self.popup is not None
        self.deleting = None
        self._block_page(False)
        self.popup.close()

    def _delete(self) -> None:
        assert self._menu is not None and self.deleting is not None
        slot = self.deleting
        self._close_question()
        self.game.delete_save_slot(slot)
        self.refresh()
        self._menu.focus_slot(SLOTS.index(slot))

    def _forget_presses(self) -> None:
        """A press the page didn't see released (it was left by Esc) is over."""
        release = pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=(-1, -1))
        for button in (*self._cards, *self._bins, self._back):
            button.is_clicked(release, None)
