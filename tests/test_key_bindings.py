"""The game's keyboard actions (`app/key_bindings.py`), the names shown for keys
(`app/key_names.py`) and the rebinder's states (`app/key_rebinder.py`): defaults,
the locked and reserved keys, one Shift, loading a bad settings entry, swapping."""

import pygame
import pytest
from pygamine.util.input_map import KeyBindingError
from pygamine.util.localization import localization

from app.key_bindings import (
    ACTIONS,
    KEY_ROWS,
    TOWER_ROWS,
    MOVE_ACTIONS,
    SAVE_KEY,
    TOWER_ACTIONS,
    KeyBindings,
)
from app.key_names import key_label
from app.key_rebinder import KeyRebinder


def down(key, **extra):
    return pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, **extra)


@pytest.fixture
def bindings():
    return KeyBindings()


# ── the actions and their defaults ───────────────────────────────────────────


def test_the_defaults_are_the_keys_the_game_always_had(bindings):
    assert {name: bindings.key_for(name) for name in (a.name for a in ACTIONS)} == {
        "move_up": pygame.K_w,
        "move_down": pygame.K_s,
        "move_left": pygame.K_a,
        "move_right": pygame.K_d,
        "start_pause": pygame.K_SPACE,
        "keep_placing": pygame.K_LSHIFT,
        "hide_hud": pygame.K_TAB,
        "repair_all": pygame.K_r,
        "tower_1": pygame.K_1,
        "tower_2": pygame.K_2,
        "tower_3": pygame.K_3,
        "tower_4": pygame.K_4,
        "upgrade_planes": pygame.K_u,
        "upgrade_tower": pygame.K_e,
        "sell_tower": pygame.K_x,
        "game_speed": pygame.K_f,
        "pause_after_round": pygame.K_p,
        "pause_menu": pygame.K_ESCAPE,
        "fullscreen": pygame.K_F11,
    }


def test_the_tab_shows_every_action_once_in_its_groups_or_rows():
    shown = [*MOVE_ACTIONS, *TOWER_ACTIONS, *KEY_ROWS, *TOWER_ROWS]
    assert sorted(shown) == sorted(a.name for a in ACTIONS)
    assert KEY_ROWS[-2:] == ("pause_menu", "fullscreen")
    assert [a.name for a in ACTIONS if a.locked] == ["pause_menu", "fullscreen"]


def test_an_entry_saved_before_the_grouped_keys_loads_and_saves_unchanged(bindings):
    """The settings file's format: these names, in this order (1.2.1's)."""
    entry = {
        "move_up": "i",
        "move_down": "k",
        "move_left": "j",
        "move_right": "l",
        "start_pause": "p",
        "keep_placing": "left shift",
        "hide_hud": "tab",
        "repair_all": "r",
        "tower_1": "4",
        "tower_2": "3",
        "tower_3": "2",
        "tower_4": "1",
        "upgrade_planes": "u",
    }
    assert bindings.load(dict(entry)) is True
    # Added since, on their defaults; P is taken here, so that one gets a spare.
    later = {
        "upgrade_tower": "e",
        "sell_tower": "x",
        "game_speed": "f",
        "pause_after_round": "t",
    }
    assert list(bindings.to_dict().items()) == list({**entry, **later}.items())
    assert bindings.display_keys("move_up")[1] == (pygame.K_UP, True)
    assert bindings.display_keys("tower_1")[1] == (pygame.K_KP1, True)


def test_the_fixed_alternates_are_shown_locked_after_the_key(bindings):
    assert bindings.display_keys("move_up") == (
        (pygame.K_w, False),
        (pygame.K_UP, True),
    )
    assert bindings.display_keys("tower_3") == (
        (pygame.K_3, False),
        (pygame.K_KP3, True),
    )
    assert bindings.display_keys("start_pause") == ((pygame.K_SPACE, False),)
    assert bindings.display_keys("fullscreen") == ((pygame.K_F11, True),)
    assert bindings.is_locked("pause_menu") and not bindings.is_locked("hide_hud")


def test_every_key_triggers_exactly_one_action(bindings):
    keys = [
        key
        for action in ACTIONS
        for key in bindings.keys_for(action.name)
        if key != pygame.K_RSHIFT
    ]
    assert len(keys) == len(set(keys))
    for action in ACTIONS:
        for key in bindings.keys_for(action.name):
            owners = [a.name for a in ACTIONS if bindings.is_action(down(key), a.name)]
            assert owners == [action.name], (action.name, pygame.key.name(key))


def test_an_event_that_is_not_a_key_press_is_no_action(bindings):
    up = pygame.event.Event(pygame.KEYUP, key=pygame.K_u, mod=0)
    assert not bindings.is_action(up, "upgrade_planes")
    assert bindings.is_action(down(pygame.K_u), "upgrade_planes")


# ── rebinding ────────────────────────────────────────────────────────────────


def test_a_free_key_is_bound_at_once_and_the_old_one_stops_working(bindings):
    assert bindings.rebind("upgrade_planes", pygame.K_i) is None
    assert bindings.is_action(down(pygame.K_i), "upgrade_planes")
    assert not bindings.is_action(down(pygame.K_u), "upgrade_planes")
    assert bindings.key_for("upgrade_planes") == pygame.K_i


def test_a_key_another_action_uses_changes_nothing_and_names_that_action(bindings):
    assert bindings.rebind("upgrade_planes", pygame.K_SPACE) == "start_pause"
    assert bindings.key_for("upgrade_planes") == pygame.K_u
    assert bindings.key_for("start_pause") == pygame.K_SPACE


def test_swapping_exchanges_the_two_keys(bindings):
    bindings.swap("upgrade_planes", "start_pause")
    assert bindings.key_for("upgrade_planes") == pygame.K_SPACE
    assert bindings.key_for("start_pause") == pygame.K_u


@pytest.mark.parametrize(
    "key",
    [
        pygame.K_ESCAPE,
        pygame.K_F11,
        pygame.K_F1,
        pygame.K_F2,
        pygame.K_UP,
        pygame.K_DOWN,
        pygame.K_LEFT,
        pygame.K_RIGHT,
        pygame.K_KP1,
        pygame.K_KP2,
        pygame.K_KP3,
        pygame.K_KP4,
        pygame.K_LCTRL,
        pygame.K_RCTRL,
        pygame.K_LALT,
        pygame.K_RALT,
        pygame.K_LMETA,
        pygame.K_RMETA,
        pygame.K_MODE,
    ],
)
def test_a_reserved_key_is_refused_and_nothing_changes(bindings, key):
    before = bindings.to_dict()
    with pytest.raises(KeyBindingError):
        bindings.rebind("upgrade_planes", key)
    assert bindings.to_dict() == before


def test_a_locked_row_cannot_be_rebound(bindings):
    with pytest.raises(KeyBindingError):
        bindings.rebind("fullscreen", pygame.K_i)


def test_a_key_with_no_name_is_refused(bindings):
    with pytest.raises(KeyBindingError):
        bindings.rebind("upgrade_planes", 0x7FFFFFF)


def test_reset_restores_every_default(bindings):
    bindings.rebind("upgrade_planes", pygame.K_i)
    bindings.swap("move_up", "move_down")
    bindings.reset()
    assert bindings.key_for("upgrade_planes") == pygame.K_u
    assert bindings.key_for("move_up") == pygame.K_w


def test_a_change_runs_the_callbacks(bindings):
    calls = []
    bindings.on_changed(lambda: calls.append(1))
    bindings.rebind("upgrade_planes", pygame.K_i)
    bindings.reset()
    assert calls == [1, 1]


# ── one Shift ────────────────────────────────────────────────────────────────


def test_both_shift_keys_trigger_the_action_on_shift(bindings):
    for shift in (pygame.K_LSHIFT, pygame.K_RSHIFT):
        assert bindings.is_action(down(shift), "keep_placing")
    assert pygame.K_RSHIFT in bindings.keys_for("keep_placing")


def test_binding_the_right_shift_means_the_one_shift_key(bindings):
    assert bindings.rebind("hide_hud", pygame.K_RSHIFT) == "keep_placing"
    bindings.swap("hide_hud", "keep_placing")
    assert bindings.key_for("hide_hud") == pygame.K_LSHIFT
    assert bindings.to_dict()["hide_hud"] == pygame.key.name(pygame.K_LSHIFT)
    for shift in (pygame.K_LSHIFT, pygame.K_RSHIFT):
        assert bindings.is_action(down(shift), "hide_hud")
        assert not bindings.is_action(down(shift), "keep_placing")


def test_another_action_on_shift_answers_to_both_shift_keys(bindings):
    bindings.swap("keep_placing", "upgrade_planes")
    for shift in (pygame.K_LSHIFT, pygame.K_RSHIFT):
        assert bindings.is_action(down(shift), "upgrade_planes")
        assert not bindings.is_action(down(shift), "keep_placing")
    assert pygame.K_RSHIFT in bindings.keys_for("upgrade_planes")
    assert pygame.K_RSHIFT not in bindings.keys_for("keep_placing")


# ── saving and loading ───────────────────────────────────────────────────────


def test_the_bindings_round_trip_through_the_settings_entry(bindings):
    bindings.rebind("upgrade_planes", pygame.K_i)
    bindings.swap("tower_1", "tower_2")
    saved = bindings.to_dict()
    assert saved["upgrade_planes"] == "i" and saved["tower_1"] == "2"
    other = KeyBindings()
    assert other.load(saved) is True
    assert other.to_dict() == saved


def test_the_saved_entry_has_every_rebindable_action_and_no_locked_one(bindings):
    assert set(bindings.to_dict()) == {a.name for a in ACTIONS if not a.locked}
    assert SAVE_KEY == "key_bindings"


@pytest.mark.parametrize(
    "entry",
    [
        "w a s d",  # not a dict
        ["w"],
        {"upgrade_planes": "no such key"},  # an unknown key name
        {"upgrade_planes": 5},  # not a string
        {"upgrade_planes": "i", "move_up": "i"},  # one key twice
        {"upgrade_planes": "escape"},  # a reserved key
        {"upgrade_planes": "f11"},
        {"upgrade_planes": "up"},
        {"upgrade_planes": "left ctrl"},
        {"upgrade_planes": "space"},  # start_pause's own key, kept by start_pause
    ],
)
def test_a_broken_or_hand_edited_entry_loads_the_defaults(bindings, entry):
    bindings.rebind("move_up", pygame.K_i)  # something to lose
    assert bindings.load(entry) is False
    assert bindings.to_dict() == KeyBindings().to_dict()


def test_a_missing_entry_is_the_defaults(bindings):
    bindings.rebind("move_up", pygame.K_i)
    assert bindings.load(None) is True
    assert bindings.key_for("move_up") == pygame.K_w


def test_an_old_entry_missing_actions_or_naming_dropped_ones_still_loads(bindings):
    assert bindings.load({"upgrade_planes": "i", "no_such_action": "x"}) is True
    assert bindings.key_for("upgrade_planes") == pygame.K_i
    assert bindings.key_for("move_up") == pygame.K_w


def test_a_saved_right_shift_loads_as_the_one_shift_key(bindings):
    assert bindings.load({"keep_placing": "right shift"}) is True
    assert bindings.key_for("keep_placing") == pygame.K_LSHIFT


@pytest.mark.parametrize("letter", "çğıöşüф")
def test_a_letter_outside_ascii_binds_swaps_and_is_saved(bindings, letter):
    key = ord(letter)
    changes = []
    bindings.on_changed(lambda: changes.append(1))
    assert bindings.rebind("hide_hud", key) is None
    assert bindings.key_for("hide_hud") == key and changes == [1]
    assert bindings.is_action(pygame.event.Event(pygame.KEYDOWN, key=key), "hide_hud")
    assert bindings.rebind("hide_hud", key) is None  # its own key again
    assert bindings.rebind("move_up", key) == "hide_hud"  # asks, changes nothing
    assert bindings.key_for("move_up") == pygame.K_w
    bindings.swap("move_up", "hide_hud")
    assert bindings.rebind("upgrade_planes", pygame.K_i) is None  # others still bind
    again = KeyBindings()
    assert again.load(bindings.to_dict()) is True
    assert again.key_for("move_up") == key
    assert again.key_for("hide_hud") == pygame.K_w
    with pytest.raises(KeyBindingError):
        bindings.rebind("fullscreen", key)  # a locked row stays locked


# ── the names shown for keys ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("key", "english", "turkish"),
    [
        (pygame.K_SPACE, "SPACE", "BOŞLUK"),
        (pygame.K_LSHIFT, "SHIFT", "SHIFT"),
        (pygame.K_RSHIFT, "SHIFT", "SHIFT"),
        (pygame.K_TAB, "TAB", "TAB"),
        (pygame.K_RETURN, "ENTER", "ENTER"),
        (pygame.K_ESCAPE, "ESC", "ESC"),
        (pygame.K_KP1, "NUM 1", "NUM 1"),
        (pygame.K_KP_PLUS, "NUM +", "NUM +"),
        (pygame.K_KP_ENTER, "NUM ENTER", "NUM ENTER"),
        (pygame.K_1, "1", "1"),
        (pygame.K_F11, "F11", "F11"),
        (pygame.K_u, "U", "U"),
        (pygame.K_BACKSPACE, "BACKSPACE", "BACKSPACE"),
        (pygame.K_CAPSLOCK, "CAPS LOCK", "CAPS LOCK"),
    ],
)
def test_a_key_is_named_in_capitals_in_both_languages(key, english, turkish):
    assert key_label(key) == english
    localization.set_language("tr")
    assert key_label(key) == turkish


def test_the_turkish_i_is_a_dotted_capital_in_turkish_only():
    keys = [ord(letter) for letter in "iıçğöşü"]  # a letter key's code is its letter
    assert [key_label(key) for key in keys] == list("IIÇĞÖŞÜ")
    localization.set_language("tr")
    assert [key_label(key) for key in keys] == list("İIÇĞÖŞÜ")


def test_a_key_with_no_name_is_a_question_mark():
    assert key_label(0x7FFFFFF) == "?"


# ── the rebinder ─────────────────────────────────────────────────────────────


@pytest.fixture
def rebinder(bindings):
    return KeyRebinder(bindings)


def test_a_free_key_ends_the_wait_and_is_bound(rebinder, bindings):
    rebinder.start("upgrade_planes")
    assert rebinder.waiting == "upgrade_planes" and rebinder.busy
    rebinder.press(pygame.K_i)
    assert not rebinder.busy and rebinder.question is None
    assert bindings.key_for("upgrade_planes") == pygame.K_i


def test_a_reserved_key_keeps_waiting_and_says_so(rebinder, bindings):
    rebinder.start("upgrade_planes")
    rebinder.press(pygame.K_F11)
    assert rebinder.waiting == "upgrade_planes" and rebinder.reserved
    assert bindings.key_for("upgrade_planes") == pygame.K_u
    rebinder.press(pygame.K_i)  # the next free key still binds
    assert bindings.key_for("upgrade_planes") == pygame.K_i and not rebinder.reserved


def test_a_used_key_opens_the_question_and_yes_swaps(rebinder, bindings):
    rebinder.start("upgrade_planes")
    rebinder.press(pygame.K_SPACE)
    assert rebinder.waiting is None and rebinder.busy
    question = rebinder.question
    assert (question.action, question.key, question.other) == (
        "upgrade_planes",
        pygame.K_SPACE,
        "start_pause",
    )
    assert bindings.key_for("upgrade_planes") == pygame.K_u  # nothing yet
    rebinder.answer(True)
    assert not rebinder.busy
    assert bindings.key_for("upgrade_planes") == pygame.K_SPACE
    assert bindings.key_for("start_pause") == pygame.K_u


def test_no_to_the_question_changes_nothing(rebinder, bindings):
    rebinder.start("upgrade_planes")
    rebinder.press(pygame.K_SPACE)
    rebinder.answer(False)
    assert not rebinder.busy and bindings.to_dict() == KeyBindings().to_dict()


def test_cancel_ends_a_wait_and_a_question_and_says_whether_there_was_one(rebinder):
    assert rebinder.cancel() is False
    rebinder.start("upgrade_planes")
    assert rebinder.cancel() is True and not rebinder.busy
    rebinder.start("upgrade_planes")
    rebinder.press(pygame.K_SPACE)
    assert rebinder.cancel() is True and rebinder.question is None


def test_starting_the_waiting_row_again_cancels_it(rebinder):
    rebinder.start("upgrade_planes")
    rebinder.start("upgrade_planes")
    assert not rebinder.busy
    rebinder.start("upgrade_planes")
    rebinder.start("hide_hud")  # another row takes over
    assert rebinder.waiting == "hide_hud"


def test_a_locked_row_cannot_start_waiting(rebinder):
    with pytest.raises(AssertionError):
        rebinder.start("fullscreen")


def test_the_key_just_bound_is_held_back_until_it_is_released(rebinder):
    rebinder.start("upgrade_planes")
    rebinder.press(pygame.K_i)
    up = pygame.event.Event(pygame.KEYUP, key=pygame.K_i, mod=0)
    assert rebinder.holds_back(down(pygame.K_i, repeat=True))
    assert rebinder.holds_back(up)
    assert not rebinder.holds_back(up)  # released: a later press is the player's
    assert not rebinder.holds_back(down(pygame.K_i))


def test_every_key_event_is_held_back_while_a_row_waits(rebinder):
    rebinder.start("upgrade_planes")
    assert rebinder.holds_back(down(pygame.K_w))
    assert rebinder.holds_back(pygame.event.Event(pygame.KEYUP, key=pygame.K_RETURN))
    assert not rebinder.holds_back(pygame.event.Event(pygame.MOUSEMOTION, pos=(0, 0)))
    rebinder.cancel()
    assert not rebinder.holds_back(down(pygame.K_w))


def test_the_right_shift_released_after_binding_shift_is_held_back_too(rebinder):
    rebinder.start("upgrade_planes")
    rebinder.press(pygame.K_RSHIFT)
    rebinder.answer(True)
    assert rebinder.holds_back(pygame.event.Event(pygame.KEYUP, key=pygame.K_RSHIFT))


def test_reset_forgets_the_held_back_key(rebinder):
    rebinder.start("upgrade_planes")
    rebinder.press(pygame.K_i)
    rebinder.reset()
    assert not rebinder.holds_back(pygame.event.Event(pygame.KEYUP, key=pygame.K_i))
