"""The Settings page's layout (#149): one dark panel with the tabs in a strip on
its left and one line per setting, the same on every tab. Checked on a real Game
in both languages, at both window sizes, on the desktop and in the (fake)
browser, whether Settings was opened from the main menu or the pause menu: the
names end before their controls, every value fits between its arrows, everything
is in the panel (which touches neither the title nor Back and Reset), the panel,
the strip and the control column don't move between tabs, the rows are evenly
spaced with no gap where the web hides some, the lit row follows the mouse or
the keyboard focus, and a click at a control's drawn place does its job."""

import dataclasses
from functools import partial

import pygame
import pytest

import app.game
import app.settings_tabs
from app import ui_steps
from app.frame_rate import FrameRateOptions
from app.game import Game
from app.settings_tabs import SETTINGS_TABS, SettingsTabs
from app.volume_settings import VOLUME_SETTINGS
from pygamine import SaveStore, web
from pygamine.util.localization import localization, tr
from ui.game_cursor import HAND, POINTER, is_over_widget
from ui.settings_backdrop import HOT, IDLE, OPEN, TAB_TEXT_COLORS

SIZES = [(1920, 1080), (1280, 720)]
TABS = [tab.key for tab in SETTINGS_TABS if tab.shown]
# The tabs whose rows are one column of full-width rows with a control column; the
# KEYS tab (two columns of keycap rows) has its own layout tests in test_keys_tab.py.
VALUE_TABS = [tab for tab in TABS if tab != "keys"]
# The design numbers of the 1920x1080 layout (config/panels.yaml).
PANEL = pygame.Rect(190, 190, 1540, 700)


@pytest.fixture(params=["desktop", "web"])
def game(request, monkeypatch, tmp_path, fake_ticks):
    if request.param == "web":
        request.getfixturevalue("browser")
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (0, 0))
    return Game()


def resize(game, size):
    game.window = pygame.Surface(size)
    game.set_size(size)
    game.on_canvas_resized(size)


def scale_of(game):
    """The UI scale the panels were built at (the fit to the canvas times the
    Settings step; `test_ui_scale.py` checks that number itself)."""
    return game.ui_scale


def every_step(game):
    """Re-scales the game to each UI scale step in turn (one Game, rebuilt in
    place, the open Settings tab kept) and yields the step."""
    for step in ui_steps.STEPS:
        game._set_ui_scale(step)
        yield step


def open_tab(game, tab, origin="main_menu"):
    if origin == "game":
        game._start_new_game()
    game.settings_screen.open(origin)
    game.settings_screen.show_tab(tab)
    assert game.panel_manager.current_panel == "settings"


def panel(game):
    return game.panel_manager["settings"]


def visible_rows(tab):
    return SETTINGS_TABS[[t.key for t in SETTINGS_TABS].index(tab)].visible_row_names


def row_buttons(tab):
    return SETTINGS_TABS[[t.key for t in SETTINGS_TABS].index(tab)].visible_rows


def is_checkbox(p, name):
    """Whether the row is a checkbox row on this platform (the window mode row
    is one in the browser only; its box is hidden on the desktop)."""
    return f"{name}_check_button" in p and p[f"{name}_check_button"].active


def is_button_row(p, name):
    """Whether the row is one button that does something (the Logs row)."""
    return f"{name}_open_button" in p


def control_rect(p, name):
    """The row's control column: its slider, its box, its one button, or its
    arrows and what is between."""
    if f"{name}_slider" in p:
        return p[f"{name}_slider"].rect
    if is_checkbox(p, name):
        return p[f"{name}_check_button"].rect
    if is_button_row(p, name):
        return p[f"{name}_open_button"].rect
    back, nxt = p[f"{name}_back_button"].rect, p[f"{name}_next_button"].rect
    return back.union(nxt)


def last_edge(p, name):
    """The right edge of the row's last control: the `>`, the box, the button or
    the percentage."""
    if f"{name}_slider" in p:
        return p[f"{name}_value_text"].rect.right
    if is_checkbox(p, name):
        return p[f"{name}_check_button"].rect.right
    if is_button_row(p, name):
        return p[f"{name}_open_button"].rect.right
    return p[f"{name}_next_button"].rect.right


def descendants(obj):
    for child in obj.children:
        yield child
        yield from descendants(child)


def move_mouse(game, pos):
    game.mouse.position = pos
    game.handle_event(
        pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0))
    )
    game.update()


def key_up(game, key):
    """A whole press: a release only counts if the key went down here."""
    for kind in (pygame.KEYDOWN, pygame.KEYUP):
        game.handle_event(pygame.event.Event(kind, key=key, mod=0, unicode=""))
    game.update()


def click(game, pos):
    game.mouse.position = pos
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(pygame.event.Event(kind, button=1, pos=pos))


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("language", ["en", "tr"])
def test_every_name_ends_before_its_control_starts(game, language, size):
    resize(game, size)
    game.set_language(language)
    for step in every_step(game):
        p = panel(game)
        gap = 24 * scale_of(game)
        for tab in VALUE_TABS:
            open_tab(game, tab)
            for name in visible_rows(tab):
                label, control = p[f"{name}_label_text"].rect, control_rect(p, name)
                where = (name, tab, language, size, step)
                assert label.right + gap <= control.left, where
                row = p[f"{name}_row"].rect
                assert row.contains(label) and row.contains(control), where


def possible_values(game, name):
    """Every text the row's value can show, in the current language."""
    if name == "window_size":
        sizes = {*game.available_resolutions(), (3840, 2160), (3200, 1800)}
        return [f"{w}x{h}" for w, h in sizes]
    if name == "window_mode":
        assert not web.is_web()  # a checkbox there
        return [
            tr(f"settings.window_mode_{mode}")
            for mode in ("fullscreen", "borderless", "windowed")
        ]
    if name == "language":
        return list(localization.languages().values())
    if name == "ui_scale":
        return [f"{step}%" for step in ui_steps.STEPS]
    if name == "frame_rate":
        texts = []
        for refresh in (None, 30, 60, 75, 144, 240, 360):
            for entry in FrameRateOptions(refresh, 60).entries:
                if entry.cap is None:
                    texts.append(tr("settings.frame_rate_no_limit"))
                elif entry.is_screen:
                    texts.append(tr("settings.frame_rate_screen", rate=entry.cap))
                else:
                    texts.append(str(entry.cap))
        return texts
    raise AssertionError(f"{name} has no values to show")


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("language", ["en", "tr"])
def test_every_possible_value_fits_between_its_arrows(game, language, size):
    resize(game, size)
    game.set_language(language)
    checked = set()
    expected = set()
    for step in every_step(game):
        p = panel(game)
        for tab in VALUE_TABS:
            open_tab(game, tab)
            for name in visible_rows(tab):
                if f"{name}_slider" in p or is_checkbox(p, name):
                    continue
                if is_button_row(p, name):
                    button = p[f"{name}_open_button"].rect
                    text = p[f"{name}_open_button_text"].rect
                    assert button.contains(text), (name, language, size, step)
                    continue
                expected.add(name)
                back = p[f"{name}_back_button"].rect
                nxt = p[f"{name}_next_button"].rect
                value = p[f"{name}_value_text"]
                for text in possible_values(game, name):
                    value.set_text(text)
                    where = (name, text, language, size, step)
                    assert back.right < value.rect.left, where
                    assert value.rect.right < nxt.left, where
                    assert abs(value.rect.centery - back.centery) <= 2, where
                    checked.add(name)
    assert checked == expected
    assert {"ui_scale", "language"} <= expected  # on the desktop, also size, mode, rate


@pytest.mark.parametrize("size", SIZES)
def test_the_percentage_fits_between_the_slider_and_the_edge(game, size):
    resize(game, size)
    open_tab(game, "audio")
    p = panel(game)
    for volume in VOLUME_SETTINGS:
        percent = p[volume.label]
        for text in ("0%", "100%"):
            percent.set_text(text)
            row = p[f"{volume.key}_row"].rect
            assert p[volume.slider].rect.right < percent.rect.left
            assert percent.rect.right <= row.right


@pytest.mark.parametrize("origin", ["main_menu", "game"])
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("language", ["en", "tr"])
def test_everything_is_inside_the_panel_which_touches_nothing_else(
    game, language, size, origin
):
    resize(game, size)
    game.set_language(language)
    for step in every_step(game):
        p = panel(game)
        backdrop = p["settings_backdrop"].rect
        title = p["settings_title_text"].rect
        back, reset = p["back"].rect, p["reset"].rect
        assert abs(title.centerx - size[0] / 2) <= 1
        assert title.bottom < backdrop.top < back.top
        assert backdrop.bottom < back.top and backdrop.bottom < reset.top
        assert back.top == reset.top
        for tab in TABS:
            open_tab(game, tab, origin)
            inside = [p[t].rect for t in (f"tab_{k}_button" for k in TABS)]
            for name in visible_rows(tab):
                inside += [obj.rect for obj in descendants(p[f"{name}_row"])]
                inside.append(p[f"{name}_row"].rect)
            assert len(inside) > 6
            for rect in inside:
                assert backdrop.contains(rect), (rect, tab, language, size, step)
            assert not backdrop.colliderect(title)
            assert not backdrop.colliderect(back) and not backdrop.colliderect(reset)
            assert not backdrop.colliderect(p["music_toggle_button"].rect)


@pytest.mark.parametrize("size", SIZES)
def test_the_panel_has_the_designed_size_and_place(game, size):
    resize(game, size)
    for step in every_step(game):
        rect = panel(game)["settings_backdrop"].rect
        s = scale_of(game)
        cx, cy = size[0] / 2, size[1] / 2
        assert rect.centerx == pytest.approx(cx + (PANEL.centerx - 960) * s, abs=2)
        assert rect.centery == pytest.approx(cy + (PANEL.centery - 540) * s, abs=2)
        assert rect.size == (round(PANEL.w * s), round(PANEL.h * s)), step


@pytest.mark.parametrize("size", SIZES)
def test_the_panel_strip_and_control_column_are_the_same_on_every_tab(game, size):
    resize(game, size)
    p = panel(game)
    seen = set()
    for tab in VALUE_TABS:
        open_tab(game, tab)
        names = visible_rows(tab)
        # The control column: every row's control starts at the same x and its
        # last thing (the `>` button, or the percentage) ends at the same x,
        # on this tab and on every other.
        lefts = {
            control_rect(p, name).left for name in names if not is_checkbox(p, name)
        }
        rights = {last_edge(p, name) for name in names}
        assert len(lefts) == 1 and len(rights) == 1, (tab, lefts, rights)
        seen.add(
            (
                tuple(p["settings_backdrop"].rect),
                tuple(p["settings_title_text"].rect),
                *(tuple(p[f"tab_{k}_button"].rect) for k in TABS),
                tuple(p[f"{tab}_tab"].rect),
                *lefts,
                *rights,
                p[f"{names[0]}_row"].rect.left,
                p[f"{names[0]}_row"].rect.width,
            )
        )
    assert len(seen) == 1


@pytest.mark.parametrize("size", SIZES)
def test_the_rows_are_evenly_spaced_with_no_gap_even_on_the_web(game, size):
    resize(game, size)
    for step in every_step(game):
        p = panel(game)
        for tab in VALUE_TABS:
            open_tab(game, tab)
            rows = [p[f"{name}_row"].rect for name in visible_rows(tab)]
            group = p[f"{tab}_tab"].rect
            assert rows[0].top == group.top, tab  # the first visible row is on top
            steps = {b.top - a.top for a, b in zip(rows, rows[1:])}
            assert max(steps) - min(steps) <= 1, (tab, steps, step)
            assert min(steps) >= round(80 * scale_of(game)) - 1
            assert all(a.bottom <= b.top + 1 for a, b in zip(rows, rows[1:]))
            backdrop = p["settings_backdrop"]
            assert [tuple(r) for r in backdrop.rows] == [tuple(r) for r in rows]


def test_the_web_closes_up_the_rows_it_hides(game):
    p = panel(game)
    open_tab(game, "game")
    first = p["pause_on_focus_loss_row"].rect.top == p["game_tab"].rect.top
    skip = p["skip_intro_row"]
    assert first == web.is_web()
    assert skip.active == (not web.is_web())
    open_tab(game, "display")
    first = p["window_mode_row"].rect.top == p["display_tab"].rect.top
    assert first == web.is_web()


def test_the_tabs_rows_are_the_rows_in_panels_yaml(game):
    """`row_names` is the one list of a tab's rows: it matches the row objects
    of the tab's group, top to bottom."""
    p = panel(game)
    for tab in SETTINGS_TABS:
        children = {id(child) for child in p[tab.group].children}
        rows = [name for name, obj in p.items() if id(obj) in children]
        assert [r for r in rows if r.endswith("_row")] == [
            f"{n}_row" for n in tab.row_names
        ]


def test_the_logo_is_gone_from_settings_and_still_on_the_other_menu_pages(game):
    assert "logo" not in panel(game)
    for name in ("main_menu", "play_menu", "thanks", "credits"):
        assert "logo" in game.panel_manager[name], name


@pytest.mark.parametrize("size", SIZES)
def test_the_fps_counter_overlaps_nothing_on_settings(game, size):
    resize(game, size)
    game.toggles["show_fps"] = True
    open_tab(game, "display")
    game.fps_counter.update(1000, 144)
    counter = game.fps_counter.rect(*game._fps_counter_anchor(game.window))
    p = panel(game)
    for name in ("settings_backdrop", "settings_title_text", "music_toggle_button"):
        assert not counter.colliderect(p[name].rect), name


# -- Back and Reset line up with the panel ---------------------------------------


def bottom_slot_rects(game, size):
    """Where the bottom-center pill is drawn for each message the game shows
    there: the web's private-window notice and the F11 window mode labels."""
    from pygamine.app.display import WINDOW_MODES

    rects = []
    shows = [lambda: game.notice.show("notice.private_window", "x", hold_ms=60_000)]
    shows += [lambda mode=mode: game.mode_label.show(mode) for mode in WINDOW_MODES]
    for show in shows:
        show()
        surface = pygame.Surface(size, pygame.SRCALPHA)
        game.notice_slot.draw(surface)
        rect = surface.get_bounding_rect()
        assert rect.width > 0
        rects.append(rect)
    return rects


@pytest.mark.parametrize("size", SIZES)
def test_back_and_reset_line_up_with_the_panel(game, size):
    resize(game, size)
    open_tab(game, "display")
    for step in every_step(game):
        p = panel(game)
        k = scale_of(game)
        backdrop, strip = p["settings_backdrop"].rect, p["tab_display_button"].rect
        back, reset = p["back"].rect, p["reset"].rect
        # Back's left edge is the panel's and it is as wide as the tab strip; Reset's
        # right edge is the panel's; both are the same height at the same top.
        assert back.left == backdrop.left
        assert abs(back.width - strip.width) <= 1
        assert reset.right == backdrop.right
        assert back.height == reset.height and back.top == reset.top
        assert (back.width, back.height) == (round(300 * k), round(72 * k)), step
        assert (reset.width, reset.height) == (round(340 * k), round(72 * k)), step
        assert abs(back.top - backdrop.bottom - 24 * k) <= 2  # three roundings


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("language", ["en", "tr"])
def test_the_back_and_reset_texts_have_the_same_size_and_fit(game, language, size):
    resize(game, size)
    game.set_language(language)
    open_tab(game, "display")
    for step in every_step(game):
        p = panel(game)
        back_text, reset_text = p["back_text"], p["reset_text"]
        assert back_text.font.get_height() == reset_text.font.get_height()
        for button, text in ((p["back"], back_text), (p["reset"], reset_text)):
            assert button.rect.contains(text.rect), (language, size, text.text, step)
            assert text.rect.width <= button.rect.width - 2 * round(24 * scale_of(game))


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("language", ["en", "tr"])
def test_back_and_reset_overlap_nothing(game, language, size):
    resize(game, size)
    game.set_language(language)
    open_tab(game, "display")
    game.toggles["show_fps"] = True
    for step in every_step(game):
        p = panel(game)
        back, reset = p["back"].rect, p["reset"].rect
        others = [p[name].rect for name in ("settings_backdrop", "settings_title_text")]
        others.append(p["music_toggle_button"].rect)
        others.append(game.version_label.rect(pygame.Surface(size)))
        others += bottom_slot_rects(game, size)
        counter = game.fps_counter
        counter.update(1000, 144)
        others.append(counter.rect(*game._fps_counter_anchor(game.window)))
        for rect in (back, reset):
            for other in others:
                assert not rect.colliderect(other), (rect, other, step)
        assert not back.colliderect(reset)


def test_back_and_reset_work_where_they_are_drawn(game, monkeypatch):
    calls = []
    monkeypatch.setattr(game.settings_screen, "leave", lambda: calls.append("back"))
    monkeypatch.setattr(
        game.settings_screen, "_ask_reset", lambda: calls.append("reset")
    )
    open_tab(game, "display")
    p = panel(game)
    for name in ("back", "reset"):
        rect = p[name].rect
        for point in (
            rect.center,
            (rect.left + 3, rect.top + 3),
            (rect.right - 4, rect.bottom - 4),
        ):
            calls.clear()
            click(game, point)
            assert calls == [name], (name, point)
        # Just outside the drawn button does nothing.
        for point in (
            (rect.left - 4, rect.centery),
            (rect.right + 4, rect.centery),
            (rect.centerx, rect.top - 4),
            (rect.centerx, rect.bottom + 4),
        ):
            calls.clear()
            click(game, point)
            assert name not in calls, (name, point)


# -- the lit row and tab --------------------------------------------------------


def test_the_row_under_the_mouse_is_lit(game):
    p = panel(game)
    open_tab(game, "display")
    backdrop = p["settings_backdrop"]
    names = visible_rows("display")
    for index, name in enumerate(names):
        row = p[f"{name}_row"].rect
        move_mouse(game, (row.left + 40, row.centery))  # over the name
        assert backdrop.hot_row == index, name
        if is_checkbox(p, name):
            move_mouse(game, (row.centerx, row.centery))  # empty part of the row
            assert backdrop.hot_row == index, name
            move_mouse(game, p[f"{name}_check_button"].rect.center)  # on the box
            assert backdrop.hot_row == index, name
            continue
        move_mouse(game, p[f"{name}_value_text"].rect.center)  # between the arrows
        assert backdrop.hot_row == index, name
        move_mouse(game, p[f"{name}_next_button"].rect.center)  # on a button
        assert backdrop.hot_row == index, name
    # The mouse leaves the rows for the empty part of the panel: the row that
    # holds the keyboard focus (the last button the mouse was on) stays lit.
    rest = p["settings_backdrop"].rect
    move_mouse(game, (rest.left + 5, rest.bottom - 5))
    assert backdrop.hot_row == len(names) - 1


def test_the_row_holding_the_keyboard_focus_is_lit(game):
    p = panel(game)
    open_tab(game, "display")
    backdrop = p["settings_backdrop"]
    assert backdrop.hot_row is None  # focus is on a tab
    names = visible_rows("display")
    key_up(game, pygame.K_RIGHT)  # into the tab
    # Each row is one stop, so each Down lights the next row.
    for index, _name in enumerate(names):
        assert backdrop.hot_row == index
        key_up(game, pygame.K_DOWN)
    assert focused_name(game) == "back"
    assert backdrop.hot_row is None
    key_up(game, pygame.K_UP)
    assert backdrop.hot_row == len(names) - 1
    for _ in names:
        key_up(game, pygame.K_UP)  # back on the tab
    assert backdrop.hot_row is None


def test_only_one_row_is_lit_whichever_moved_last(game):
    p = panel(game)
    open_tab(game, "display")
    backdrop = p["settings_backdrop"]
    names = visible_rows("display")
    last = p[f"{names[-1]}_row"].rect
    for _ in range(len([t for t in SETTINGS_TABS if t.shown])):
        key_up(game, pygame.K_DOWN)  # focus on row 0
    move_mouse(game, (last.left + 40, last.centery))  # the mouse moves to the last
    assert backdrop.hot_row == len(names) - 1
    # The last row is a checkbox row: the mouse over it gave its box the focus.
    assert focused_name(game) == f"{names[-1]}_check_button"
    key_up(game, pygame.K_DOWN)  # the keyboard takes over, mouse resting
    # Down walks on from the box (to Back), and the keyboard lights what has
    # the focus, not the row the mouse rests on.
    assert focused_name(game) == "back"
    assert backdrop.hot_row is None


def test_a_hidden_row_is_never_lit_or_drawn(game):
    p = panel(game)
    backdrop = p["settings_backdrop"]
    game.settings_screen.tabs.mouse_mode = True
    for tab in TABS:
        open_tab(game, tab)
        game.settings_screen.tabs.mouse_mode = True
        names = visible_rows(tab)
        group = p[f"{tab}_tab"].rect
        for y in range(group.top - 20, group.bottom + 20, 7):
            game.settings_screen.tabs.refresh((group.centerx, y))
            # On a row that row is lit; past them the focused one stays lit.
            under = [
                i
                for i, r in enumerate(backdrop.rows)
                if r.collidepoint(group.centerx, y)
            ]
            if under and names[under[0]] not in ("pause_menu", "fullscreen"):
                assert backdrop.hot_row == under[0]
            if backdrop.hot_row is not None:
                lit = backdrop.rows[backdrop.hot_row]
                assert lit == p[f"{names[backdrop.hot_row]}_row"].rect
            assert len(backdrop.rows) == len(names)
        assert all(p[f"{n}_row"].active for n in names)


def test_the_tab_under_the_mouse_or_focused_looks_different_from_idle_and_open(game):
    p = panel(game)
    open_tab(game, "display")
    backdrop = p["settings_backdrop"]

    def looks():
        return {k: look for (rect, look), k in zip(backdrop.tabs, TABS)}

    def color(key):
        return p[f"tab_{key}_button_text"].color

    idle = {"game": IDLE, "controls": IDLE, "keys": IDLE}
    assert looks() == {"display": OPEN, "audio": IDLE, **idle}
    move_mouse(game, p["tab_audio_button"].rect.center)
    assert looks() == {"display": OPEN, "audio": HOT, **idle}
    assert {color("display"), color("audio"), color("game")} == {
        TAB_TEXT_COLORS[OPEN],
        TAB_TEXT_COLORS[HOT],
        TAB_TEXT_COLORS[IDLE],
    }
    assert len({TAB_TEXT_COLORS[look] for look in (OPEN, HOT, IDLE)}) == 3
    # The focus followed the mouse onto AUDIO, so it stays lit when the mouse leaves.
    move_mouse(game, (5, 5))
    assert looks() == {"display": OPEN, "audio": HOT, **idle}
    key_up(game, pygame.K_DOWN)  # the keyboard moves the focus on to GAME
    assert looks() == {
        "display": OPEN,
        "audio": IDLE,
        "game": HOT,
        "controls": IDLE,
        "keys": IDLE,
    }
    key_up(game, pygame.K_UP)
    assert looks() == {"display": OPEN, "audio": HOT, **idle}
    # The open tab keeps its own look while it is hovered.
    move_mouse(game, p["tab_display_button"].rect.center)
    assert looks()["display"] == OPEN


def test_the_open_tab_has_its_own_bar_and_text_color(game):
    open_tab(game, "game")
    p = panel(game)
    backdrop = p["settings_backdrop"]
    canvas = pygame.Surface(game.window.get_size())
    canvas.fill((0, 0, 0))
    backdrop.draw(canvas)
    open_rect = p["tab_game_button"].rect
    idle_rect = p["tab_audio_button"].rect
    bar = canvas.get_at((open_rect.left + 1, open_rect.centery))
    assert tuple(bar)[:3] == (255, 204, 0)
    assert tuple(canvas.get_at((idle_rect.left + 1, idle_rect.centery)))[:3] != (
        255,
        204,
        0,
    )
    assert p["tab_game_button_text"].color == TAB_TEXT_COLORS[OPEN]


# -- five tabs ------------------------------------------------------------------


@pytest.mark.parametrize("size", SIZES)
def test_five_tabs_fit_in_the_strip(game, monkeypatch, size):
    """Every tab's button has its place in the strip, one below the other."""
    resize(game, size)
    shown = tuple(dataclasses.replace(t, shown=True) for t in SETTINGS_TABS)
    monkeypatch.setattr(app.settings_tabs, "SETTINGS_TABS", shown)
    for step in every_step(game):
        p = panel(game)
        tabs = SettingsTabs(p, "keys")
        keys = [t.key for t in shown]
        rects = [p[f"tab_{k}_button"].rect for k in keys]
        backdrop = p["settings_backdrop"].rect
        strip_width = round(300 * scale_of(game))
        for rect in rects:
            assert backdrop.contains(rect), step
            assert rect.left == backdrop.left and abs(rect.width - strip_width) <= 1
            name = f"tab_{keys[rects.index(rect)]}_button_text"
            assert p[name].rect.right < rect.right
        for upper, lower in zip(rects, rects[1:]):
            assert upper.bottom <= lower.top  # one below the other, apart
        assert rects[-1].bottom < backdrop.bottom - 60 * scale_of(game)
        assert p["tab_keys_button"].active
        looks = [look for _, look in tabs.backdrop.tabs]
        assert looks[-1] == OPEN and OPEN not in looks[:-1]


def test_every_tab_is_shown_with_its_button_and_a_backdrop_entry(game):
    open_tab(game, "display")
    p = panel(game)
    assert all(tab.shown for tab in SETTINGS_TABS)
    assert all(p[tab.button].active for tab in SETTINGS_TABS)
    assert len(p["settings_backdrop"].tabs) == len(SETTINGS_TABS) == 5


# -- clicks land where things are drawn -----------------------------------------


def test_every_button_does_its_job_when_clicked_where_it_is_drawn(game, monkeypatch):
    p = panel(game)
    calls = []
    for handler in {row.handler for tab in SETTINGS_TABS for row in tab.rows}:
        monkeypatch.setattr(
            game.settings_screen,
            handler,
            lambda arg, handler=handler: calls.append((handler, arg)),
        )
    checked = 0
    for tab in TABS:
        open_tab(game, tab)
        for row in row_buttons(tab):
            rect = p[row.button].rect
            points = [
                rect.center,
                (rect.left + 3, rect.top + 3),
                (rect.right - 4, rect.bottom - 4),
            ]
            if row.area is not None:
                # A checkbox row: a click anywhere on the row, once.
                whole = p[row.area].rect
                assert whole == p[f"{row.name}_row"].rect
                points += [
                    (whole.left + 3, whole.centery),
                    (whole.centerx, whole.centery),
                    (whole.right - 3, whole.bottom - 3),
                ]
            for point in points:
                calls.clear()
                click(game, point)
                assert calls == [(row.handler, row.arg)], (row.button, point)
                checked += 1
            # A click just outside the button does not press it (a checkbox
            # row's whole row does), unless another row is there (the KEYS tab's
            # second column starts where the first one ends).
            outside = (rect.left - 4, rect.centery)
            if any(
                p[other.button].rect.collidepoint(outside)
                for other in row_buttons(tab)
                if other is not row
            ):
                continue
            calls.clear()
            click(game, outside)
            assert calls == ([] if row.area is None else [(row.handler, row.arg)]), (
                row.button
            )
    assert checked >= 40


def test_the_tab_buttons_open_their_tabs_where_they_are_drawn(game):
    p = panel(game)
    open_tab(game, "display")
    for key in ("game", "audio", "display"):
        rect = p[f"tab_{key}_button"].rect
        click(game, (rect.left + 4, rect.bottom - 4))
        assert game.settings_screen.tabs.active == key
    click(game, p["back"].rect.center)
    assert game.panel_manager.current_panel == "main_menu"


@pytest.mark.parametrize("size", SIZES)
def test_the_sliders_take_clicks_and_drags_where_they_are_drawn(game, size):
    resize(game, size)
    open_tab(game, "audio")
    p = panel(game)
    for volume in VOLUME_SETTINGS:
        slider = p[volume.slider]
        rect = slider.rect
        y = rect.centery
        click_x = rect.left + round(rect.width * 0.25)
        game.mouse.position = (click_x, y)
        game.handle_event(
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(click_x, y))
        )
        assert slider.value == pytest.approx(0.25, abs=0.02)
        drag_x = rect.left + round(rect.width * 0.75)
        game.mouse.position = (drag_x, y)
        game.handle_event(
            pygame.event.Event(
                pygame.MOUSEMOTION, pos=(drag_x, y), rel=(1, 0), buttons=(1, 0, 0)
            )
        )
        game.handle_event(
            pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=(drag_x, y))
        )
        assert slider.value == pytest.approx(0.75, abs=0.02)
        assert getattr(game.audio, volume.getter)() == pytest.approx(0.75, abs=0.02)
        assert p[volume.label].text == f"{round(slider.value * 100)}%"


def test_the_hand_shows_over_every_control_and_tab_and_nowhere_else(game):
    p = panel(game)
    for tab in TABS:
        open_tab(game, tab)
        if tab == "keys":  # keycap rows: test_keys_tab.py
            continue
        for k in TABS:
            assert is_over_widget(p, p[f"tab_{k}_button"].rect.center)
        for name in visible_rows(tab):
            if f"{name}_slider" in p:
                assert is_over_widget(p, p[f"{name}_slider"].rect.center)
            elif is_checkbox(p, name):
                # The whole row is a click target, so the hand shows on all of it.
                row = p[f"{name}_row"].rect
                for point in (row.center, p[f"{name}_label_text"].rect.center):
                    assert is_over_widget(p, point), name
                assert is_over_widget(p, p[f"{name}_check_button"].rect.center)
                continue
            elif is_button_row(p, name):
                assert is_over_widget(p, p[f"{name}_open_button"].rect.center)
            else:
                for side in ("back", "next"):
                    assert is_over_widget(p, p[f"{name}_{side}_button"].rect.center)
                assert not is_over_widget(p, p[f"{name}_value_text"].rect.center)
            label = p[f"{name}_label_text"].rect
            assert not is_over_widget(p, label.center), name
    # The cursor itself: the hand over a tab, the pointer over the panel's blank.
    assert game.game_cursor.update(p, p["tab_audio_button"].rect.center, None) == HAND
    blank = (
        p["settings_backdrop"].rect.left + 5,
        p["settings_backdrop"].rect.bottom - 5,
    )
    assert game.game_cursor.update(p, blank, None) == POINTER


# -- review findings of PR #230 ---------------------------------------------------


def press(game, key):
    for kind in (pygame.KEYDOWN, pygame.KEYUP):
        game.handle_event(pygame.event.Event(kind, key=key, mod=0, unicode=""))
    game.update()


def focused_name(game):
    return game.settings_screen.focused_button()


def open_with_keyboard(game, origin):
    """Opens Settings the way a keyboard player does: Enter on the focused
    Settings button of the main menu, or of the pause menu."""
    if origin == "game":
        game._start_new_game()
        game._open_pause_menu()
        game.update()
        for key in (pygame.K_DOWN, pygame.K_RETURN):  # Back, then Settings
            game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0))
            game.handle_event(pygame.event.Event(pygame.KEYUP, key=key, mod=0))
    else:
        game.panel_manager.current_panel = "main_menu"
        controller = game.menu_controllers["main_menu"]
        for _ in range(6):
            if controller.focused is game.panel_manager["main_menu"]["settings"]:
                break
            press(game, pygame.K_DOWN)
        press(game, pygame.K_RETURN)
    assert game.panel_manager.current_panel == "settings"


@pytest.mark.parametrize("origin", ["main_menu", "game"])
def test_opening_settings_with_the_keyboard_lights_what_has_the_focus(game, origin):
    """The mouse was used on a previous visit and now rests where a row is: the
    keyboard that opened the page lights the focus (a tab), not that row."""
    p = panel(game)
    game.settings_screen.open("main_menu")
    row = p["show_fps_row"].rect
    move_mouse(game, (row.left + 200, row.centery))  # the mouse lit a row
    assert p["settings_backdrop"].hot_row is not None
    game.settings_screen.leave()
    open_with_keyboard(game, origin)
    assert p["settings_backdrop"].hot_row is None
    assert focused_name(game) == "tab_display_button"


def test_opening_settings_with_a_click_lights_the_row_under_the_mouse(game):
    p = panel(game)
    row = p["show_fps_row"].rect
    button = game.panel_manager["main_menu"]["settings"]
    game.mouse.position = button.rect.center
    click(game, button.rect.center)
    assert game.panel_manager.current_panel == "settings"
    game.mouse.position = (row.left + 200, row.centery)
    game.handle_event(
        pygame.event.Event(
            pygame.MOUSEMOTION, pos=game.mouse.position, rel=(0, 0), buttons=(0, 0, 0)
        )
    )
    game.update()
    names = visible_rows("display")
    assert p["settings_backdrop"].hot_row == names.index("show_fps")


def test_returning_to_a_tab_after_using_the_mouse_follows_the_keyboard(game):
    p = panel(game)
    open_tab(game, "display")
    row = p["show_fps_row"].rect
    move_mouse(game, (row.left + 200, row.centery))
    assert p["settings_backdrop"].hot_row is not None
    press(game, pygame.K_DOWN)  # the keyboard takes over, the mouse rests
    game.settings_screen.show_tab("audio")
    game.settings_screen.show_tab("display")
    game.update()
    focused = game.settings_screen.controller.focused
    assert focused is not None
    assert p["settings_backdrop"].hot_row != visible_rows("display").index("show_fps")


def test_only_one_row_looks_selected_and_enter_never_changes_another(game, monkeypatch):
    """The mouse leaves a row's button for another row's name. That row takes
    the focus, so Enter acts on the lit row and the old button loses its hover
    look: it flips a checkbox row and does nothing on a `< value >` row."""
    p = panel(game)
    open_tab(game, "display")
    calls = []
    for handler in {r.handler for t in SETTINGS_TABS for r in t.rows}:
        monkeypatch.setattr(
            game.settings_screen,
            handler,
            lambda arg, handler=handler: calls.append((handler, arg)),
        )
    arrow = p[[r for r in row_buttons("display") if r.name == "window_mode"][-1].button]
    move_mouse(game, arrow.rect.center)
    assert focused_name(game) == "window_mode" or arrow.focused
    own = p["window_mode_row"].rect
    move_mouse(game, (own.left + 60, own.centery))  # its own row's name: stays
    assert p["settings_backdrop"].hot_row == visible_rows("display").index(
        "window_mode"
    )
    target = p["version_label_row"].rect
    move_mouse(game, (target.left + 60, target.centery))
    assert not arrow.focused
    assert arrow.state is None  # (the Fullscreen box, in the browser, is empty)
    assert arrow._active_surface is arrow.images[None]  # no hover picture
    assert focused_name(game) == "version_label_check_button"  # the lit row's box
    assert p["settings_backdrop"].hot_row == visible_rows("display").index(
        "version_label"
    )
    press(game, pygame.K_RETURN)
    assert calls == [("_toggle_setting", "version_label")]  # the lit row, no other
    # A row with no box takes the focus too, and Enter does nothing there.
    calls.clear()
    scale = p["ui_scale_row"].rect
    move_mouse(game, (scale.left + 60, scale.centery))
    assert focused_name(game) == "ui_scale"
    assert p["settings_backdrop"].hot_row == visible_rows("display").index("ui_scale")
    press(game, pygame.K_RETURN)
    assert calls == []
    assert sum(b.focused for b in game.settings_screen.controller.buttons) == 1


def test_a_held_press_on_a_slider_keeps_its_row_lit_wherever_the_pointer_goes(game):
    p = panel(game)
    open_tab(game, "audio")
    backdrop = p["settings_backdrop"]
    names = visible_rows("audio")
    slider = p["master_volume_slider"].rect
    move_mouse(game, slider.center)
    game.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=slider.center)
    )
    for target in (
        (slider.centerx + 20, p["music_volume_row"].rect.centery),  # another row
        (5, 5),  # outside the panel
        p["tab_game_button"].rect.center,  # over a tab
    ):
        game.mouse.position = target
        game.handle_event(
            pygame.event.Event(
                pygame.MOUSEMOTION, pos=target, rel=(1, 0), buttons=(1, 0, 0)
            )
        )
        game.update()
        assert backdrop.hot_row == names.index("master_volume"), target
    game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=(5, 5)))
    row = p["music_volume_row"].rect
    move_mouse(game, (row.left + 60, row.centery))
    assert backdrop.hot_row == names.index("music_volume")  # the normal rule again
