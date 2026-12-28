"""The save slots' storage (#22): app.save_slots and the active slot."""

import json
import os
from datetime import datetime

import pygame
import pytest

import app.save_slots
from app.game import Game
from app.save_slots import SLOT_COUNT, SaveSlots, SlotState, SlotSummary
from pygamine import SaveStore

NOON = datetime(2027, 1, 2, 12, 30, 0)
RUN = {"game_state": {"level": 7}, "towers": [], "enemies": []}
BROKEN_FILES = {
    "truncated": b'{"game_state": {"level": 3',
    "empty_file": b"",
    "not_utf8": b"\xff\xfe\x00garbage",
    "a_list": b"[1, 2]",
    "no_run": b"{}",
    "state_not_an_object": b'{"game_state": 5}',
    "too_deep": b"[" * 100_000,
}


@pytest.fixture
def slots() -> SaveSlots:
    return SaveSlots(SaveStore)  # saves_in_tmp: a temporary folder


@pytest.fixture
def game(monkeypatch, fake_ticks) -> Game:
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (400, 300))
    monkeypatch.setattr(app.save_slots, "now", lambda: NOON)
    return Game()


def write(slots: SaveSlots, slot: int, raw: bytes) -> None:
    path = slots.store(slot).path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)


def test_slot_one_is_the_single_save_of_before(slots):
    assert [slots.store(n).path.name for n in range(1, SLOT_COUNT + 1)] == [
        "save.json",
        "save_2.json",
        "save_3.json",
    ]
    assert slots.active_store.path.name == "save.json"


@pytest.mark.parametrize("slot", [0, SLOT_COUNT + 1])
def test_there_is_no_slot_out_of_range(slots, slot):
    with pytest.raises(ValueError):
        slots.store(slot)


def test_an_existing_save_shows_in_slot_one_and_is_not_rewritten(slots):
    raw = json.dumps(RUN, indent=2).encode()
    write(slots, 1, raw)
    path = slots.store(1).path
    os.utime(path, (NOON.timestamp(), NOON.timestamp()))
    assert slots.summaries() == [
        SlotSummary(1, SlotState.USED, 7, NOON),  # the file's own date
        SlotSummary(2, SlotState.EMPTY),
        SlotSummary(3, SlotState.EMPTY),
    ]
    assert path.read_bytes() == raw
    assert list(path.parent.iterdir()) == [path]


def test_the_saved_time_wins_over_the_file_date(slots):
    slots.store(2).save({**RUN, "saved_at": "2026-05-06T07:08:09"})
    assert slots.summary(2).saved_at == datetime(2026, 5, 6, 7, 8, 9)


@pytest.mark.parametrize("value", ["yesterday", 12, None])
def test_an_unreadable_time_falls_back_to_the_file_date(slots, value):
    slots.store(1).save({**RUN, "saved_at": value})
    os.utime(slots.store(1).path, (NOON.timestamp(), NOON.timestamp()))
    assert slots.summary(1) == SlotSummary(1, SlotState.USED, 7, NOON)


@pytest.mark.parametrize("state", [{}, {"level": "7"}, {"level": True}])
def test_a_run_without_a_wave_is_used_with_none(slots, state):
    slots.store(1).save({"game_state": state})
    summary = slots.summary(1)
    assert (summary.state, summary.wave) == (SlotState.USED, None)


@pytest.mark.parametrize("raw", BROKEN_FILES.values(), ids=BROKEN_FILES)
def test_a_broken_slot_is_left_alone_and_the_others_work(slots, raw):
    slots.store(1).save(RUN)
    write(slots, 2, raw)
    assert [s.state for s in slots.summaries()] == [
        SlotState.USED,
        SlotState.BROKEN,
        SlotState.EMPTY,
    ]
    with pytest.raises(ValueError):
        slots.select(2)
    assert slots.active == 1
    assert slots.store(2).path.read_bytes() == raw
    slots.delete(2)  # only an explicit delete removes it
    assert slots.summary(2).state is SlotState.EMPTY
    assert slots.summary(1).state is SlotState.USED


def test_a_folder_where_a_slot_file_should_be_is_broken(slots):
    slots.store(3).path.mkdir(parents=True)
    assert slots.summary(3).state is SlotState.BROKEN


def test_deleting_a_slot_keeps_the_others(slots):
    for slot in (1, 2, 3):
        slots.store(slot).save(RUN)
    slots.delete(2)
    slots.delete(2)  # nothing there: no error
    assert [s.state for s in slots.summaries()] == [
        SlotState.USED,
        SlotState.EMPTY,
        SlotState.USED,
    ]


def test_the_slots_work_in_the_browser_under_the_old_key(browser):
    slots = SaveSlots(SaveStore)
    storage = browser.localStorage
    slots.store(1).save(RUN)
    slots.store(2).save({**RUN, "saved_at": "2026-05-06T07:08:09"})
    assert len(storage.items) == 2
    assert slots.summaries() == [
        SlotSummary(1, SlotState.USED, 7, None),  # no file, so no date
        SlotSummary(2, SlotState.USED, 7, datetime(2026, 5, 6, 7, 8, 9)),
        SlotSummary(3, SlotState.EMPTY),
    ]
    key = next(k for k in storage.items if k.endswith("/save.json"))
    storage.items[key] = "{"
    assert slots.summary(1).state is SlotState.BROKEN
    slots.delete(1)
    assert slots.summary(1).state is SlotState.EMPTY
    assert slots.summary(2).state is SlotState.USED


def test_a_run_is_saved_to_and_loaded_from_its_slot(game):
    game._start_new_game()
    game.game_state.money = 111
    game._save_game()
    first = game.save_store.path.read_bytes()

    game.select_save_slot(2)
    game._start_new_game()
    game.game_state.money = 222
    game._save_game()
    assert game.save_store.path.name == "save_2.json"
    assert game.save_slots.summary(2) == SlotSummary(2, SlotState.USED, 1, NOON)
    assert game.save_slots.store(1).path.read_bytes() == first

    game.select_save_slot(1)
    game._load_game()
    assert game.game_state.money == 111


@pytest.mark.parametrize("lost", [1, 2, 3])
def test_losing_a_run_deletes_only_its_own_slot(game, lost):
    game._start_new_game()
    for slot in (1, 2, 3):
        game.select_save_slot(slot)
        game._save_game()
    game.select_save_slot(lost)
    game._load_game()
    game.game_state.lives = 1
    enemy = type("Escaped", (), {"damage": 5, "rect": None})()
    game._on_enemy_escaped(enemy)
    assert game.game_state.lives == 0
    assert [s.state is SlotState.EMPTY for s in game.save_slots.summaries()] == [
        slot == lost for slot in (1, 2, 3)
    ]
