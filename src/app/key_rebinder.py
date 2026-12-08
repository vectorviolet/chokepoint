"""The state of a rebinding on the Settings > KEYS tab: which row waits for a key,
whether the last key was refused, and the swap question.

No pygame objects here: `SettingsScreen` shows this state (the waiting keycap, the
question's dialog) and feeds it the key presses. The states are
`idle` -> `waiting` (a row was clicked) -> back to `idle` (a key was bound, or the
wait was canceled) or on to a `question` (the key is another action's: swap?) ->
`idle`.

While a row waits no key event goes on to the page (the focus doesn't move, Enter
and Space press nothing), and `SettingsScreen` sends the question's keys to the
question alone. The key that was just bound (or that opened the question) is also
held back until it is released, so its release can't press the focused row again.
"""

from __future__ import annotations

from dataclasses import dataclass

import pygame
from pygamine.util.input_map import KeyBindingError

from app.key_bindings import KeyBindings, canonical


@dataclass(frozen=True)
class SwapQuestion:
    """`key` is `other`'s; should `action` take it and `other` take `action`'s?"""

    action: str
    key: int
    other: str


class KeyRebinder:
    """Waiting for a key, and asking before a swap. One per `SettingsScreen`."""

    def __init__(self, bindings: KeyBindings) -> None:
        self._bindings = bindings
        self.waiting: str | None = None  # the action whose row waits for a key
        self.reserved = False  # the last key pressed while waiting was refused
        self.question: SwapQuestion | None = None
        # The key bound last, whose events are held back until its release.
        self._held_back: int | None = None

    @property
    def busy(self) -> bool:
        return self.waiting is not None or self.question is not None

    def start(self, action: str) -> None:
        """The row of `action` starts waiting for a key. Asking for the row that
        already waits cancels it, like a second click on it."""
        assert not self._bindings.is_locked(action), f"{action!r} can't be rebound"
        if self.waiting == action:
            self.cancel()
            return
        self.cancel()
        self.waiting = action

    def cancel(self) -> bool:
        """Ends a wait or a question with nothing changed. True if there was one."""
        was_busy = self.busy
        self.waiting = None
        self.reserved = False
        self.question = None
        return was_busy

    def reset(self) -> None:
        """`cancel()`, and forget the key held back too: for leaving the page, a
        tab change or a lost window focus, where its release may never arrive."""
        self.cancel()
        self._held_back = None

    def press(self, key: int) -> None:
        """A key was pressed while a row waits: binds it, asks about a swap if
        another action has it, or (a reserved key) says so and keeps waiting."""
        action = self.waiting
        assert action is not None, "press() needs a waiting row"
        key = canonical(key)
        try:
            other = self._bindings.rebind(action, key)
        except KeyBindingError:
            self.reserved = True
            return
        self._held_back = key
        self.waiting = None
        self.reserved = False
        if other is not None:
            self.question = SwapQuestion(action, key, other)

    def answer(self, swap: bool) -> None:
        """The swap question's Yes (`swap`) or No."""
        question = self.question
        assert question is not None, "answer() needs a question"
        if swap:
            self._bindings.swap(question.action, question.other)
        self.question = None

    def holds_back(self, event: pygame.event.Event) -> bool:
        """True for a key event the page must not see: any while a row waits, and
        the presses and release of the key just bound (until that release)."""
        if event.type not in (pygame.KEYDOWN, pygame.KEYUP):
            return False
        if self._held_back is not None and canonical(event.key) == self._held_back:
            if event.type == pygame.KEYUP:
                self._held_back = None
            return True
        return self.waiting is not None
