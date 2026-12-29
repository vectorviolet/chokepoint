"""Wrecks: the ground towers whose HP ran out, and repairing all of them at once
(the HUD's Repair all button and its key, and the area menu's)."""

from domain.game_state import GameState
from gameplay.bulk import cheapest_first
from gameplay.towers.base_tower import BaseTower


def wrecks(towers: list[BaseTower]) -> list[BaseTower]:
    """The wrecks among `towers`, in list order."""
    return [tower for tower in towers if tower.is_destroyed()]


def repair_all(towers: list[BaseTower], game_state: GameState) -> int:
    """Repairs the wrecks, the cheapest first (the first in `towers` on a tie),
    as many as the money covers, and pays for them in one go. Returns how many
    were repaired; 0 changes nothing."""
    offer = cheapest_first(wrecks(towers), lambda t: t.repair_price, game_state.money)
    if offer.is_refused:
        return 0
    for tower in offer.covered:
        tower.repair()
    game_state.decrease_money(offer.price)  # once: one "-$N"
    return offer.count
