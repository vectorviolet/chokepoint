"""The UI scale setting's list: the steps, the base and the scale they mean.

The panels in `config/panels.yaml` are authored for 1920x1080 at the size the UI
had before #134. The game draws them at `BASE_PERCENT` of that and calls it 100%
in Settings, so the steps are relative to the new default and the largest one
(`125`) is exactly the authored size (`factor(125) == 1.0`).
`Game._load_panel_layout()` multiplies the fit to the canvas by `factor()`.
"""

from typing import TypeGuard

from pygamine import web

BASE_PERCENT = 80  # what "100%" in Settings is, in percent of the authored layout
STEPS = (80, 90, 100, 110, 125)  # the Settings row's entries, in order, in percent
DESKTOP_DEFAULT = 100
# In the browser the game is usually in itch.io's 960x540 embed, where 100% makes the
# prices on the buy bar about 9 px high: it starts at the authored size instead.
WEB_DEFAULT = 125

# After the last click on the UI scale row the panels are rebuilt this long (real time,
# milliseconds) later, so `>` can be clicked again and again in the same place.
APPLY_DELAY_MS = 600

# The smallest scale the buttons' nine-slice pictures can be drawn at (a button must stay
# two corners wide: the arrows are 56 px with a 9 px corner, so 1/3 of that is
# 18.7 px). A canvas so small that the fit times the step falls under it (below
# 800x450 at 100%) gets this scale, so several steps look the same there. The
# layout only overflows the canvas below 640x360, where 1/3 is more than the fit.
MIN_SCALE = 1 / 3

UiScaleStep = int  # one of STEPS


def is_valid(value: object) -> TypeGuard[UiScaleStep]:
    """Whether `value`, read from a settings file, is one of the steps. Anything
    else (None, a bool, 95, 100.0, text) is invalid and loads the default."""
    # bool is an int, but True is not a step (and 1 is not in STEPS anyway).
    return isinstance(value, int) and not isinstance(value, bool) and value in STEPS


def default_step() -> UiScaleStep:
    """The step a missing or invalid saved value loads and Reset returns to:
    the platform's (`web.is_web()` is read when called, not at import)."""
    return WEB_DEFAULT if web.is_web() else DESKTOP_DEFAULT


def factor(step: UiScaleStep) -> float:
    """The scale of the authored layout that `step` means (before the fit to the
    canvas). Whole-number arithmetic first, so 125 gives exactly 1.0."""
    assert step in STEPS, step
    return step * BASE_PERCENT / 10000


def cycle(step: UiScaleStep, direction: int) -> UiScaleStep:
    """The previous (-1) or next (1) step, wrapping at the ends."""
    return STEPS[(STEPS.index(step) + direction) % len(STEPS)]


def scale_padding(padding: int | float | list, scale: float) -> int | list[int]:
    """A text object's `padding` (one number, or a list of 2 or 4) times `scale`.
    pygamine's panel loader scales sizes, font sizes and positions but not this."""
    if isinstance(padding, (int, float)):
        return round(padding * scale)
    return [round(value * scale) for value in padding]
