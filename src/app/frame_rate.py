"""The Frame rate setting's list: which entries exist, and which one a saved
choice means.

A *choice* is what the settings file holds and the Game keeps: `SCREEN` (follow
the monitor), `NO_LIMIT`, or a frame cap as a number. The entries are what the
`< >` row cycles through: `FRAME_RATES`, the screen's refresh rate if it is not
among them (75 Hz, say), then "No limit". The entry equal to the refresh rate
is the screen entry (its label carries the "(SCREEN)" mark).

The stored choice is never rewritten by a lookup; it only changes when the
player picks an entry (`FrameRateEntry.choice`: SCREEN for the screen entry, the
number for any other). A lookup maps it for this screen: a number equal to the
refresh rate shows and acts as the screen entry (never a second entry), so a 60
picked on a 144 Hz monitor reads "60 (SCREEN)" on a 60 Hz one and is a plain 60
again back on the 144 Hz one. A number with no entry on this screen (a 75 picked
on a 75 Hz monitor, now on a 60 Hz one) acts as the default until the player
changes it.

It is a plain frame cap everywhere: the game never asks for VSync (pygamine's
`set_vsync()` is a stub, see ADR 0013 there).
"""

from dataclasses import dataclass
from typing import TypeGuard

SCREEN = "screen"  # the entry equal to the screen's refresh rate
NO_LIMIT = "no limit"
DEFAULT = SCREEN

# The fixed entries, in order, before "No limit". The screen's refresh rate is
# added to these when it isn't one of them.
FRAME_RATES = (30, 60, 90, 120, 144, 165, 240)

FrameRate = int | str  # SCREEN, NO_LIMIT or a frame cap in frames per second


def is_valid(value: object) -> TypeGuard[FrameRate]:
    """Whether `value`, read from a settings file, is a choice: SCREEN, NO_LIMIT
    or a positive whole number (which may have no entry on this screen). Anything
    else (None, a bool, 0, a float, other text) is invalid and loads the default."""
    if value in (SCREEN, NO_LIMIT):
        return True
    # bool is an int, but True is not a frame cap.
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


@dataclass(frozen=True)
class FrameRateEntry:
    choice: FrameRate  # what is saved when this entry is picked
    cap: int | None  # the frame cap to apply; None: no limit
    is_screen: bool  # carries the "(SCREEN)" mark


class FrameRateOptions:
    """The entries for one refresh rate. `fallback` is the cap of the screen
    entry when the refresh rate is unknown (None): a plain entry, no mark. It
    must be one of FRAME_RATES."""

    def __init__(self, refresh_rate: int | None, fallback: int) -> None:
        assert fallback in FRAME_RATES, fallback
        self.refresh_rate = refresh_rate
        self.fallback = fallback
        caps = sorted({*FRAME_RATES, *([refresh_rate] if refresh_rate else [])})
        entries = [
            FrameRateEntry(
                SCREEN if cap == refresh_rate else cap, cap, cap == refresh_rate
            )
            for cap in caps
        ]
        self.entries: tuple[FrameRateEntry, ...] = (
            *entries,
            FrameRateEntry(NO_LIMIT, None, False),
        )

    def has_entry(self, choice: FrameRate) -> bool:
        """Whether `choice` names an entry on this screen (a number may not)."""
        assert is_valid(choice), choice
        return choice in (SCREEN, NO_LIMIT) or any(
            entry.cap == choice for entry in self.entries
        )

    def index(self, choice: FrameRate) -> int:
        """The position of the one entry `choice` means here: the screen entry
        for SCREEN and for a number with no entry on this screen."""
        assert is_valid(choice), choice
        if choice == NO_LIMIT:
            return len(self.entries) - 1
        wanted = choice if self.has_entry(choice) and choice != SCREEN else None
        if wanted is None:
            wanted = self.refresh_rate or self.fallback
        return next(
            position
            for position, entry in enumerate(self.entries)
            if entry.cap == wanted
        )

    def entry(self, choice: FrameRate) -> FrameRateEntry:
        return self.entries[self.index(choice)]

    def step(self, choice: FrameRate, step: int) -> FrameRate:
        """The choice `step` entries after the one `choice` means, wrapping."""
        entries = self.entries
        return entries[(self.index(choice) + step) % len(entries)].choice
