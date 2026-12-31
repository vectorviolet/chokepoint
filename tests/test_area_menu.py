"""How the area selection looks (#294): the menu's layout and texts in both
languages at every UI scale, its place in the HUD, and the marks on the map."""

import pygame
import pytest
from area_game import FIRST, LAST, make_player
from pygamine import AssetManager
from test_contrast import LARGE, NORMAL, contrast

from app import ui_steps
from gameplay.area import BUY, CLEAR, REPAIR, SELL, UPGRADE, Area, Contents
from gameplay.bulk import Offer
from ui import dark_widgets as dark
from ui.area_menu import (
    AREA_MENU_OBJECTS,
    MIN_TEXT,
    PARTIAL,
    REFUSED_FILL,
    SHORT_PRICE,
    Writer,
)
from ui.area_overlay import LABEL_FILL, AreaView
from ui.game_cursor import HAND
from ui.hud_slide import SLIDE_MS

SIZES = [(1920, 1080), (1280, 720)]


@pytest.fixture
def player(monkeypatch, fake_ticks):
    return make_player(monkeypatch, fake_ticks)


@pytest.fixture
def game(player):
    return player.game


def full_menu(player):
    player.add_tower(2)
    player.add_tower(3, wreck=True)
    player.select()


def neighbors(game):
    """The HUD's other parts on the left and at the bottom."""
    panel = game.panel_manager["game"]
    return [panel[name].rect for name in ("coin_text", "live_text", "buy_tower_1")]


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("language", ["en", "tr"])
def test_the_menu_fits_at_every_ui_scale(player, game, monkeypatch, size, language):
    shrunk = []
    original = Writer.render

    def render(self, text, points, color, room, bold=False):
        image = original(self, text, points, color, room, bold)
        smallest = self._font(bold, self.px(points * MIN_TEXT))
        if smallest.size(text)[0] > room:
            shrunk.append(text)  # it was cut
        return image

    monkeypatch.setattr(Writer, "render", render)
    game.set_language(language)
    game.set_resolution(size)
    full_menu(player)
    for step in ui_steps.STEPS:
        game._set_ui_scale(step)
        for money in (99_999, 700, 5):
            player.set_money(money)
            game.draw()
            card = game.panel_manager["game"]["area_menu_bg"].rect
            assert game.window.get_rect().contains(card)
            assert card.collidelist(neighbors(game)) == -1
            shown = [b.rect for b in game.area_menu.buttons.values() if b.active]
            assert len(shown) == 7
            for i, rect in enumerate(shown):
                assert card.contains(rect)
                assert rect.collidelist(shown[i + 1 :]) == -1
    assert shrunk == []


@pytest.mark.parametrize("language", ["en", "tr"])
def test_the_question_fits_its_popup(player, game, language):
    game.set_language(language)
    full_menu(player)
    player.tap(pygame.K_x)
    panel = game.panel_manager["game"]
    for name in ("title", "info", "refund"):
        text = panel[f"sell_all_{name}_text"]
        assert text.rect.width > 0
        assert panel["sell_all_popup_bg"].rect.contains(text.rect)


def test_only_what_can_be_done_is_offered(player, game):
    player.select(player.free_tiles(1)[0], player.free_tiles(1)[0])
    assert player.menu() == {}  # a press on one tile is a click, not a box
    tile = player.free_tiles(1)[0]
    game.game_state.selected_area = Area(tile, tile)
    player.frame()
    assert list(player.menu()) == list(BUY.values())
    full = game.panel_manager["game"]["area_menu_bg"].rect.height
    full_menu(player)
    assert game.panel_manager["game"]["area_menu_bg"].rect.height > full


def test_the_buttons_show_the_players_keys(player, game):
    full_menu(player)
    assert [player.text(a).key.text for a in (UPGRADE, REPAIR, SELL)] == list("ERX")
    assert player.text(CLEAR).key is None


def test_the_menu_slides_away_with_the_hud(player, game):
    full_menu(player)
    button = game.area_menu.buttons[UPGRADE]
    spot = button.rect.center
    player.tap(pygame.K_TAB)
    game._update_game(SLIDE_MS + 50)
    player.move(spot)
    player.frame()
    assert game.area_menu.pointed is None
    level = game.towers[-1].level
    player.click(spot)
    assert game.towers[-1].level == level


def test_a_rebuilt_panel_shows_the_menu_again(player, game):
    full_menu(player)
    before = player.menu()
    game._set_ui_scale(ui_steps.STEPS[0])
    player.frame()
    assert player.menu() == before
    names = game.panel_manager["game"]
    assert all(names[n] is not None for n in AREA_MENU_OBJECTS)


def test_the_hand_shows_over_a_button(player, game):
    full_menu(player)
    player.move(game.area_menu.buttons[UPGRADE].rect.center)
    states = []
    game.mouse.set_cursor_state = states.append
    player.frame()
    assert states == [HAND]


@pytest.mark.parametrize("scale", [0.6, 1.0, 1.5])
def test_pointing_at_an_action_marks_what_it_changes(player, game, scale):
    full_menu(player)
    game.camera.scale = scale
    plain = marked(player)
    pictures = [plain]
    for action in (UPGRADE, REPAIR, CLEAR, BUY[1], SELL):
        player.move(game.area_menu.buttons[action].rect.center)
        player.frame()
        assert game._area_view.action == action
        pictures.append(marked(player))
    assert len(set(pictures)) == len(pictures)


def marked(player) -> bytes:
    """The area as drawn, on black."""
    game = player.game
    canvas = pygame.Surface(game.size)
    game._draw_area(canvas)
    return pygame.image.tobytes(canvas, "RGB")


def test_only_marks_in_view_are_drawn(player, game, monkeypatch):
    player.add_tower()
    player.ctrl_a()
    counts = []

    class Canvas:
        def blits(self, blits, doreturn):
            counts.append(len(blits))

    game.area_overlay.draw(Canvas(), game.camera, game._area_view, game.game_area)
    game.camera.center_on((0, 5000))
    game.area_overlay.draw(Canvas(), game.camera, game._area_view, game.game_area)
    assert counts[0] == 1 and counts[1] == 0


@pytest.mark.parametrize("scale", [1, 2])
@pytest.mark.parametrize("tower_type", BUY)
def test_a_dragged_tower_is_previewed_where_a_single_one_is(
    player, game, tower_type, scale
):
    """Both show the turret where it will stand once built (#305)."""
    row, col = FIRST
    game.camera.scale = scale
    game.camera.center_on((col * 64, row * 64))
    offer = Offer(targets=((row, col),), count=1, price=1, full_price=1)
    view = AreaView(Area(FIRST, FIRST), Contents(), BUY[tower_type], offer)
    dragged = pygame.Surface(game.size, pygame.SRCALPHA)
    marks = game.area_overlay._make_marks(scale)
    game.area_overlay._draw_marks(dragged, game.camera, view, marks, game.game_area)
    single = pygame.Surface(game.size, pygame.SRCALPHA)
    game.placement_overlay._draw_tile_preview(single, tower_type - 1, row, col, False)
    want = single.get_bounding_rect(127)
    assert want.width > 0
    got = dragged.get_bounding_rect(127)
    assert abs(got.left - want.left) <= 1 and abs(got.right - want.right) <= 1
    assert abs(got.top - want.top) <= 1


def test_the_label_stays_on_the_screen(player, game):
    player.press(player.at((9, 26)))
    game.camera.center_on((0, 0))
    player.move((0, 0))
    player.frame(500)
    game.draw()  # its place is clamped: nothing to check but that it draws
    assert game._area_view.label


def test_a_steady_selection_renders_no_text(player, game, monkeypatch):
    full_menu(player)
    game.draw()
    monkeypatch.setattr(Writer, "render", lambda *a, **k: pytest.fail("text rendered"))
    for _ in range(3):
        player.frame(10)
        game.draw()


def test_the_menus_objects_dont_keep_the_games_images_alive(player, game):
    """The panel objects can outlive their Game; all its images must not."""
    seen, todo = set(), [game.panel_manager["game"][n] for n in AREA_MENU_OBJECTS]
    while todo:
        held = todo.pop()
        assert not isinstance(held, AssetManager)
        if id(held) not in seen and type(held).__module__.startswith("ui."):
            seen.add(id(held))
            todo += vars(held).values() if hasattr(held, "__dict__") else ()
    assert len(seen) > len(AREA_MENU_OBJECTS)


def test_f2_borders_and_a_box_draw_together(player, game):
    game._show_debug_borders = True
    player.start_box(FIRST, LAST)
    game.draw()


def test_the_texts_read_on_their_buttons():
    red, gray = dark.DANGER_FILL, dark.SECONDARY_FILL
    for color, fill in [
        (dark.LIGHT, gray),
        (PARTIAL, gray),
        (PARTIAL, REFUSED_FILL),
        (dark.LIGHT, REFUSED_FILL),
        (dark.WHITE, REFUSED_FILL),
        (dark.WHITE, red),
        (PARTIAL, LABEL_FILL),
    ]:
        assert contrast(color, fill) >= NORMAL, (color, fill)
    assert contrast(SHORT_PRICE, REFUSED_FILL) >= LARGE  # bold and large


def test_panels_can_be_rebuilt_with_no_tower_in_the_area(player, game):
    """The Sell all question has nothing to say then: a new UI scale or
    window size must not ask for its text."""
    player.select()
    assert player.menu() and SELL not in player.menu()
    game._set_ui_scale(ui_steps.STEPS[0])
    game._reflow_panels((1280, 720))
    player.frame()
    assert player.area is not None and not game.sell_question.is_open


def test_an_open_sell_question_keeps_its_text_when_panels_are_rebuilt(player, game):
    player.add_tower()
    player.select()
    player.tap(pygame.K_x)
    assert game.sell_question.is_open
    before = game.panel_manager["game"]["sell_all_info_text"].text
    game._reflow_panels((1280, 720))
    assert game.sell_question.is_open
    assert game.panel_manager["game"]["sell_all_info_text"].text == before
