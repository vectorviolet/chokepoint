"""render_outlined: the outlined text of the enemy HP label (1 px) and the
floating texts and FPS counter (2 px). The reference drawings below are the
ones those two used before they shared the function; the pixels must not change,
antialiased edges included (the order the outline is stamped in matters)."""

import pygame
import pytest

from ui.outlined_text import render_outlined

FONT_PATH = "assets/fonts/Anton-Regular.ttf"
TEXTS = ["60 FPS", "+$1,234", "320 / 420", "Wjgy@#%", "i"]
COLORS = [
    ((255, 255, 255), (20, 20, 20)),
    ((255, 159, 0), (24, 14, 14)),
    ((10, 200, 90), (200, 10, 90)),
]


def reference_1px(font, text, fill_color, outline_color):
    fill = font.render(text, True, fill_color)
    outline = font.render(text, True, outline_color)
    label = pygame.Surface(
        (fill.get_width() + 2, fill.get_height() + 2), pygame.SRCALPHA
    )
    for dx in (0, 1, 2):
        for dy in (0, 1, 2):
            if (dx, dy) != (1, 1):
                label.blit(outline, (dx, dy))
    label.blit(fill, (1, 1))
    return label


def reference_2px(font, text, fill_color, outline_color):
    fill = font.render(text, True, fill_color)
    outline = font.render(text, True, outline_color)
    label = pygame.Surface(
        (fill.get_width() + 4, fill.get_height() + 4), pygame.SRCALPHA
    )
    for dx, dy in ((0, 2), (4, 2), (2, 0), (2, 4), (0, 0), (4, 4), (0, 4), (4, 0)):
        label.blit(outline, (dx, dy))
    label.blit(fill, (2, 2))
    return label


REFERENCES = {1: reference_1px, 2: reference_2px}


def pixels(surface):
    return surface.get_size(), pygame.image.tobytes(surface, "RGBA")


@pytest.mark.parametrize("thickness", [1, 2])
@pytest.mark.parametrize("size", [12, 16, 26, 33])
@pytest.mark.parametrize("text", TEXTS)
@pytest.mark.parametrize("fill,outline", COLORS)
def test_the_output_matches_the_drawing_it_replaced(
    thickness, size, text, fill, outline
):
    font = pygame.font.Font(FONT_PATH, size)

    new = render_outlined(font, text, fill, outline, thickness)

    assert pixels(new) == pixels(REFERENCES[thickness](font, text, fill, outline))


@pytest.mark.parametrize("thickness", [1, 2])
def test_the_label_grows_by_the_outline_on_each_side(thickness):
    font = pygame.font.Font(FONT_PATH, 20)
    plain = font.size("HP 5")

    label = render_outlined(font, "HP 5", (255, 255, 255), (0, 0, 0), thickness)

    assert label.get_size() == (plain[0] + 2 * thickness, plain[1] + 2 * thickness)
    assert label.get_flags() & pygame.SRCALPHA


def test_the_outline_has_its_color_and_the_fill_its_own():
    font = pygame.font.Font(FONT_PATH, 40)
    fill, outline = (255, 0, 0), (0, 0, 255)

    label = render_outlined(font, "I", fill, outline, 2)

    middle = label.get_at((label.get_width() // 2, label.get_height() // 2))
    assert tuple(middle) == (*fill, 255)  # inside the stem
    # Going in from the left along the middle row: the border, then the fill.
    row = [label.get_at((x, label.get_height() // 2)) for x in range(label.get_width())]
    solid = [tuple(c)[:3] for c in row if c.a == 255]
    assert solid[0] == outline
    assert solid[-1] == outline
    assert fill in solid


def test_an_unsupported_thickness_is_refused():
    font = pygame.font.Font(FONT_PATH, 20)
    with pytest.raises(AssertionError):
        render_outlined(font, "x", (255, 255, 255), (0, 0, 0), 3)
