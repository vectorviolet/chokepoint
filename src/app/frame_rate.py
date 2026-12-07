"""The Frame rate setting's list: which entries exist, and which one a saved
choice means.

A *choice* is what the settings file holds and the Game keeps: `SCREEN` (follow
the monitor), `NO_LIMIT`, or a frame cap as a number. The entries are what the
`< >` row cycles through: `FRAME_RATES`, the screen's refresh rate if it is not
among them (75 Hz, say), then "No limit". The entry equal to the refresh rate
is the screen entry (its label carries the "(SCREEN)" mark). A number can
never name two entries: one equal to the refresh rate *is* the screen entry,
so a saved 144 means "follow the screen" on a 144 Hz monitor and a plain 144
cap on any other.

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

    def is_valid(self, value: object) -> TypeGuard[FrameRate]:
        """Whether `value`, read from a settings file, names an entry."""
        if value in (SCREEN, NO_LIMIT):
            return True
        # bool is an int, but True is not a frame cap.
        return (
            isinstance(value, int)
            and not isinstance(value, bool)
            and (value in FRAME_RATES or value == self.refresh_rate)
        )

    def index(self, choice: FrameRate) -> int:
        """The position of the one entry `choice` means."""
        assert self.is_valid(choice), choice
        if choice == SCREEN:
            choice = self.refresh_rate or self.fallback
        for position, entry in enumerate(self.entries):
            if choice in (entry.choice, entry.cap):
                return position
        raise AssertionError(f"no entry for {choice!r}")  # is_valid() vouched for it

    def entry(self, choice: FrameRate) -> FrameRateEntry:
        return self.entries[self.index(choice)]

    def normalize(self, choice: FrameRate) -> FrameRate:
        """`choice` as its entry saves it: a number equal to the refresh rate
        becomes SCREEN, so it keeps following the monitor."""
        return self.entry(choice).choice if choice != SCREEN else SCREEN

    def step(self, choice: FrameRate, step: int) -> FrameRate:
        """The choice `step` entries after the one `choice` means, wrapping."""
        entries = self.entries
        return entries[(self.index(choice) + step) % len(entries)].choice
