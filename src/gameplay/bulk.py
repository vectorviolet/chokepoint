"""Paying for many things in one click (Repair all, the area selection): how many
of them the money covers, and what that costs."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Offer:
    """What one click does. `targets` is everything it could do, in the order it
    does them; the money covers the first `count`, for `price` together (a sale:
    the refund). `full_price` is the price of all of them, `cheapest` the first
    one's."""

    targets: tuple
    count: int
    price: int
    full_price: int
    cheapest: int = 0

    @property
    def covered(self) -> tuple:
        return self.targets[: self.count]

    @property
    def is_partial(self) -> bool:
        return self.count < len(self.targets)

    @property
    def is_refused(self) -> bool:
        """The money doesn't cover even the cheapest."""
        return self.count == 0


def cheapest_first(
    targets: Iterable, price_of: Callable[..., int], money: int
) -> Offer:
    """An offer on `targets`, the cheapest first (their own order on a tie)."""
    ordered = sorted(targets, key=price_of)
    count = price = full_price = 0
    for target in ordered:
        full_price += price_of(target)
        if full_price <= money:  # the prices only grow, so this stops for good
            count += 1
            price = full_price
    cheapest = price_of(ordered[0]) if ordered else 0
    return Offer(tuple(ordered), count, price, full_price, cheapest)
