"""The Play page's save slots (#22): what a card, a bin and the delete question
do with the mouse and the keyboard, and that no action on one slot touches
another's file."""

import json
from datetime import datetime, timezone
from functools import partial

import pygame
import pytest

import app.game
import app.save_slots
from app import ui_steps
from app.game import Game
from app.save_slots import MAX_SHOWN_WAVE, SLOTS
from pygamine import SaveStore
from pygamine.util.localization import localization, tr

NOW = datetime(2027, 1, 2, 12, 0, 0)
UP, DOWN, LEFT, RIGHT = pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT
ENTER, ESC = pygame.K_RETURN, pygame.K_ESCAPE


@pytest.fixture(params=["desktop", "web"])
def game(request, monkeypatch, tmp_path, fake_ticks):
    if request.param == "web":
        request.getfixturevalue("browser")
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (0, 0))
    monkeypatch.setattr(app.save_slots, "now", lambda: NOW)
    g = Game()
    g.web = request.param == "web"
    return g


def send(game, *events):
    pygame.event.clear()
    for event in events:
        pygame.event.post(event)
    game._handle_events()
    game.update()


def kd(key):
    return pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0)


def ku(key):
    return pygame.event.Event(pygame.KEYUP, key=key, mod=0, scancode=0)


def tap(game, *keys):
    for key in keys:
        send(game, kd(key))
        send(game, ku(key))


def motion(game, position):
    game.mouse.position = position
    send(game, pygame.event.Event(pygame.MOUSEMOTION, pos=position, buttons=(0,) * 3))


def button(game, kind, position):
    game.mouse.position = position
    send(game, pygame.event.Event(kind, button=1, pos=position))


def click(game, name):
    """A click in the middle of the page's object `name`."""
    position = page(game)[name].rect.center
    motion(game, position)
    button(game, pygame.MOUSEBUTTONDOWN, position)
    button(game, pygame.MOUSEBUTTONUP, position)


def page(game):
    return game.panel_manager["play_menu"]


def put(game, slot, wave=5, day=1):
    """A saved run in `slot`, as the game writes one."""
    game.select_save_slot(slot)
    game._start_new_game()
    game.game_state.level = wave
    game._save_game()
    game.game_state.is_started = False
    data = game.save_store.load()
    data["saved_at"] = f"2026-12-{day:02d}T10:00:00"
    game.save_store.save(data)
    game.panel_manager.current_panel = "main_menu"
    game.update()


def break_slot(game, slot):
    store = game.save_slots.store(slot)
    if game.web:
        store._web.setItem(store._web_key, "{")
    else:
        store.path.parent.mkdir(parents=True, exist_ok=True)
        store.path.write_bytes(b"{")


def raw(game, slot):
    """The slot's stored text, None if there is nothing."""
    store = game.save_slots.store(slot)
    if game.web:
        return store._web.getItem(store._web_key)
    return store.path.read_bytes() if store.path.exists() else None


def files(game):
    return {slot: raw(game, slot) for slot in SLOTS}


def open_page(game):
    click_play = game.panel_manager["main_menu"]["play"].rect.center
    motion(game, click_play)
    button(game, pygame.MOUSEBUTTONDOWN, click_play)
    button(game, pygame.MOUSEBUTTONUP, click_play)
    motion(game, (2, 300))


def lit(game):
    """The names of the page's and the question's lit buttons."""
    return [
        name
        for name, obj in page(game).items()
        if getattr(obj, "active", False) and getattr(obj, "highlighted", False)
    ]


def focused(game):
    menu = game.play_page.menu
    index = menu.focused_index()
    assert index is not None
    return next(n for n, o in page(game).items() if o is menu.buttons[index])


def in_slot(game, slot):
    return game.panel_manager.current_panel == "game" and (
        game.save_store is game.save_slots.store(slot)
    )


# ── PLAY on the main menu ────────────────────────────────────────────────────


def test_play_with_every_slot_empty_starts_a_run_in_slot_one_at_once(game):
    open_page(game)
    assert in_slot(game, 1)
    assert game.game_state.level == 1


@pytest.mark.parametrize("slot", SLOTS)
def test_play_with_a_run_in_any_slot_opens_the_page(game, slot):
    put(game, slot)
    open_page(game)
    assert game.panel_manager.current_panel == "play_menu"


def test_play_with_only_a_broken_save_opens_the_page_and_keeps_the_file(game):
    break_slot(game, 1)
    before = files(game)
    open_page(game)
    assert game.panel_manager.current_panel == "play_menu"
    click(game, "slot1_card")
    tap(game, ENTER)  # the focus is on the bin: the question, not a run
    tap(game, ESC)
    assert game.panel_manager.current_panel == "play_menu"
    assert files(game) == before


# ── the cards ────────────────────────────────────────────────────────────────


def test_each_card_shows_its_slot(game):
    put(game, 1, wave=12, day=28)
    break_slot(game, 2)
    open_page(game)
    objects = page(game)
    shown = {
        n: [
            part
            for part in ("round", "date", "new", "mark", "unreadable")
            if objects[f"slot{n}_{part}_text"].active
        ]
        for n in SLOTS
    }
    assert shown == {1: ["round", "date"], 2: ["mark", "unreadable"], 3: ["new"]}
    assert objects["slot1_round_text"].text == "ROUND 12"
    assert objects["slot1_date_text"].text == "12/28/2026"
    assert [objects[f"slot{n}_delete"].active for n in SLOTS] == [True, True, False]
    assert not objects["slots_full_text"].active


def test_the_texts_follow_the_language(game):
    put(game, 1, wave=12, day=28)
    open_page(game)
    click(game, "slot1_delete")
    game.set_language("tr")
    assert page(game)["slot1_round_text"].text == "TUR 12"
    assert page(game)["slot1_date_text"].text == "28.12.2026"
    assert page(game)["delete_info_text"].text == "TUR 12  ·  28.12.2026"
    assert page(game)["delete_title_text"].text == tr("play.delete_title")


@pytest.mark.parametrize("slot", SLOTS)
def test_a_used_card_continues_its_run_and_leaves_the_others(game, slot):
    for n in SLOTS:
        put(game, n, wave=10 + n)
    before = files(game)
    open_page(game)
    click(game, f"slot{slot}_card")
    assert in_slot(game, slot)
    assert game.game_state.level == 10 + slot
    game.game_state.money += 1
    game._leave_run_for_main_menu(save=True)
    after = files(game)
    assert after[slot] != before[slot]
    assert {n: after[n] for n in SLOTS if n != slot} == {
        n: before[n] for n in SLOTS if n != slot
    }


@pytest.mark.parametrize("slot", SLOTS)
def test_an_empty_card_starts_a_run_in_its_slot(game, slot):
    others = [n for n in SLOTS if n != slot]
    for n in others:
        put(game, n)
    before = files(game)
    open_page(game)
    click(game, f"slot{slot}_card")
    assert in_slot(game, slot)
    assert game.game_state.level == 1
    game._leave_run_for_main_menu(save=True)
    assert raw(game, slot) is not None
    assert {n: raw(game, n) for n in others} == {n: before[n] for n in others}


def test_a_broken_card_does_nothing(game):
    put(game, 1)
    break_slot(game, 2)
    before = files(game)
    open_page(game)
    click(game, "slot2_card")
    assert game.panel_manager.current_panel == "play_menu"
    assert lit(game) == ["slot1_card"]
    assert files(game) == before


def test_with_every_slot_used_the_hint_shows_and_nothing_starts_anew(game):
    for n in SLOTS:
        put(game, n)
    open_page(game)
    assert page(game)["slots_full_text"].active
    assert not any(page(game)[f"slot{n}_new_text"].active for n in SLOTS)


@pytest.mark.parametrize(
    ("days", "expected"), [((3, 9, 5), 2), ((9, 3, 5), 1), ((3, 5, 9), 3)]
)
def test_the_focus_starts_on_the_run_saved_last(game, days, expected):
    for n, day in zip(SLOTS, days):
        put(game, n, day=day)
    open_page(game)
    assert focused(game) == f"slot{expected}_card"
    assert lit(game) == [f"slot{expected}_card"]


# ── delete ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("slot", SLOTS)
def test_deleting_asks_and_deletes_only_that_slot(game, slot):
    for n in SLOTS:
        put(game, n)
    before = files(game)
    open_page(game)
    click(game, f"slot{slot}_delete")
    assert page(game)["delete_title_text"].active
    assert focused(game) == "delete_cancel"
    assert files(game) == before  # only asked
    click(game, "delete_confirm")
    assert raw(game, slot) is None
    assert {n: raw(game, n) for n in SLOTS if n != slot} == {
        n: before[n] for n in SLOTS if n != slot
    }
    assert game.panel_manager.current_panel == "play_menu"
    assert not page(game)["delete_title_text"].active
    assert page(game)[f"slot{slot}_new_text"].active
    assert focused(game) == f"slot{slot}_card"


@pytest.mark.parametrize("how", ["click", "enter", "esc", "close"])
def test_the_question_can_be_cancelled(game, how):
    put(game, 1)
    before = files(game)
    open_page(game)
    click(game, "slot1_delete")
    if how == "click":
        click(game, "delete_cancel")
    elif how == "enter":
        tap(game, ENTER)
    elif how == "esc":
        tap(game, ESC)
    else:
        game.on_exit_request()
        game.update()
    assert game.panel_manager.current_panel == "play_menu"
    assert game.play_page.open_popup is None
    assert files(game) == before
    assert focused(game) == "slot1_delete"


def test_a_broken_slot_can_only_be_deleted(game):
    put(game, 1)
    break_slot(game, 2)
    before = files(game)
    open_page(game)
    click(game, "slot2_delete")
    assert page(game)["delete_info_text"].text == "UNREADABLE SAVE"
    click(game, "delete_confirm")
    assert raw(game, 2) is None
    assert raw(game, 1) == before[1]


def test_nothing_behind_the_question_lights_or_acts(game):
    for n in SLOTS:
        put(game, n)
    before = files(game)
    paused = game.audio.is_music_paused
    open_page(game)
    click(game, "slot1_delete")
    for name in ("slot2_card", "slot3_delete", "back", "music_toggle_button"):
        click(game, name)
        assert game.play_page.open_popup is not None, name
        assert not page(game)[name].highlighted, name
    assert game.panel_manager.current_panel == "play_menu"
    assert game.audio.is_music_paused == paused
    assert files(game) == before


def test_the_question_survives_a_rebuild(game):
    put(game, 2)
    open_page(game)
    click(game, "slot2_delete")
    tap(game, RIGHT)
    game._set_ui_scale(110)
    game.update()
    assert game.play_page.open_popup is not None
    assert focused(game) == "delete_confirm"
    motion(game, page(game)["slot1_card"].rect.center)
    assert "slot1_card" not in lit(game)
    tap(game, ENTER)
    assert raw(game, 2) is None


# ── keyboard ─────────────────────────────────────────────────────────────────


def test_the_keyboard_walks_the_cards_bins_back_and_music(game):
    put(game, 1, day=9)
    put(game, 3)
    open_page(game)
    walk = [
        (RIGHT, "slot2_card"),
        (UP, "music_toggle_button"),  # an empty card has no bin
        (RIGHT, "slot1_card"),
        (UP, "slot1_delete"),
        (RIGHT, "slot2_card"),
        (RIGHT, "slot3_card"),
        (RIGHT, "slot3_card"),  # the end of the row
        (UP, "slot3_delete"),
        (LEFT, "slot2_card"),
        (DOWN, "back"),
        (UP, "slot2_card"),
        (LEFT, "slot1_card"),
        (LEFT, "music_toggle_button"),
        (DOWN, "slot1_card"),
        (UP, "slot1_delete"),
        (DOWN, "slot1_card"),
    ]
    for key, expected in walk:
        tap(game, key)
        assert focused(game) == expected, (pygame.key.name(key), expected)
        assert lit(game) == [expected]


def test_the_keyboard_goes_to_a_broken_slots_bin(game):
    put(game, 1)
    break_slot(game, 2)
    open_page(game)
    tap(game, RIGHT)
    assert focused(game) == "slot2_delete"
    tap(game, DOWN)
    assert focused(game) == "back"
    tap(game, UP)
    assert focused(game) == "slot2_delete"
    tap(game, RIGHT)
    assert focused(game) == "slot3_card"


def test_the_keyboard_deletes_and_starts(game):
    put(game, 1)
    open_page(game)
    tap(game, UP, ENTER)
    assert game.play_page.open_popup is not None
    tap(game, RIGHT, ENTER)
    assert raw(game, 1) is None
    tap(game, ENTER)  # the empty card the focus is now on
    assert in_slot(game, 1)


# ── one control lit, and a press acts where it began ─────────────────────────


def test_over_a_bin_only_the_bin_is_lit(game):
    put(game, 1)
    open_page(game)
    motion(game, page(game)["slot1_delete"].rect.center)
    assert lit(game) == ["slot1_delete"]
    motion(game, page(game)["slot1_card"].rect.center)
    assert lit(game) == ["slot1_card"]
    tap(game, RIGHT)  # the mouse still rests on the first card
    assert lit(game) == ["slot2_card"]


def test_a_key_pressed_on_the_main_menu_does_not_act_on_the_page(game):
    put(game, 1)
    send(game, kd(ENTER))
    game.play_page.open()
    send(game, ku(ENTER))
    assert game.panel_manager.current_panel == "play_menu"


def test_two_quick_presses_do_not_answer_the_question(game):
    put(game, 1)
    open_page(game)
    tap(game, UP)
    send(game, kd(ENTER))
    send(game, kd(pygame.K_SPACE))
    send(game, ku(ENTER))  # asks
    send(game, ku(pygame.K_SPACE))  # began on the page: does nothing
    assert game.play_page.open_popup is not None


def test_a_mouse_press_left_by_esc_does_not_count_later(game):
    put(game, 1)
    open_page(game)
    card = page(game)["slot1_card"].rect.center
    button(game, pygame.MOUSEBUTTONDOWN, card)
    tap(game, ESC)
    game.play_page.open()
    button(game, pygame.MOUSEBUTTONUP, card)
    assert game.panel_manager.current_panel == "play_menu"


def test_the_hand_shows_only_over_what_acts(game):
    break_slot(game, 2)
    open_page(game)
    over = {}
    for name in ("slot1_card", "slot2_card", "slot2_delete", "back"):
        motion(game, page(game)[name].rect.center)
        over[name] = game.mouse.cursor_state
    assert over["slot2_card"] != over["slot1_card"]
    assert over["slot1_card"] == over["slot2_delete"] == over["back"]


# ── a run that ends ──────────────────────────────────────────────────────────


def lose(game):
    game.game_state.lives = 1
    enemy = type("Escaped", (), {"damage": 5, "rect": None})()
    game._on_enemy_escaped(enemy)


@pytest.mark.parametrize("slot", SLOTS)
def test_play_again_after_a_lost_run_keeps_to_its_slot(game, slot):
    for n in SLOTS:
        put(game, n)
    before = files(game)
    open_page(game)
    click(game, f"slot{slot}_card")
    lose(game)
    assert raw(game, slot) is None
    tap(game, ENTER)  # Play again
    assert in_slot(game, slot)
    game._leave_run_for_main_menu(save=True)
    others = [n for n in SLOTS if n != slot]
    assert raw(game, slot) is not None
    assert {n: raw(game, n) for n in others} == {n: before[n] for n in others}


@pytest.mark.parametrize("answer", ["victory_play_again", "victory_continue"])
def test_the_victory_popup_keeps_to_the_runs_slot(game, answer):
    for n in SLOTS:
        put(game, n)
    before = files(game)
    open_page(game)
    click(game, "slot2_card")
    game._trigger_victory()
    game.update()
    if answer == "victory_play_again":
        tap(game, DOWN)
    tap(game, ENTER)
    assert in_slot(game, 2)
    game._leave_run_for_main_menu(save=True)
    assert {n: raw(game, n) for n in (1, 3)} == {n: before[n] for n in (1, 3)}


# ── layout ───────────────────────────────────────────────────────────────────


def resize(game, size):
    game.window = pygame.Surface(size)
    game.set_size(size)
    game.on_canvas_resized(size)


@pytest.mark.parametrize("size", [(1920, 1080), (1280, 720)])
@pytest.mark.parametrize("language", ["en", "tr"])
def test_the_page_fits_at_every_ui_scale(game, language, size):
    if game.web:
        pytest.skip("the layout is the same in the browser")
    put(game, 1, wave=999, day=28)
    put(game, 2, wave=888, day=30)
    break_slot(game, 3)
    resize(game, size)
    game.set_language(language)
    assert localization.language == language
    game.play_page.open()
    window = pygame.Rect((0, 0), size)
    for step in ui_steps.STEPS:
        game._set_ui_scale(step)
        game.update()
        objects = page(game)
        cards = [objects[f"slot{n}_card"].rect for n in SLOTS]
        assert all(window.contains(c) for c in cards), step
        assert not cards[0].colliderect(cards[1]) and not cards[1].colliderect(cards[2])
        for n in SLOTS:
            card, bin_button = cards[n - 1], objects[f"slot{n}_delete"].rect
            assert card.contains(bin_button), step
            for part in ("round", "date", "new", "mark", "unreadable"):
                text = objects[f"slot{n}_{part}_text"]
                if part == "new" and n != 1:
                    continue
                assert card.contains(text.rect), (step, n, part, text.text)
                if text.active:
                    assert not text.rect.colliderect(bin_button), (step, n, part)
        back = objects["back"].rect
        hint = objects["slots_full_text"].rect
        assert window.contains(back) and window.contains(hint), step
        assert not back.colliderect(hint), step
        assert all(not c.colliderect(back) and not c.colliderect(hint) for c in cards)

        click(game, "slot1_delete")
        popup = objects["delete_popup_bg"].rect
        assert window.contains(popup), step
        for name in (
            "delete_title_text",
            "delete_info_text",
            "delete_warning_text",
            "delete_cancel",
            "delete_confirm",
        ):
            assert popup.contains(objects[name].rect), (step, name)
        cancel, confirm = objects["delete_cancel"], objects["delete_confirm"]
        assert not cancel.rect.colliderect(confirm.rect), step
        assert cancel.rect.contains(objects["delete_cancel_text"].rect), step
        assert confirm.rect.contains(objects["delete_confirm_text"].rect), step
        game.draw()
        tap(game, ESC)
    game.draw()


# ── odd files ────────────────────────────────────────────────────────────────


def write(game, slot, text):
    """Puts `text` in the slot's file as it is."""
    store = game.save_slots.store(slot)
    if game.web:
        store._web.setItem(store._web_key, text)
    else:
        store.path.parent.mkdir(parents=True, exist_ok=True)
        store.path.write_text(text, encoding="utf-8")


ODD_TIMES = [
    "2026-12-28T10:00:00+00:00",
    "2026-12-28T10:00:00Z",
    "2026-12-28T10:00:00-11:30",
    "0001-01-01T00:00:00",
    "0001-01-01T00:00:00+14:00",
    "9999-12-31T23:59:59",
    "9999-12-31T23:59:59-14:00",
    "1960-01-01T00:00:00Z",
]


@pytest.mark.parametrize("other", [None, "2026-12-01T10:00:00", "2026-12-01T10:00Z"])
@pytest.mark.parametrize("value", ODD_TIMES)
def test_an_odd_time_never_stops_the_page(game, value, other):
    write(game, 1, json.dumps({"game_state": {"level": 3}, "saved_at": value}))
    if other is not None:
        write(game, 2, json.dumps({"game_state": {"level": 4}, "saved_at": other}))
    game.play_page.open()
    game.update()
    game.draw()
    assert game.panel_manager.current_panel == "play_menu"
    for summary in game.play_page.summaries:
        assert summary.saved_at is None or summary.saved_at.tzinfo is None
    assert page(game)["slot1_round_text"].text == "ROUND 3"


@pytest.mark.parametrize("value", ["2026-12-28T10:00:00+00:00", "2026-12-28T10:00Z"])
def test_a_time_with_an_offset_is_shown_as_local_time(game, value):
    write(game, 1, json.dumps({"game_state": {"level": 3}, "saved_at": value}))
    local = datetime(2026, 12, 28, 10, tzinfo=timezone.utc).astimezone()
    assert game.save_slots.summary(1).saved_at == local.replace(tzinfo=None)


@pytest.mark.parametrize(
    "level",
    ["-4", "0", "1000", "1" + "0" * 4000, "1" + "0" * 5000, "2.5", "1e999",
     "true", "null", '"12"', "[12]", "{}"],
    ids=lambda v: v if len(v) < 20 else f"{len(v)} digits",
)  # fmt: skip
def test_an_odd_level_never_stops_the_page(game, level):
    write(game, 1, '{"game_state": {"level": %s}}' % level)
    game.play_page.open()
    game.update()
    game.draw()
    assert game.panel_manager.current_panel == "play_menu"
    assert not page(game)["slot1_round_text"].active
    assert page(game)["slot1_delete"].active


@pytest.mark.parametrize(
    "text",
    ["null", "[]", "[1, 2]", "12", '"run"', "{}", '{"game_state": null}',
     '{"game_state": []}', "[" * 100000, ""],
    ids=lambda v: v[:30],
)  # fmt: skip
def test_an_odd_file_shows_as_unreadable(game, text):
    write(game, 2, text)
    game.play_page.open()
    game.update()
    game.draw()
    assert page(game)["slot2_unreadable_text"].active


def test_the_longest_shown_round_fits_its_card(game):
    write(game, 1, json.dumps({"game_state": {"level": MAX_SHOWN_WAVE}}))
    for language in ("en", "tr"):
        game.set_language(language)
        game.play_page.open()
        game.update()
        card = page(game)["slot1_card"].rect
        assert card.contains(page(game)["slot1_round_text"].rect), language
