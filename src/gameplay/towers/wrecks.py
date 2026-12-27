"""Wrecks: the ground towers whose HP ran out, and repairing all of them at once
(the HUD's Repair all button and its key)."""

from domain.game_state import GameState
from gameplay.towers.base_tower import BaseTower


def wrecks(towers: list[BaseTower]) -> list[BaseTower]:
    """The wrecks among `towers`, in list order."""
    return [tower for tower in towers if tower.is_destroyed()]


def repair_all(towers: list[BaseTower], game_state: GameState) -> int:
    """Repairs the wrecks, the cheapest first (the first in `towers` on a tie),
    as many as the money covers, and pays for them in one go. Returns how many
    were repaired; 0 changes nothing."""
    total = 0
    chosen: list[BaseTower] = []
    for tower in sorted(wrecks(towers), key=lambda t: t.repair_price):
        if total + tower.repair_price > game_state.money:
            break  # every later one costs at least as much
        total += tower.repair_price
        chosen.append(tower)
    if not chosen:
        return 0
    for tower in chosen:
        tower.repair()
    game_state.decrease_money(total)  # once: one "-$N"
    return len(chosen)
