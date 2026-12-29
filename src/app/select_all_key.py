"""Ctrl+A (Cmd+A on a Mac), which selects every tower and wreck (#294).

A alone scrolls the map left, and the keyboard camera ignores modifiers on
purpose: Ctrl can count as held for good when its key-up never arrived (#254).
So a Ctrl counts here only if its own press was seen, and only for a moment
(`FRESH_MS`): one that is stuck soon means nothing again and A scrolls as ever.
The A of a Ctrl+A doesn't scroll until it is let go.
"""

from __future__ import annotations

from typing import Final

import pygame

SELECT_ALL_KEY: Final = pygame.K_a
MODIFIER_KEYS: Final = (
    pygame.K_LCTRL,
    pygame.K_RCTRL,
    pygame.K_LMETA,
    pygame.K_RMETA,
)
FRESH_MS: Final = 3000  # real time


class SelectAllKey:
    def __init__(self) -> None:
        self._pressed_at: dict[int, int] = {}  # the held modifiers' presses
        self._used = False  # A is down as part of a Ctrl+A

    def note(self, event: pygame.event.Event) -> None:
        """Every event, wherever it goes: keeps up with the modifiers."""
        if event.type == pygame.WINDOWFOCUSLOST:
            self.forget()
        elif event.type == pygame.KEYDOWN and event.key in MODIFIER_KEYS:
            self._pressed_at[event.key] = pygame.time.get_ticks()
        elif event.type == pygame.KEYUP:
            self._pressed_at.pop(event.key, None)
            if event.key == SELECT_ALL_KEY:
                self._used = False

    def forget(self) -> None:
        self._pressed_at.clear()
        self._used = False

    def take(self, event: pygame.event.Event) -> bool:
        """Whether `event` is the A of a Ctrl+A; the camera then ignores that A."""
        if event.type != pygame.KEYDOWN or event.key != SELECT_ALL_KEY:
            return False
        mod = getattr(event, "mod", 0)
        # Alt too: Ctrl+Alt is Alt Gr, which types a letter on some keyboards.
        if not mod & (pygame.KMOD_CTRL | pygame.KMOD_META) or mod & pygame.KMOD_ALT:
            return False
        now = pygame.time.get_ticks()
        if not any(now - at <= FRESH_MS for at in self._pressed_at.values()):
            return False
        self._used = True
        return True

    def ignored_by_camera(self) -> tuple[int, ...]:
        """The keys the keyboard camera must not read now. Asks the key's real
        state too, so a lost key-up can't keep A from scrolling."""
        if self._used and not pygame.key.get_pressed()[SELECT_ALL_KEY]:
            self._used = False
        return (SELECT_ALL_KEY,) if self._used else ()
