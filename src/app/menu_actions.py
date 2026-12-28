"""What a menu reacts to: the actions up, down, left, right, confirm and back,
and the one table of the keys that send them. A controller can later send the
same actions. These keys are fixed: Settings > KEYS rebinds the battle's keys,
never the menus'.

`ActionMenu` is pygamine's `MenuController` (focus, the mouse, the switch
sounds) moving by the buttons' positions instead of down one list: side by side
with left and right, stacked with up and down.
"""

from __future__ import annotations

from typing import Any, Final, cast

import pygame
from pygamine import MenuController

UP: Final = "up"
DOWN: Final = "down"
LEFT: Final = "left"
RIGHT: Final = "right"
CONFIRM: Final = "confirm"
BACK: Final = "back"

KEY_ACTIONS: Final = {
    pygame.K_UP: UP,
    pygame.K_w: UP,
    pygame.K_DOWN: DOWN,
    pygame.K_s: DOWN,
    pygame.K_LEFT: LEFT,
    pygame.K_a: LEFT,
    pygame.K_RIGHT: RIGHT,
    pygame.K_d: RIGHT,
    pygame.K_RETURN: CONFIRM,
    pygame.K_SPACE: CONFIRM,
    pygame.K_ESCAPE: BACK,
}
DIRECTIONS: Final = (UP, DOWN, LEFT, RIGHT)


def action_of(event: pygame.event.Event) -> str | None:
    """The menu action of a key event (pressed or released), else None."""
    if event.type not in (pygame.KEYDOWN, pygame.KEYUP):
        return None
    return KEY_ACTIONS.get(event.key)


def nearest(
    rects: list[pygame.Rect], here: pygame.Rect, direction: str
) -> pygame.Rect | None:
    """The one of `rects` that `direction` leads to from `here`: of those wholly
    on that side, one in line with `here` (the same column for up and down, the
    same row for left and right) if there is one, else any (a corner button);
    the closest first. None if nothing is on that side."""
    vertical = direction in (UP, DOWN)
    beyond = {
        UP: lambda r: r.bottom <= here.top,
        DOWN: lambda r: r.top >= here.bottom,
        LEFT: lambda r: r.right <= here.left,
        RIGHT: lambda r: r.left >= here.right,
    }[direction]

    def rank(rect: pygame.Rect) -> tuple[bool, int]:
        if vertical:
            in_line = rect.left < here.right and here.left < rect.right
        else:
            in_line = rect.top < here.bottom and here.top < rect.bottom
        dx, dy = rect.centerx - here.centerx, rect.centery - here.centery
        return not in_line, dx * dx + dy * dy

    return min((r for r in rects if beyond(r)), key=rank, default=None)


class HeldKeys:
    """The keys that went down where the player still is. A menu key acts on its
    release, so a release counts only if its press is still one of these: a press
    acts on the page where it began, or not at all, and overlapping presses there
    count in the order they are released. `at()` takes the
    place (anything comparable) and forgets every press when it changes."""

    def __init__(self) -> None:
        self._place: object = None
        self._keys: set[int] = set()

    def at(self, place: object) -> None:
        if place != self._place:
            self._place = place
            self._keys.clear()

    def press(self, key: int) -> None:
        self._keys.add(key)

    def release(self, key: int) -> bool:
        """Whether `key`'s press still counts; it is over either way."""
        counts = key in self._keys
        self._keys.discard(key)
        return counts

    def forget(self) -> None:
        self._keys.clear()


class ActionMenu(MenuController):
    """Keyboard and mouse focus over `buttons`. `linear` ignores the positions:
    up and left are the previous button, down and right the next one (a
    question's Yes and No)."""

    linear = False

    def handle_event(self, event, mouse_position) -> None:
        if event.type == pygame.KEYUP:
            action = action_of(event)
            if action in DIRECTIONS:
                self._move(action)
        else:
            super().handle_event(event, mouse_position)

    def focus(self, index: int = 0) -> None:
        """Puts the focus on button `index`, silently."""
        for i, button in enumerate(self.buttons):
            button.focused = i == index

    def focused_index(self) -> int | None:
        return next((i for i, b in enumerate(self.buttons) if b.focused), None)

    def _target(self, here: int, direction: str) -> int | None:
        if self.linear:
            there = here + (-1 if direction in (UP, LEFT) else 1)
            return there if 0 <= there < len(self.buttons) else None
        # Every button of the game's menus has one (the engine's Focusable doesn't).
        rects = [cast(Any, button).rect for button in self.buttons]
        rect = nearest(rects, rects[here], direction)
        return (
            None if rect is None else next(i for i, r in enumerate(rects) if r is rect)
        )

    def _move(self, direction: str) -> None:
        here = self.focused_index()
        if here is None:
            return
        there = self._target(here, direction)
        if there is None:
            return
        if self.audio is not None:
            up = direction in (UP, LEFT)
            path = self.switch_up_path if up else self.switch_down_path
            if path is not None:
                self.audio.play_sfx(path)
        self.focus(there)
        for button in self.buttons:
            if not button.focused:
                button.clear_hover()
