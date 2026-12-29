"""Shared by the area selection's tests (#294): a real Game() driven by real
events, and a patch of map with room to build and things to clear."""

import pygame
from pygame.math import Vector2

from app.game import Game
from gameplay.towers import TowerFactory
from util.constants import TILE_SIZE

CTRL = pygame.KMOD_LCTRL
# (row, col) of a box's corners: free tiles, obstacles and a piece of road.
FIRST, LAST = (6, 21), (13, 31)


class Player:
    """Sends the events a player's hands would, frame by frame."""

    def __init__(self, game: Game, mouse: dict, ticks) -> None:
        self.game = game
        self._mouse = mouse
        self._ticks = ticks
        self.played: list[str] = []
        self.buttons: set[int] = set()

    # ── the hands ─────────────────────────────────────────────────────────────

    def frame(self, ms: int = 0) -> None:
        self._ticks["t"] += ms
        self.game.update()

    def move(self, pos) -> None:
        self._mouse["pos"] = pos
        held = tuple(int(b in self.buttons) for b in (1, 2, 3))
        event = pygame.event.Event(
            pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=held
        )
        self.game.mouse.update()
        self.game.handle_event(event)

    def button(self, kind, pos, button=1) -> None:
        self._mouse["pos"] = pos
        self.game.mouse.update()
        self.game.handle_event(pygame.event.Event(kind, pos=pos, button=button))

    def press(self, pos, button=1) -> None:
        self.buttons.add(button)
        self.button(pygame.MOUSEBUTTONDOWN, pos, button)

    def release(self, pos, button=1) -> None:
        self.buttons.discard(button)
        self.button(pygame.MOUSEBUTTONUP, pos, button)

    def click(self, pos, button=1) -> None:
        self.move(pos)
        self.frame()
        self.press(pos, button)
        self.release(pos, button)
        self.frame()

    def key(self, key, mod=0) -> None:
        self.game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod))

    def key_up(self, key, mod=0) -> None:
        self.game.handle_event(pygame.event.Event(pygame.KEYUP, key=key, mod=mod))

    def tap(self, key) -> None:
        self.key(key)
        self.key_up(key)

    def ctrl_a(self) -> None:
        self.key(pygame.K_LCTRL, CTRL)
        self.key(pygame.K_a, CTRL)
        self.key_up(pygame.K_a, CTRL)
        self.key_up(pygame.K_LCTRL)
        self.frame()

    # ── the map ───────────────────────────────────────────────────────────────

    def at(self, tile) -> tuple[int, int]:
        """The screen position of a tile's center."""
        row, col = tile
        world = ((col + 0.5) * TILE_SIZE, (row + 0.5) * TILE_SIZE)
        place = self.game.camera.world_to_screen(world)
        return int(place.x), int(place.y)

    def start_box(self, first=FIRST, last=LAST) -> None:
        self.press(self.at(first))
        self.move(self.at(last))
        self.frame(300)

    def select(self, first=FIRST, last=LAST) -> None:
        self.start_box(first, last)
        self.release(self.at(last))
        self.move((self.game.size[0] // 2, 2))  # off the menu
        self.frame()

    def set_money(self, money: int) -> None:
        state = self.game.game_state
        state.increase_money(money - state.money)
        self.game._snap_money()
        self.frame()

    def free_tiles(self, count: int) -> list[tuple[int, int]]:
        """The first free tiles of the patch, row by row."""
        grid = self.game.tilemap.buildable_grid
        taken = {(t.row, t.col) for t in self.game.towers}
        tiles = [
            (row, col)
            for row in range(FIRST[0], LAST[0] + 1)
            for col in range(FIRST[1], LAST[1] + 1)
            if grid[row][col] and (row, col) not in taken
        ]
        return tiles[:count]

    def add_tower(self, tower_type=2, level=1, *, wreck=False):
        """A tower on the patch's next free tile."""
        game = self.game
        [(row, col)] = self.free_tiles(1)
        tower = TowerFactory.create(
            tower_type,
            row,
            col,
            game.tower_config,
            game.assets,
            game.audio,
            game.tilemap.map_width,
            level=level,
            map_height=game.tilemap.map_height,
        )
        if wreck:
            tower.hp = 0
        game.towers.insert(0, tower)
        self.frame()
        return tower

    # ── the menu ──────────────────────────────────────────────────────────────

    def menu(self) -> dict[str, str]:
        """The shown actions and what their buttons say they affect."""
        buttons = self.game.area_menu.buttons
        return {a: b.text.detail for a, b in buttons.items() if b.active}

    def text(self, action):
        return self.game.area_menu.buttons[action].text

    def choose(self, action) -> None:
        self.click(self.game.area_menu.buttons[action].rect.center)

    @property
    def area(self):
        return self.game.game_state.selected_area


def make_player(monkeypatch, ticks) -> Player:
    mouse = {"pos": (0, 0)}
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: mouse["pos"])
    monkeypatch.setattr(pygame.key, "get_focused", lambda: True)
    game = Game()
    player = Player(game, mouse, ticks)
    monkeypatch.setattr(game.audio, "play_sfx", player.played.append)
    monkeypatch.setattr(game.place_sell_feedback, "_play_sfx", player.played.append)
    game._start_new_game()
    game.toggles["edge_scroll"] = False
    game._apply_camera_settings()
    game.camera.center_on(Vector2(26 * TILE_SIZE, 10 * TILE_SIZE))
    player.set_money(10_000)
    return player
