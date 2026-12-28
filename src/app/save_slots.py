"""The save slots (#22): one `SaveStore` per slot and what the menu shows of each.

Slot 1 is `save.json`, the one save the game had before slots, so a player's
run is in slot 1 without any file being moved or rewritten, and an older
version of the game still opens it. The other slots are files of their own,
`save_2.json` and `save_3.json`.

A slot's file that can't be read as a run is BROKEN: it is reported, never
selected for a run (so nothing saves over it) and only `delete()` removes it.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from pygamine import SaveStore

logger = logging.getLogger(__name__)

SLOT_COUNT = 3
SLOTS = tuple(range(1, SLOT_COUNT + 1))
# The key a save keeps the time it was written under (local time, ISO 8601).
SAVED_AT_KEY = "saved_at"
# The highest round a card shows: the widest that fits it. Beyond it (or below
# 1) the number is left out; a long enough one couldn't even be drawn.
MAX_SHOWN_WAVE = 999


class SlotState(Enum):
    EMPTY = "empty"
    USED = "used"
    BROKEN = "broken"


@dataclass(frozen=True)
class SlotSummary:
    """What the menu shows of a slot. `wave` and `saved_at` are None where
    the file doesn't say."""

    slot: int
    state: SlotState
    wave: int | None = None
    saved_at: datetime | None = None


def store_name(slot: int) -> str:
    if slot not in SLOTS:
        raise ValueError(f"no save slot {slot}")
    return "save" if slot == 1 else f"save_{slot}"


def now() -> datetime:
    return datetime.now()


def timestamp() -> str:
    """The `saved_at` of a save written now."""
    return now().isoformat(timespec="seconds")


class SaveSlots:
    """The slots' stores and the active one: the slot the run in progress is
    loaded from, saved to and, when lost, deleted from."""

    def __init__(self, make_store: Callable[[str], SaveStore]) -> None:
        self._stores = {slot: make_store(store_name(slot)) for slot in SLOTS}
        self.active = SLOTS[0]

    def store(self, slot: int) -> SaveStore:
        store_name(slot)  # rejects a slot there is no store for
        return self._stores[slot]

    @property
    def active_store(self) -> SaveStore:
        return self._stores[self.active]

    def select(self, slot: int) -> SaveStore:
        """Makes `slot` the active one, for a run to continue or start in it,
        and returns its store. A broken slot is refused: the run would be saved
        over a file that may still be repaired."""
        if self.summary(slot).state is SlotState.BROKEN:
            raise ValueError(f"save slot {slot} is broken; delete it first")
        self.active = slot
        return self.active_store

    def delete(self, slot: int) -> None:
        logger.info("Deleting save slot %d", slot)
        self.store(slot).delete()

    def summaries(self) -> list[SlotSummary]:
        return [self.summary(slot) for slot in SLOTS]

    def summary(self, slot: int) -> SlotSummary:
        """Reads the slot's file. Never writes, and never raises for a file
        that is there but can't be read."""
        store = self.store(slot)
        try:
            if not store.exists():
                return SlotSummary(slot, SlotState.EMPTY)
            data = store.load()
        # load() answers {} for bad JSON; bytes that aren't UTF-8 and absurdly
        # deep nesting get past it.
        except (OSError, ValueError, RecursionError):
            logger.warning("Save slot %d can't be read", slot, exc_info=True)
            return SlotSummary(slot, SlotState.BROKEN)
        state = data.get("game_state")
        if not isinstance(state, dict):
            logger.warning("Save slot %d holds no readable run", slot)
            return SlotSummary(slot, SlotState.BROKEN)
        wave = state.get("level")
        if type(wave) is not int or not 1 <= wave <= MAX_SHOWN_WAVE:
            wave = None
        return SlotSummary(
            slot,
            SlotState.USED,
            wave,
            _saved_at(data, store),
        )


def _saved_at(data: dict, store: SaveStore) -> datetime | None:
    """The save's own time; for one from before saves had it, its file's
    modification time (the browser has no file, so no date). Always naive local
    time: the menu compares the slots' times."""
    try:
        when = datetime.fromisoformat(data[SAVED_AT_KEY])
        if when.tzinfo is not None:  # not written by the game
            when = when.astimezone().replace(tzinfo=None)
        return when
    # OSError, OverflowError: a time at the edge of what can be converted.
    except (KeyError, TypeError, ValueError, OSError, OverflowError):
        pass
    try:
        return datetime.fromtimestamp(store.path.stat().st_mtime)
    except (OSError, ValueError, OverflowError):
        return None
