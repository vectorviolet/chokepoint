"""The contrast of the dark style's button and panel color pairs (#284, the User
interface section of pygamine's docs/STANDARDS.md): the fills of
ui/dark_widgets.py and the popups' text colors in config/panels.yaml."""

from pathlib import Path

import pygame
import pytest
import yaml

from pygamine import Transform
from ui import dark_widgets as dark

PANELS = yaml.safe_load(
    (Path(__file__).parent.parent / "config" / "panels.yaml").read_text("utf-8")
)
TEMPLATES = PANELS["object_templates"]
LARGE, NORMAL = 3.0, 4.5
FILLS = [dark.MAIN_FILL, dark.SECONDARY_FILL, dark.DANGER_FILL]


def luminance(color) -> float:
    def channel(value: int) -> float:
        value /= 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(v) for v in color[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(one, other) -> float:
    high, low = sorted((luminance(one), luminance(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def lit(fill):
    """`fill` under the mouse or the focus."""
    *white, alpha = dark.LIT_FILL
    return tuple(
        round(f + (w - f) * alpha / 255) for f, w in zip(fill[:3], white, strict=True)
    )


@pytest.mark.parametrize("fill", FILLS)
def test_white_text_reads_on_every_button_in_both_states(fill):
    assert contrast(dark.WHITE, fill) >= NORMAL
    assert contrast(dark.WHITE, lit(fill)) >= LARGE


@pytest.mark.parametrize("fill", FILLS)
def test_a_button_stands_out_from_its_popup(fill):
    assert contrast(fill, dark.POPUP_FILL) >= 1.5


def test_the_outline_shows_on_a_popup_and_on_a_quiet_button():
    assert contrast(dark.OUTLINE, dark.POPUP_FILL) >= LARGE
    assert contrast(dark.OUTLINE, lit(dark.SECONDARY_FILL)) >= LARGE


def popup_text_colors():
    found = {
        "popup_title": TEMPLATES["popup_title"]["color"],
        "popup_subtitle": TEMPLATES["popup_subtitle"]["color"],
    }
    for panel in PANELS["panels"].values():
        for name, obj in panel["objects"].items():
            parent = str(obj.get("parent", ""))
            if parent.endswith(("_popup_bg", "_panel_bg", "_dialog_box")):
                if "color" in obj:
                    found[name] = obj["color"]
    return found


@pytest.mark.parametrize("name, color", popup_text_colors().items())
def test_popup_text_reads_on_the_popup(name, color):
    rgb = pygame.Color(color)
    assert contrast(rgb, dark.POPUP_FILL) >= NORMAL, name


def test_a_button_draws_its_fill():
    button = dark.DarkButton(
        Transform((0, 0), (200, 100)),
        (0, 0),
        (200, 100),
        "top-left",
        scale=1,
        fill=dark.MAIN_FILL,
    )
    canvas = pygame.Surface((200, 100))
    button.draw(canvas)
    assert canvas.get_at((100, 50))[:3] == dark.MAIN_FILL[:3]


def test_no_button_turns_gray_under_the_mouse():
    """Gray only means unavailable."""
    text = yaml.safe_dump(PANELS)
    assert "hover: btn_hover" not in text
