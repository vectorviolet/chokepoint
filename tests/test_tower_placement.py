import pygame
from pygame import Rect

from domain.game_state import GameState
from gameplay.combat.tower_placement import TowerPlacementController
from ui.placement_overlay import PlacementOverlay
from ui.tower_actions import TowerActionButtons
from types import SimpleNamespace
from gameplay.tilemap import Tilemap
from pygamine import Camera
from gameplay.towers import TowerFactory
from util.constants import TILE_SIZE
from gameplay.towers import PLANE_TYPE
from app.key_bindings import KeyBindings

GAME_AREA = Rect(0, 0, 1536, 1080)
MAP_WIDTH = 3008
MAP_HEIGHT = 2176
GROUND_TYPE = 1


class FakeAudio:
    def __init__(self):
        self.played = []

    def play_sfx(self, path):
        self.played.append(path)


class FakeButton:
    def __init__(self, rect, active=True):
        self.rect = rect
        self.active = active
        self.clicked = False

    def is_clicked(self, event, mouse_pos) -> bool:
        return self.clicked


def make_panel():
    # Positioned well outside GAME_AREA (matches the real HUD strip at
    # x: 1536-1920, see CLAUDE.md's Coordinate system section) so a mouse
    # click inside the play area never accidentally collides with one.
    return {
        f"buy_tower_{i + 1}": FakeButton(Rect(1600 + i * 80, 20, 40, 40))
        for i in range(4)
    }


def make_controller(
    tower_config, assets, *, buildable_grid=None, game_state=None, towers=None
):
    grid = (
        buildable_grid
        if buildable_grid is not None
        else [[True] * 47 for _ in range(34)]
    )
    camera = Camera(Rect(GAME_AREA), MAP_WIDTH, MAP_HEIGHT, scroll_rect=Rect(GAME_AREA))
    gs = (
        game_state
        if game_state is not None
        else GameState(start_money=1_000_000, start_lives=10)
    )
    panel = make_panel()
    controller = TowerPlacementController(
        towers if towers is not None else [],
        tower_config,
        gs,
        camera,
        {"game": panel},
        SimpleNamespace(buildable_grid=grid, map_width=MAP_WIDTH),
        lambda t, row, col: TowerFactory.create(
            t, row, col, tower_config, assets, FakeAudio(), MAP_WIDTH
        ),
        Rect(GAME_AREA),
        KeyBindings(),
        TowerActionButtons(assets),
    )
    return controller, panel, gs


def make_overlay(controller, tower_config, assets):
    return PlacementOverlay(
        controller,
        assets,
        controller._camera,
        controller._game_area,
        controller._panel_manager,
        controller._key_bindings,
        tower_config,
        controller._game_state,
    )


def make_tower(tower_config, assets, *, tower_type=GROUND_TYPE, row=0, col=0):
    return TowerFactory.create(
        tower_type, row, col, tower_config, assets, audio=None, map_width=MAP_WIDTH
    )


def buy_button_event():
    return pygame.event.Event(pygame.MOUSEBUTTONUP, button=1)


# ── cursor / construct mode ─────────────────────────────────────────────────


def test_update_cursor_tracks_the_tile_under_the_mouse_inside_the_game_area(
    tower_config, assets
):
    controller, _, _ = make_controller(tower_config, assets)

    controller.update_cursor((3 * TILE_SIZE + 5, 2 * TILE_SIZE + 5))

    assert controller.cursor_col == 3
    assert controller.cursor_row == 2


def test_update_cursor_does_not_move_when_the_mouse_is_outside_the_game_area(
    tower_config, assets
):
    controller, _, _ = make_controller(tower_config, assets)
    controller.update_cursor((5, 5))

    controller.update_cursor((GAME_AREA.right + 100, 5))

    assert controller.cursor_col == 0  # unchanged from the first, in-bounds call


def test_is_construct_mode_reflects_buying_tower_type(tower_config, assets):
    controller, _, _ = make_controller(tower_config, assets)
    assert controller.is_construct_mode() is False

    controller.buying_tower_type = 1
    assert controller.is_construct_mode() is True


def test_get_clicked_tower_matches_cursor_col_row(tower_config, assets):
    tower = make_tower(tower_config, assets, row=2, col=3)
    controller, _, _ = make_controller(tower_config, assets, towers=[tower])
    controller.cursor_col, controller.cursor_row = 3, 2

    assert controller.get_clicked_tower() is tower


def test_get_clicked_tower_returns_none_when_nothing_matches(tower_config, assets):
    tower = make_tower(tower_config, assets, row=2, col=3)
    controller, _, _ = make_controller(tower_config, assets, towers=[tower])
    controller.cursor_col, controller.cursor_row = 9, 9

    assert controller.get_clicked_tower() is None


# ── buy-tower buttons ────────────────────────────────────────────────────────


def test_clicking_a_buy_button_enters_construct_mode(tower_config, assets):
    controller, panel, _ = make_controller(tower_config, assets)
    panel["buy_tower_1"].clicked = True

    controller.handle_event(
        buy_button_event(), mouse_pos=panel["buy_tower_1"].rect.center
    )

    assert controller.buying_tower_type == 1


def test_clicking_the_same_buy_button_again_exits_construct_mode(tower_config, assets):
    controller, panel, _ = make_controller(tower_config, assets)
    controller.buying_tower_type = 1
    panel["buy_tower_1"].clicked = True

    controller.handle_event(
        buy_button_event(), mouse_pos=panel["buy_tower_1"].rect.center
    )

    assert controller.buying_tower_type == 0


def test_hotkey_toggles_buying_tower_type(tower_config, assets):
    controller, _, _ = make_controller(tower_config, assets)

    controller.handle_event(
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2), mouse_pos=(0, 0)
    )
    assert controller.buying_tower_type == 2

    controller.handle_event(
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2), mouse_pos=(0, 0)
    )
    assert controller.buying_tower_type == 0


def test_unrelated_hotkey_does_nothing(tower_config, assets):
    controller, _, _ = make_controller(tower_config, assets)

    controller.handle_event(
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_z), mouse_pos=(0, 0)
    )

    assert controller.buying_tower_type == 0


# ── placement ────────────────────────────────────────────────────────────────


def test_is_placeable_plane_type_ignores_the_buildable_grid(tower_config, assets):
    controller, _, _ = make_controller(
        tower_config, assets, buildable_grid=[[False] * 47 for _ in range(34)]
    )
    controller.buying_tower_type = PLANE_TYPE

    assert controller.is_placeable(0, 0) is True


def test_is_placeable_ground_type_requires_a_buildable_cell(tower_config, assets):
    grid = [[True] * 47 for _ in range(34)]
    grid[5][5] = False
    controller, _, _ = make_controller(tower_config, assets, buildable_grid=grid)
    controller.buying_tower_type = GROUND_TYPE

    assert controller.is_placeable(5, 5) is False
    assert controller.is_placeable(5, 6) is True


def test_map_obstacles_prevent_ground_tower_placement(tower_config, assets):
    tilemap = Tilemap("assets/maps/tiled_tilemap.tmx")
    controller, _, _ = make_controller(
        tower_config, assets, buildable_grid=tilemap.buildable_grid
    )
    controller.buying_tower_type = GROUND_TYPE

    # Tile object 102 occupies the grass cell at row 16, col 11.
    assert controller.is_placeable(16, 11) is False
    assert controller.is_placeable(16, 12) is True


def test_is_placeable_rejects_a_cell_already_occupied_by_a_blocking_tower(
    tower_config, assets
):
    controller, _, _ = make_controller(tower_config, assets)
    controller.buying_tower_type = GROUND_TYPE
    controller.tower_positions = [(5, 5)]

    assert controller.is_placeable(5, 5) is False


def test_is_placeable_rejects_out_of_bounds_cells(tower_config, assets):
    controller, _, _ = make_controller(tower_config, assets)
    controller.buying_tower_type = GROUND_TYPE

    assert controller.is_placeable(None, None) is False
    assert controller.is_placeable(-1, 0) is False
    assert controller.is_placeable(0, 999) is False


def test_purchase_places_a_tower_and_deducts_its_price(tower_config, assets):
    controller, panel, gs = make_controller(tower_config, assets)
    controller.buying_tower_type = GROUND_TYPE
    controller.update_cursor((5 * TILE_SIZE + 5, 5 * TILE_SIZE + 5))
    money_before = gs.money

    controller.handle_event(
        buy_button_event(), mouse_pos=(5 * TILE_SIZE + 5, 5 * TILE_SIZE + 5)
    )

    assert len(controller._towers) == 1
    placed = controller._towers[0]
    assert placed.tower_type == GROUND_TYPE
    assert gs.money == money_before - placed.buy_price
    assert controller.buying_tower_type == 0  # construct mode exits after a purchase


def test_a_click_before_any_frame_places_on_the_clicked_tile(tower_config, assets):
    """The tile comes from the click itself: no update_cursor() has run."""
    controller, panel, gs = make_controller(tower_config, assets)
    controller.buying_tower_type = GROUND_TYPE

    controller.handle_event(buy_button_event(), mouse_pos=_tile_pos(7, 4))

    (placed,) = controller._towers
    assert (placed.row, placed.col) == (4, 7)


def test_a_plane_bought_before_any_frame_is_placed(tower_config, assets):
    controller, panel, gs = make_controller(tower_config, assets)
    controller.buying_tower_type = PLANE_TYPE

    controller.handle_event(buy_button_event(), mouse_pos=_tile_pos(3, 6))

    (plane,) = controller._towers
    assert plane.tower_type == PLANE_TYPE and plane.row == 6


def test_a_click_after_the_camera_scrolled_places_on_the_tile_now_under_it(
    tower_config, assets
):
    controller, panel, gs = make_controller(tower_config, assets)
    controller.buying_tower_type = GROUND_TYPE
    pos = _tile_pos(5, 5)
    controller.update_cursor(pos)  # last frame: tile (5, 5) under the mouse
    controller._camera.center_on((20 * TILE_SIZE, 15 * TILE_SIZE))  # then a scroll

    controller.handle_event(buy_button_event(), mouse_pos=pos)

    world = controller._camera.screen_to_world(pos)
    (placed,) = controller._towers
    assert (placed.row, placed.col) == (
        int(world.y // TILE_SIZE),
        int(world.x // TILE_SIZE),
    )
    assert (placed.row, placed.col) != (5, 5)


def test_purchase_does_nothing_when_money_is_insufficient(tower_config, assets):
    gs = GameState(start_money=0, start_lives=10)
    controller, panel, gs = make_controller(tower_config, assets, game_state=gs)
    controller.buying_tower_type = GROUND_TYPE
    pos = (5 * TILE_SIZE + 5, 5 * TILE_SIZE + 5)
    controller.update_cursor(pos)

    controller.handle_event(buy_button_event(), mouse_pos=pos)

    assert controller._towers == []
    assert controller.buying_tower_type == GROUND_TYPE  # still in construct mode


def test_purchase_does_nothing_when_the_cell_is_not_buildable(tower_config, assets):
    grid = [[True] * 47 for _ in range(34)]
    grid[5][5] = False
    controller, panel, gs = make_controller(tower_config, assets, buildable_grid=grid)
    controller.buying_tower_type = GROUND_TYPE
    pos = (5 * TILE_SIZE + 5, 5 * TILE_SIZE + 5)
    controller.update_cursor(pos)

    controller.handle_event(buy_button_event(), mouse_pos=pos)

    assert controller._towers == []


def test_clicking_over_a_ui_button_never_places_a_tower(tower_config, assets):
    controller, panel, gs = make_controller(tower_config, assets)
    controller.buying_tower_type = GROUND_TYPE
    button_pos = panel["buy_tower_1"].rect.center
    controller.update_cursor(button_pos)

    controller.handle_event(buy_button_event(), mouse_pos=button_pos)

    assert controller._towers == []


def test_clicking_over_an_inactive_ui_object_is_not_treated_as_ui(tower_config, assets):
    controller, panel, gs = make_controller(tower_config, assets)
    # Moved inside GAME_AREA (unlike the real HUD strip) so update_cursor()
    # actually resolves a placeable cell here -- this test is specifically
    # about the active-flag check in is_over_ui, not about cursor bounds.
    panel["buy_tower_1"].rect = Rect(5 * TILE_SIZE, 5 * TILE_SIZE, 40, 40)
    panel["buy_tower_1"].active = False
    controller.buying_tower_type = GROUND_TYPE
    pos = panel["buy_tower_1"].rect.center
    controller.update_cursor(pos)

    controller.handle_event(buy_button_event(), mouse_pos=pos)

    # The button rect at `pos` is inactive, so is_over_ui skips it -- the
    # purchase should proceed as a normal in-world click.
    assert len(controller._towers) == 1


# ── selection ────────────────────────────────────────────────────────────────


def test_clicking_a_tower_selects_it(tower_config, assets):
    tower = make_tower(tower_config, assets, row=2, col=3)
    controller, _, gs = make_controller(tower_config, assets, towers=[tower])
    pos = (3 * TILE_SIZE + 5, 2 * TILE_SIZE + 5)
    controller.update_cursor(pos)

    controller.handle_event(buy_button_event(), mouse_pos=pos)

    assert gs.selected_tower is tower


def test_clicking_the_same_tower_again_deselects_it(tower_config, assets):
    tower = make_tower(tower_config, assets, row=2, col=3)
    controller, _, gs = make_controller(tower_config, assets, towers=[tower])
    gs.selected_tower = tower
    pos = (3 * TILE_SIZE + 5, 2 * TILE_SIZE + 5)
    controller.update_cursor(pos)

    controller.handle_event(buy_button_event(), mouse_pos=pos)

    assert gs.selected_tower is None


def test_clicking_empty_ground_deselects_the_current_tower(tower_config, assets):
    tower = make_tower(tower_config, assets, row=2, col=3)
    controller, _, gs = make_controller(tower_config, assets, towers=[tower])
    gs.selected_tower = tower
    pos = (20 * TILE_SIZE + 5, 20 * TILE_SIZE + 5)
    controller.update_cursor(pos)

    controller.handle_event(buy_button_event(), mouse_pos=pos)

    assert gs.selected_tower is None


def test_selection_is_skipped_while_in_construct_mode(tower_config, assets):
    tower = make_tower(tower_config, assets, row=2, col=3)
    controller, _, gs = make_controller(tower_config, assets, towers=[tower])
    controller.buying_tower_type = GROUND_TYPE  # cheap ground tower, plenty of money
    pos = (3 * TILE_SIZE + 5, 2 * TILE_SIZE + 5)
    controller.update_cursor(pos)

    controller.handle_event(buy_button_event(), mouse_pos=pos)

    # Purchase logic ran instead of selection -- selected_tower was never
    # touched by _handle_selection (which early-returns in construct mode).
    assert gs.selected_tower is None


# ── drawing (smoke) ──────────────────────────────────────────────────────────


def test_draw_is_a_no_op_outside_construct_mode(tower_config, assets):
    controller, _, _ = make_controller(tower_config, assets)
    surface = pygame.Surface((1536, 1080))
    surface.fill((1, 2, 3))

    make_overlay(controller, tower_config, assets).draw(surface, mouse_pos=(100, 100))

    assert surface.get_at((0, 0))[:3] == (1, 2, 3)


def test_draw_in_construct_mode_does_not_raise(tower_config, assets):
    controller, _, _ = make_controller(tower_config, assets)
    controller.buying_tower_type = GROUND_TYPE
    controller.update_cursor((5 * TILE_SIZE, 5 * TILE_SIZE))
    surface = pygame.Surface((1536, 1080))

    make_overlay(controller, tower_config, assets).draw(
        surface, mouse_pos=(5 * TILE_SIZE, 5 * TILE_SIZE)
    )


def test_draw_cursor_preview_outside_the_game_area_does_not_raise(tower_config, assets):
    controller, _, _ = make_controller(tower_config, assets)
    controller.buying_tower_type = GROUND_TYPE
    surface = pygame.Surface((1536, 1080))

    make_overlay(controller, tower_config, assets).draw(
        surface, mouse_pos=(GAME_AREA.right + 50, 50)
    )


def test_draw_shortcuts_does_not_raise(tower_config, assets):
    controller, _, _ = make_controller(tower_config, assets)
    surface = pygame.Surface((1920, 1080))

    make_overlay(controller, tower_config, assets).draw_shortcuts(surface)


# ── right click / planes / grid overlay ─────────────────────────────────────


def test_right_click_cancels_placement_and_clears_the_selection(tower_config, assets):
    tower = make_tower(tower_config, assets, row=2, col=2)
    controller, _, gs = make_controller(tower_config, assets, towers=[tower])
    controller.buying_tower_type = 3
    gs.selected_tower = tower

    controller.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONUP, button=3), (500, 500)
    )

    assert controller.buying_tower_type == 0
    assert gs.selected_tower is None


def test_a_flying_plane_cannot_be_clicked_and_selected(tower_config, assets):
    """A plane keeps the row/col it was launched from while it flies away;
    clicking that empty tile must not select it (that used to put an
    invisible sell button on the tile)."""
    plane = make_tower(tower_config, assets, tower_type=PLANE_TYPE, row=3, col=4)
    controller, _, _ = make_controller(tower_config, assets, towers=[plane])
    controller.cursor_row, controller.cursor_col = 3, 4

    assert controller.get_clicked_tower() is None


class CountingSurface(pygame.Surface):
    def __init__(self, size):
        super().__init__(size)
        self.blitted = 0

    def blits(self, blit_sequence, doreturn=True):
        blit_sequence = list(blit_sequence)
        self.blitted += len(blit_sequence)
        return super().blits(blit_sequence, doreturn=doreturn)


def test_grid_overlay_only_draws_the_tiles_inside_the_viewport(tower_config, assets):
    controller, _, _ = make_controller(
        tower_config, assets
    )  # 47x34 grid, 1536x1080 view
    controller.buying_tower_type = GROUND_TYPE
    surface = CountingSurface(GAME_AREA.size)

    make_overlay(controller, tower_config, assets)._draw_grid_overlay(surface)

    visible_cols = (
        GAME_AREA.width // TILE_SIZE + 1
    )  # 24 whole + the partial edge column
    visible_rows = -(-GAME_AREA.height // TILE_SIZE)  # 16.9 -> 17
    assert surface.blitted == visible_cols * visible_rows
    assert surface.blitted < 47 * 34


# ── keep placing: continuous placement (#9, a toggle since #69) ─────────────


def _tile_pos(col, row):
    return (col * TILE_SIZE + 5, row * TILE_SIZE + 5)


def _place_at(controller, col, row):
    pos = _tile_pos(col, row)
    controller.update_cursor(pos)
    controller.handle_event(buy_button_event(), mouse_pos=pos)


def test_keep_placing_is_off_by_default(tower_config, assets):
    controller, _, _ = make_controller(tower_config, assets)
    assert controller.keep_placing is False


def test_keep_placing_keeps_the_type_selected_and_a_second_placement_works(
    tower_config, assets
):
    controller, panel, gs = make_controller(tower_config, assets)
    controller.keep_placing = True
    controller.buying_tower_type = GROUND_TYPE

    _place_at(controller, 5, 5)
    assert controller.buying_tower_type == GROUND_TYPE

    _place_at(controller, 6, 5)
    assert [(t.row, t.col) for t in controller._towers] == [(5, 6), (5, 5)]
    assert controller.buying_tower_type == GROUND_TYPE


def test_keep_placing_ends_placement_when_gold_runs_out_but_stays_on(
    tower_config, assets
):
    price = tower_config.prices[GROUND_TYPE - 1][0]
    gs = GameState(start_money=price + price // 2, start_lives=10)  # one, not two
    controller, panel, gs = make_controller(tower_config, assets, game_state=gs)
    controller.keep_placing = True
    controller.buying_tower_type = GROUND_TYPE

    _place_at(controller, 5, 5)

    assert len(controller._towers) == 1
    assert controller.buying_tower_type == 0
    assert controller.keep_placing is True  # the next pick carries on the same way


def test_without_keep_placing_placement_mode_ends_as_before(tower_config, assets):
    controller, panel, gs = make_controller(tower_config, assets)
    controller.buying_tower_type = GROUND_TYPE

    _place_at(controller, 5, 5)

    assert len(controller._towers) == 1
    assert controller.buying_tower_type == 0


def test_holding_shift_no_longer_keeps_placing(tower_config, assets, monkeypatch):
    controller, panel, gs = make_controller(tower_config, assets)
    controller.buying_tower_type = GROUND_TYPE
    monkeypatch.setattr(pygame.key, "get_mods", lambda: pygame.KMOD_LSHIFT)

    _place_at(controller, 5, 5)

    assert controller.buying_tower_type == 0


def test_right_click_cancels_while_keep_placing(tower_config, assets):
    controller, panel, gs = make_controller(tower_config, assets)
    controller.keep_placing = True
    controller.buying_tower_type = GROUND_TYPE
    _place_at(controller, 5, 5)

    controller.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONUP, button=3), _tile_pos(6, 5)
    )

    assert controller.buying_tower_type == 0
    assert controller.keep_placing is True


def test_keep_placing_cannot_stack_two_towers_on_one_tile(tower_config, assets):
    controller, panel, gs = make_controller(tower_config, assets)
    controller.keep_placing = True
    controller.buying_tower_type = GROUND_TYPE

    _place_at(controller, 5, 5)
    _place_at(controller, 5, 5)  # before any tick refreshes tower_positions

    assert len(controller._towers) == 1


def test_keep_placing_keeps_planes_selected_too(tower_config, assets):
    controller, panel, gs = make_controller(tower_config, assets)
    controller.keep_placing = True
    controller.buying_tower_type = PLANE_TYPE

    _place_at(controller, 5, 5)
    _place_at(controller, 5, 5)  # planes block no tile

    assert len(controller._towers) == 2
    assert controller.buying_tower_type == PLANE_TYPE


# ── an unaffordable tower can't be picked (#69) ─────────────────────────────


def _denying_controller(tower_config, assets, money):
    gs = GameState(start_money=money, start_lives=10)
    controller, panel, gs = make_controller(tower_config, assets, game_state=gs)
    denied = []
    controller._on_denied = denied.append
    return controller, panel, denied


def _press(controller, key):
    controller.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key), (0, 0))


def test_an_unaffordable_tower_cannot_be_picked_by_its_button(tower_config, assets):
    price = tower_config.prices[GROUND_TYPE - 1][0]
    controller, panel, denied = _denying_controller(tower_config, assets, price - 1)
    panel["buy_tower_1"].clicked = True

    controller.handle_event(
        buy_button_event(), mouse_pos=panel["buy_tower_1"].rect.center
    )

    assert controller.buying_tower_type == 0
    assert denied == [GROUND_TYPE]


def test_an_unaffordable_tower_cannot_be_picked_by_its_key(tower_config, assets):
    price = tower_config.prices[GROUND_TYPE - 1][0]
    controller, panel, denied = _denying_controller(tower_config, assets, price - 1)

    _press(controller, pygame.K_1)
    _press(controller, pygame.K_KP1)

    assert controller.buying_tower_type == 0
    assert denied == [GROUND_TYPE, GROUND_TYPE]


def test_the_plane_follows_the_same_rule(tower_config, assets):
    price = tower_config.prices[PLANE_TYPE - 1][0]
    controller, panel, denied = _denying_controller(tower_config, assets, price - 1)

    _press(controller, pygame.K_4)
    panel["buy_tower_4"].clicked = True
    controller.handle_event(
        buy_button_event(), mouse_pos=panel["buy_tower_4"].rect.center
    )

    assert controller.buying_tower_type == 0
    assert denied == [PLANE_TYPE, PLANE_TYPE]


def test_a_denied_pick_keeps_the_tower_being_placed(tower_config, assets):
    cheap = tower_config.prices[GROUND_TYPE - 1][0]
    controller, panel, denied = _denying_controller(tower_config, assets, cheap)
    controller.buying_tower_type = GROUND_TYPE

    _press(controller, pygame.K_4)  # the plane costs more

    assert controller.buying_tower_type == GROUND_TYPE
    assert denied == [PLANE_TYPE]


def test_an_affordable_pick_is_not_denied(tower_config, assets):
    price = tower_config.prices[GROUND_TYPE - 1][0]
    controller, panel, denied = _denying_controller(tower_config, assets, price)

    _press(controller, pygame.K_1)

    assert controller.buying_tower_type == GROUND_TYPE
    assert denied == []


def test_the_tower_being_placed_can_always_be_dropped(tower_config, assets):
    controller, panel, denied = _denying_controller(tower_config, assets, 0)
    controller.buying_tower_type = GROUND_TYPE

    _press(controller, pygame.K_1)

    assert controller.buying_tower_type == 0
    assert denied == []


# ── the blocked-tile preview tint (#69) ─────────────────────────────────────


def _previewed_image(controller, overlay, monkeypatch, col, row):
    """The (unscaled) tower image the cursor preview draws over (col, row)."""
    scaled = []
    real = controller._camera.scale_image
    monkeypatch.setattr(
        controller._camera,
        "scale_image",
        lambda image: scaled.append(image) or real(image),
    )
    pos = _tile_pos(col, row)
    controller.update_cursor(pos)
    overlay._draw_cursor_preview(pygame.Surface(GAME_AREA.size), pos)
    return scaled[0]


def test_the_preview_is_tinted_red_over_an_unbuildable_tile(
    tower_config, assets, monkeypatch
):
    grid = [[True] * 47 for _ in range(34)]
    grid[5][5] = False
    controller, panel, gs = make_controller(tower_config, assets, buildable_grid=grid)
    controller.buying_tower_type = GROUND_TYPE

    overlay = make_overlay(controller, tower_config, assets)
    image = _previewed_image(controller, overlay, monkeypatch, 5, 5)

    assert image is overlay._blocked_tower_images[GROUND_TYPE - 1]
    normal = overlay._tower_images[GROUND_TYPE - 1]
    w, h = normal.get_size()
    opaque = [
        (x, y) for y in range(h) for x in range(w) if normal.get_at((x, y)).a == 255
    ]
    assert opaque
    for point in opaque[:: max(1, len(opaque) // 50)]:
        before, after = normal.get_at(point), image.get_at(point)
        assert after.a == before.a
        assert after.g < before.g or before.g == 0  # green and blue damped
        assert after.r >= after.g and after.r >= after.b  # reddish


def test_the_preview_is_tinted_red_over_an_occupied_tile(
    tower_config, assets, monkeypatch
):
    controller, panel, gs = make_controller(tower_config, assets)
    controller.buying_tower_type = GROUND_TYPE
    controller.tower_positions.add((5, 5))

    overlay = make_overlay(controller, tower_config, assets)
    image = _previewed_image(controller, overlay, monkeypatch, 5, 5)

    assert image is overlay._blocked_tower_images[GROUND_TYPE - 1]


def test_the_preview_is_untinted_over_a_free_tile(tower_config, assets, monkeypatch):
    controller, panel, gs = make_controller(tower_config, assets)
    controller.buying_tower_type = GROUND_TYPE

    overlay = make_overlay(controller, tower_config, assets)
    image = _previewed_image(controller, overlay, monkeypatch, 5, 5)

    assert image is overlay._tower_images[GROUND_TYPE - 1]


def test_a_plane_preview_is_never_tinted(tower_config, assets, monkeypatch):
    grid = [[False] * 47 for _ in range(34)]  # planes ignore the grid
    controller, panel, gs = make_controller(tower_config, assets, buildable_grid=grid)
    controller.buying_tower_type = PLANE_TYPE

    overlay = make_overlay(controller, tower_config, assets)
    image = _previewed_image(controller, overlay, monkeypatch, 5, 5)

    assert image is overlay._tower_images[PLANE_TYPE - 1]


def test_a_placement_click_on_the_selected_towers_sell_or_upgrade_button_does_neither(
    tower_config, assets
):
    # A pick clears the selection, but if a tower is selected in placement
    # mode anyway (set directly here), a click on a tile under its buttons
    # places the new tower and must not sell or upgrade the selected one.
    controller, _, gs = make_controller(tower_config, assets)
    tower = make_tower(tower_config, assets, row=10, col=10)
    controller._towers.append(tower)
    gs.selected_tower = tower
    start = gs.money
    camera = controller._camera
    for rect in (
        TowerActionButtons.sell_rect(tower, camera),
        TowerActionButtons.upgrade_rect(tower, camera),
    ):
        controller.buying_tower_type = GROUND_TYPE
        pos = rect.center
        controller.update_cursor(pos)
        controller.handle_event(buy_button_event(), mouse_pos=pos)

        assert tower in controller._towers
        assert tower.level == 1
        assert gs.selected_tower is tower
    price = tower_config.prices[GROUND_TYPE - 1][0]
    assert start - gs.money == price * (len(controller._towers) - 1)


def _click_button(controller, tower, rect_of):
    pos = rect_of(tower, controller._camera).center
    controller.update_cursor(pos)
    controller.handle_event(buy_button_event(), mouse_pos=pos)


def test_a_click_on_the_upgrade_button_without_money_still_keeps_the_tower_selected(
    tower_config, assets
):
    controller, _, gs = make_controller(tower_config, assets)
    other = make_tower(tower_config, assets, tower_type=2, row=10, col=10)
    tower = make_tower(tower_config, assets, tower_type=2, row=3, col=3)
    controller._towers.extend([tower, other])
    gs.selected_tower = tower
    gs.money = tower.upgrade_price - 1

    _click_button(controller, tower, TowerActionButtons.upgrade_rect)

    assert tower.level == 1
    assert gs.money == tower.upgrade_price - 1
    assert gs.selected_tower is tower  # and the click selected nothing else


def test_a_click_on_the_upgrade_button_upgrades_and_selects_the_tower(
    tower_config, assets
):
    controller, _, gs = make_controller(tower_config, assets)
    tower = make_tower(tower_config, assets, tower_type=2, row=3, col=3)
    controller._towers.append(tower)
    gs.selected_tower = tower
    gs.money = tower.upgrade_price

    _click_button(controller, tower, TowerActionButtons.upgrade_rect)

    assert tower.level == 2
    assert gs.money == 0
    assert gs.selected_tower is tower


def test_a_click_on_the_sell_button_sells_in_order_and_tells_the_game(
    tower_config, assets
):
    controller, _, gs = make_controller(tower_config, assets)
    tower = make_tower(tower_config, assets, tower_type=2, row=3, col=3)
    controller._towers.append(tower)
    gs.selected_tower = tower
    gs.money = 0
    events = []
    controller._on_tower_sold = lambda t, index: events.append(
        ("sold", t, index, gs.selected_tower, gs.money, t in controller._towers)
    )
    controller._feedback = SimpleNamespace(
        tower_sold=lambda pos: events.append(("feedback", gs.selected_tower))
    )

    _click_button(controller, tower, TowerActionButtons.sell_rect)

    # Paid and removed, selection cleared, then the hook, then the feedback.
    assert events == [
        ("sold", tower, 0, None, tower.sell_price, False),
        ("feedback", None),
    ]
