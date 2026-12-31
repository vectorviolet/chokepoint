"""Which missiles lie on a launcher (#305): they are launched in turn, and each
slot stays empty for a while after its launch. On the tower's game time.

It decides only which slot is next and what the launcher looks like, never when it
fires. It isn't saved: a loaded launcher starts full, as a new one does."""

from __future__ import annotations

# The next missile appears in a slot after this share of the slot's own reload:
# the time between two launches from it.
EMPTY_SHARE = 0.7


class MissileRack:
    def __init__(self, slots: int) -> None:
        self._next_slot = 0
        self._filled_at: list[float | None] = [None] * slots  # None: loaded
        # When the next empty slot is filled; None: all are loaded.
        self.next_fill: float | None = None

    @property
    def loaded(self) -> tuple[bool, ...]:
        return tuple(at is None for at in self._filled_at)

    def launch(self, now: float, interval_ms: float) -> int:
        """Empties the slot whose turn it is and returns it. `interval_ms`: the
        time between two launches of the tower."""
        slot = self._next_slot
        slots = len(self._filled_at)
        self._next_slot = (slot + 1) % slots
        self._filled_at[slot] = now + EMPTY_SHARE * interval_ms * slots
        self._note_next_fill()
        return slot

    def fill(self, now: float) -> None:
        """Puts a missile in every slot whose time has come."""
        self._filled_at = [
            None if at is None or at <= now else at for at in self._filled_at
        ]
        self._note_next_fill()

    def _note_next_fill(self) -> None:
        self.next_fill = min(
            (at for at in self._filled_at if at is not None), default=None
        )
