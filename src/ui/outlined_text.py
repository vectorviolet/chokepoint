"""Text with a solid outline, drawn as a ring of copies of the text behind it."""

import pygame

# The eight places (in units of the thickness) the outline text is stamped, in
# the order it is stamped. The order matters: SDL rounds every alpha blend, so
# another order shifts some antialiased edge pixels by 1 or 2 levels. These are
# the orders the 1 px enemy HP label and the 2 px floating texts used before they
# shared this function, so their pixels are unchanged.
_ROW_BY_ROW = [(x, y) for x in (0, 1, 2) for y in (0, 1, 2) if (x, y) != (1, 1)]
_EDGES_FIRST = [(0, 1), (2, 1), (1, 0), (1, 2), (0, 0), (2, 2), (0, 2), (2, 0)]
STAMP_ORDERS = {1: _ROW_BY_ROW, 2: _EDGES_FIRST}


def render_outlined(
    font: pygame.font.Font,
    text: str,
    fill: tuple[int, int, int],
    outline: tuple[int, int, int],
    thickness: int,
) -> pygame.Surface:
    """`text` in `fill` with an `outline`-colored border `thickness` px wide (1 or
    2; the keys of `STAMP_ORDERS`): the outline text is stamped at the eight
    offsets around the fill. The surface is `2 * thickness` px larger than the
    text each way and transparent around it (SRCALPHA)."""
    assert thickness in STAMP_ORDERS, f"thickness must be one of {list(STAMP_ORDERS)}"
    fill_text = font.render(text, True, fill)
    outline_text = font.render(text, True, outline)
    label = pygame.Surface(
        (
            fill_text.get_width() + 2 * thickness,
            fill_text.get_height() + 2 * thickness,
        ),
        pygame.SRCALPHA,
    )
    for x, y in STAMP_ORDERS[thickness]:
        label.blit(outline_text, (x * thickness, y * thickness))
    label.blit(fill_text, (thickness, thickness))
    return label
