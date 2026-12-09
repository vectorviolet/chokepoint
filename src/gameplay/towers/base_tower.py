from typing import TYPE_CHECKING

import pygame
from pygame.math import Vector2

from util.constants import TILE_SIZE, HALF_TILE
from gameplay.rotatable_object import RotatableObject
from domain.game_state import GameState, TowerConfig
from ui.range_ring import draw_range_ring

if TYPE_CHECKING:
    from domain.protocols import IGameContext
    from pygamine.ui_widgets.menu_controller import SfxPlayer

# Share of everything spent on a tower (purchase plus upgrades) refunded on sale.
SELL_REFUND = 0.7


class BaseTower(RotatableObject):
    # False: the battle draws this tower's bullets over it. A tower that
    # layers its own (the plane, with bombs under it) sets True.
    draws_own_bullets = False
    # True for a tower that flies (the plane): it's clicked by its sprite,
    # not its tile, and has no sell/upgrade buttons (see `has_actions`).
    is_flying = False

    def __init__(
        self,
        tower_type: int,
        row: int,
        col: int,
        config: TowerConfig,
        assets,
        audio: "SfxPlayer",
    ) -> None:
        super().__init__(
            assets.image_path(f"tower_{tower_type}_lvl1"),
            Vector2(col * TILE_SIZE + HALF_TILE, row * TILE_SIZE + HALF_TILE),
        )
        self.assets = assets
        self.audio = audio
        self.tower_type = tower_type
        self.row = row
        self.col = col
        self.level = 1
        self._config = config
        self.last_reload_time: float = 0
        self.bullets: list = []
        self.now: float = 0
        self.hp: int | None = self.max_hp
        # Lifetime record shown in the tower info panel (and saved): enemies
        # this tower dealt the killing blow to, and the kill money they paid.
        self.kills: int = 0
        # Whether its destruction was shown (ctx.tower_destroyed) already.
        self.destruction_reported = False
        self.money_earned: int = 0
        # Enemy HP this tower's shots/bombs took (overkill not counted).
        # Statistics only (the balance simulator reads it); not saved.
        self.damage_dealt: int = 0

    # ── config-derived stats ──────────────────────────────────────────────────

    @property
    def range(self) -> int:
        return self._config.range_at(self.tower_type, self.level)

    @property
    def min_range(self) -> int:
        """The blind spot's radius: enemies this close or closer can't be
        targeted. 0 for towers without one."""
        return self._config.min_range_at(self.tower_type, self.level)

    @property
    def damage(self) -> int:
        return self._config.damage_at(self.tower_type, self.level)

    @property
    def speed(self) -> int:
        return self._config.speed_at(self.tower_type, self.level)

    @property
    def max_level(self) -> int:
        return self._config.max_level(self.tower_type)

    @property
    def spent(self) -> int:
        """Everything paid for this tower: the purchase plus its upgrades."""
        return self._config.spent_at(self.tower_type, self.level)

    @property
    def sell_price(self) -> int:
        return int(self.spent * SELL_REFUND)

    @property
    def upgrade_price(self) -> int:
        return self._config.price_at(self.tower_type, self.level + 1)

    @property
    def buy_price(self) -> int:
        return self._config.buy_price(self.tower_type)

    @property
    def shoot_sound(self) -> str | None:
        return self._config.shoot_sound(self.tower_type)

    @property
    def max_hp(self) -> int | None:
        return self._config.hp_at(self.tower_type, self.level)

    def is_max_level(self) -> bool:
        return self.level >= self.max_level

    def stats_at(self, level: int) -> dict[str, int | None]:
        """Config stats at any level of this tower's type -- the info panel
        previews the next level with it. reload_ms is the `speeds` entry
        (ms between shots for ground towers, movement for planes)."""
        config, tower_type = self._config, self.tower_type
        return {
            "range": config.range_at(tower_type, level),
            "min_range": config.min_range_at(tower_type, level),
            "damage": config.damage_at(tower_type, level),
            "reload_ms": config.speed_at(tower_type, level),
            "max_hp": config.hp_at(tower_type, level),
        }

    def to_save(self) -> dict:
        """What a save file keeps of this tower (one `towers` entry). The
        position only ever drifts for a plane; it is stored for all."""
        return {
            "tower_type": self.tower_type,
            "row": self.row,
            "col": self.col,
            "level": self.level,
            "hp": self.hp,
            "kills": self.kills,
            "money_earned": self.money_earned,
            "position": [self.position.x, self.position.y],
        }

    def restore(self, saved: dict) -> None:
        """Loads the rest of a `to_save()` dict onto a tower the factory built
        at the saved type, cell and level: HP, record and position. Saves from
        before the tower info panel have no record: it starts at 0."""
        self.hp = saved["hp"]
        self.kills = saved.get("kills", 0)
        self.money_earned = saved.get("money_earned", 0)
        self.position = Vector2(saved["position"])
        self.rect.center = self.position

    def record_kill(self, money: int) -> None:
        """This tower's shot/bomb killed an enemy that paid `money`."""
        self.kills += 1
        self.money_earned += money

    def record_damage(self, amount: int) -> None:
        """This tower's shot/bomb took `amount` HP off an enemy."""
        self.damage_dealt += amount

    def decrease_hp(self, damage: int, ctx: "IGameContext", hit_from=None) -> None:
        """Takes `damage` off the HP, and shows the hit (`ctx.target_hit`,
        cosmetic) only when the damage was applied. `hit_from` is where the
        shot was (world), for the hit's spark; without one the spark shows
        on its center. A tower without HP (a plane) takes no damage and
        shows no hit. The hit that takes its HP to 0 or below reports it
        destroyed (`ctx.tower_destroyed`, cosmetic) right then, before the
        battle removes it on its next tick."""
        if self.hp is None:
            return
        was_standing = self.hp > 0
        self.hp -= damage
        # Cosmetic: the flash and spark, and its death effect.
        ctx.target_hit(self, self.position if hit_from is None else hit_from)
        if was_standing and self.hp <= 0:
            self.destruction_reported = True
            ctx.tower_destroyed(self)

    # ── shared actions ────────────────────────────────────────────────────────

    def is_destroyed(self) -> bool:
        """Its HP has run out (a tank's hit took it to 0 or below) but the
        battle hasn't removed it yet, which it does on its next tick. Such a
        tower can't be sold or upgraded, and shows no sell/upgrade buttons.
        Unlike should_remove(), which a plane also answers when it leaves
        the map, this is only about HP."""
        return self.hp is not None and self.hp <= 0

    @property
    def has_actions(self) -> bool:
        """Whether it can be sold and upgraded by the player (and shows the
        buttons for it): a ground tower that is still standing. A plane is
        never sold (all planes upgrade together, through the HUD) and a
        destroyed tower is gone on the battle's next tick."""
        return not self.is_flying and not self.is_destroyed()

    def set_level(self, level: int) -> None:
        """Puts the tower at `level`: that level's sprite and full HP."""
        self.level = level
        self.load(self.assets.image_path(f"tower_{self.tower_type}_lvl{level}"))
        self.hp = self.max_hp

    def try_upgrade(self, game_state: GameState) -> bool:
        """Upgrades one level (refilling its HP), pays that level's price
        (`upgrade_price`) and selects it. Refused (False, nothing changes) for a tower
        without actions, one at its max level or when the money doesn't
        cover it."""
        if (
            not self.has_actions
            or self.is_max_level()
            or game_state.money < self.upgrade_price
        ):
            return False
        price = self.upgrade_price
        self.set_level(self.level + 1)
        game_state.decrease_money(price)
        game_state.selected_tower = self
        return True

    def sell(self, game_state: GameState, towers: list) -> bool:
        """Sells the selected tower: pays `sell_price` and removes it from
        `towers`. Refused (False, nothing changes) unless it is the selected
        one and has actions; a destroyed tower pays no refund (its
        destruction effect plays as the battle removes it)."""
        if game_state.selected_tower != self or not self.has_actions:
            return False
        game_state.increase_money(self.sell_price)
        towers.remove(self)
        return True

    # ── shared rendering helpers ──────────────────────────────────────────────

    def draw_range(self, surface: pygame.Surface, camera) -> None:
        radius = int(self.range * camera.scale)
        if radius <= 0:
            return
        center = camera.world_to_screen(self.position)
        min_radius = int(self.min_range * camera.scale)
        draw_range_ring(surface, center, radius, (0, 200, 0, 120), 2, min_radius)

    # ── polymorphic interface ─────────────────────────────────────────────────

    def should_remove(self) -> bool:
        return self.hp is not None and self.hp <= 0

    def get_blocking_position(self) -> tuple | None:
        return self.row, self.col

    # Takes the battle's state, unlike GameObject.update() (mypy: override).
    def update(self, game_state: GameState, enemies: list, enemy_grid=None) -> None:  # type: ignore[override]
        """One tick. `enemy_grid` is the tick's gameplay.combat.targeting
        .EnemyGrid of `enemies` (or None), for towers that look for targets."""
        raise NotImplementedError

    # Draws through the camera, unlike GameObject.draw() (mypy: override).
    def draw(self, game_state: GameState, camera, surface: pygame.Surface) -> None:  # type: ignore[override]
        raise NotImplementedError
