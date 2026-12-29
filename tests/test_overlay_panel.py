"""OverlayPanel: one open/closed group of the game panel's objects, which the pause
menu, the victory popup and the game over popup each use."""

import pytest

from ui.overlay_panel import (
    GAMEOVER_POPUP_OBJECTS,
    SELL_ALL_OBJECTS,
    PAUSE_PANEL_OBJECTS,
    VICTORY_POPUP_OBJECTS,
    OverlayPanel,
)


class FakeObject:
    def __init__(self, active=True):
        self.active = active


def make_panel_manager(names, *, active=True):
    return {"game": {name: FakeObject(active) for name in names}}


NAMES = ("a", "b", "c")


def test_a_new_panel_is_closed_and_hides_its_objects():
    manager = make_panel_manager([*NAMES, "other"])

    panel = OverlayPanel(manager, NAMES)

    assert not panel.is_open
    assert [manager["game"][n].active for n in NAMES] == [False] * 3
    assert manager["game"]["other"].active is True  # not one of its objects


def test_open_and_close_toggle_only_its_own_objects():
    manager = make_panel_manager([*NAMES, "other"])
    panel = OverlayPanel(manager, NAMES)

    panel.open()
    assert panel.is_open
    assert [manager["game"][n].active for n in NAMES] == [True] * 3
    assert manager["game"]["other"].active is True

    panel.close()
    assert not panel.is_open
    assert [manager["game"][n].active for n in NAMES] == [False] * 3
    assert manager["game"]["other"].active is True


@pytest.mark.parametrize("is_open", [True, False])
def test_rebind_applies_the_state_to_a_rebuilt_panel(is_open):
    manager = make_panel_manager(NAMES)
    panel = OverlayPanel(manager, NAMES)
    if is_open:
        panel.open()
    rebuilt = make_panel_manager(
        NAMES, active=not is_open
    )  # the loader's fresh objects

    panel.rebind(rebuilt)

    assert panel.is_open is is_open
    assert [rebuilt["game"][n].active for n in NAMES] == [is_open] * 3
    # Later changes reach the new objects, not the old ones.
    panel.close() if is_open else panel.open()
    assert [rebuilt["game"][n].active for n in NAMES] == [not is_open] * 3
    assert [manager["game"][n].active for n in NAMES] == [is_open] * 3


def test_rebind_to_a_panel_missing_an_object_fails_before_anything_changes():
    manager = make_panel_manager(NAMES)
    panel = OverlayPanel(manager, NAMES)
    panel.open()
    broken = make_panel_manager(NAMES[:2])

    with pytest.raises(KeyError):
        panel.rebind(broken)

    assert [manager["game"][n].active for n in NAMES] == [True] * 3
    panel.close()  # still bound to the old objects
    assert [manager["game"][n].active for n in NAMES] == [False] * 3


def test_the_popups_share_no_object():
    lists = [
        PAUSE_PANEL_OBJECTS,
        VICTORY_POPUP_OBJECTS,
        GAMEOVER_POPUP_OBJECTS,
        SELL_ALL_OBJECTS,
    ]
    everything = [name for names in lists for name in names]
    assert len(everything) == len(set(everything))
