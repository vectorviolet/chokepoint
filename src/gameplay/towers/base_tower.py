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

# Shares of everything spent on a tower (purchase plus upgrades): the refund for
# selling a standing tower, the price of repairing a wreck and the refund for
# selling a wreck.
SELL_REFUND = 0.7
REPAIR_SHARE = 0.5
WRECK_SELL_REFUND = 0.3


class BaseTower(RotatableObject):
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
        self.level = 1
        self.row = row
        self.col = col
        self._config = config
        self.last_reload_time: float = 0
        # The share of its damage an enemy plane takes: with 0 it can't hit one.
        self.air_share = config.air_share(tower_type)
        self.bullets: list = []
        self.now: float = 0
        self.hp: int | None = self.max_hp
        # Lifetime record shown in the tower info panel (and saved): enemies
        # this tower dealt the killing blow to, and the kill money they paid.
        self.kills: int = 0
        # How many times its HP has run out. A tank's shell fired before the
        # latest one is gone, even if the tower was repaired meanwhile. Not saved.
        self.times_wrecked: int = 0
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

    def _share_of_spent(self, share: float) -> int:
        """`share` of `spent`, rounded down, in whole percents so float error
        can't lose a coin."""
        return self.spent * round(share * 100) // 100

    @property
    def sell_price(self) -> int:
        """What selling it pays now: a wreck pays less than a standing tower."""
        refund = WRECK_SELL_REFUND if self.is_destroyed() else SELL_REFUND
        return self._share_of_spent(refund)

    @property
    def repair_price(self) -> int:
        """What repairing it costs, once it is a wreck."""
        return self._share_of_spent(REPAIR_SHARE)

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

    def start_reload(self, now: float) -> None:
        """Waits a full reload from `now`: a loaded tower, as reload times
        aren't saved. (A plane times its bombs from its first update.)"""
        self.last_reload_time = now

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
        on its center. A tower without HP (a plane) and a wreck take no damage
        and show no hit. The hit that takes its HP to 0 or below makes it a
        wreck and reports it destroyed (`ctx.tower_destroyed`, cosmetic)."""
        if self.hp is None or self.is_destroyed():
            return
        self.hp -= damage
        if self.is_destroyed():
            self.times_wrecked += 1
        # Cosmetic: the flash and spark, and its death effect.
        ctx.target_hit(self, self.position if hit_from is None else hit_from)
        if self.is_destroyed():
            ctx.tower_destroyed(self)

    # ── shared actions ────────────────────────────────────────────────────────

    def is_destroyed(self) -> bool:
        """Whether it is a wreck: its HP has run out (a tank's shell took it to
        0 or below). A wreck stays on its tile with its level and record; it
        doesn't aim or fire, tanks ignore it, and it can only be repaired
        (`try_repair`) or sold. Unlike should_remove(), which a plane answers
        when it leaves the map, this is only about HP."""
        return self.hp is not None and self.hp <= 0

    @property
    def has_actions(self) -> bool:
        """Whether the player can act on it (and it shows the buttons): a
        ground tower. A standing one is sold or upgraded, a wreck sold or
        repaired. A plane is never sold (all planes upgrade together, through
        the HUD)."""
        return not self.is_flying

    def set_level(self, level: int) -> None:
        """Puts the tower at `level`: that level's sprite and full HP."""
        self.level = level
        self.load(self.assets.image_path(f"tower_{self.tower_type}_lvl{level}"))
        self.hp = self.max_hp

    def try_upgrade(self, game_state: GameState) -> bool:
        """Upgrades one level (refilling its HP), pays that level's price
        (`upgrade_price`) and selects it. Refused (False, nothing changes) for a tower
        without actions, a wreck, one at its max level or when the money doesn't
        cover it."""
        if (
            not self.has_actions
            or self.is_destroyed()
            or self.is_max_level()
            or game_state.money < self.upgrade_price
        ):
            return False
        price = self.upgrade_price
        self.upgrade()
        game_state.decrease_money(price)
        game_state.selected_tower = self
        return True

    def upgrade(self) -> None:
        """One level up, with full HP. It takes no money and checks nothing: see
        try_upgrade() and gameplay.area.AreaRules."""
        self.set_level(self.level + 1)

    def repair(self) -> None:
        """Makes a wreck a working tower again: full HP at its level. It takes
        no money: see try_repair() and wrecks.repair_all()."""
        self.set_level(self.level)

    def try_repair(self, game_state: GameState) -> bool:
        """Repairs the wreck for `repair_price`. Refused (False, nothing
        changes) for a tower that isn't a wreck or when the money doesn't cover
        it."""
        if not self.is_destroyed() or game_state.money < self.repair_price:
            return False
        price = self.repair_price
        # Repaired first: the money listeners then see it standing.
        self.repair()
        game_state.decrease_money(price)
        return True

    def sell(self, game_state: GameState, towers: list) -> bool:
        """Sells the selected tower: pays `sell_price` and removes it from
        `towers`. Refused (False, nothing changes) unless it is the selected
        one and has actions."""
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

    def should_remove(self) -> bool:  # noqa: PLR6301
        """Whether the battle drops it by itself. A ground tower never: at 0 HP
        it stays as a wreck."""
        return False

    def is_covering(self, missile) -> bool:  # noqa: PLR6301
        """Whether its turret is drawn over `missile`, one of its own (see
        GroundTower)."""
        return False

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
