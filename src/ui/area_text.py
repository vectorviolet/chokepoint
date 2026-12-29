"""The area selection's texts (#294): counts such as "9 towers" or "3 of 6 towers",
in the current language."""

from __future__ import annotations

from pygamine.util.localization import tr

from gameplay.area import CLEAR, REPAIR, Contents
from gameplay.bulk import Offer

# What an action counts; every other one counts towers.
TOWER, WRECK, OBSTACLE, FREE_TILE = "tower", "wreck", "obstacle", "free_tile"
COUNTED = {REPAIR: WRECK, CLEAR: OBSTACLE}


def count_text(noun: str, count: int) -> str:
    """ "1 tower", "9 towers"."""
    return tr(f"area.{noun}" if count == 1 else f"area.{noun}s", count=count)


def offer_text(action: str, offer: Offer) -> str:
    """What the click does: "6 towers", or "3 of 6 towers" when the money is
    short."""
    noun, total = COUNTED.get(action, TOWER), len(offer.targets)
    if not offer.is_partial:
        return count_text(noun, total)
    if total == 1:
        return tr(f"area.{noun}_of", count=offer.count, total=total)
    return tr(f"area.{noun}s_of", count=offer.count, total=total)


def content_counts(contents: Contents) -> list[tuple[str, str]]:
    """(noun, "9 towers") for each kind of thing in the area."""
    counts = (
        (TOWER, len(contents.towers)),
        (WRECK, len(contents.wrecks)),
        (OBSTACLE, len(contents.obstacles)),
        (FREE_TILE, len(contents.free)),
    )
    return [(noun, count_text(noun, count)) for noun, count in counts if count]


def sold_text(contents: Contents) -> str:
    """What Sell all sells: "9 towers, 3 wrecks"."""
    return ", ".join(
        text for noun, text in content_counts(contents) if noun in (TOWER, WRECK)
    )


def sell_question(contents: Contents, whole_map: bool) -> str:
    """The question's first line."""
    parts = sold_text(contents).split(", ")
    what = parts[0] if len(parts) == 1 else tr("area.and", a=parts[0], b=parts[1])
    if whole_map:
        return tr("area.sell_info_map", what=what)
    return tr("area.sell_info", what=what)
