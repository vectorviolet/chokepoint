"""The Settings > CONTROLS speed sliders: Scroll speed (edge scroll and the
keyboard camera) and Drag speed (right-drag pan). One row per speed drives
loading, the slider and its percentage label, the change handler, saving and
"reset to default" (like `volume_settings.py`), so a new speed is one more row
here plus its objects in config/panels.yaml and its default under `camera:` in
config/settings.yaml.

A speed is a whole percent from MIN_PERCENT to MAX_PERCENT in steps of STEP; the
slider itself runs 0..1, mapped to and from the percent only in this module."""

import math
from dataclasses import dataclass

from pygamine import clamp01

MIN_PERCENT = 25
MAX_PERCENT = 200
STEP = 5
STEPS = (MAX_PERCENT - MIN_PERCENT) // STEP  # 35 steps, 36 positions


@dataclass(frozen=True)
class SpeedSetting:
    key: str  # in config/settings.yaml's camera section and the saved settings
    slider: str  # the settings panel's slider object
    label: str  # the settings panel's percentage text


def _speed(key: str) -> SpeedSetting:
    return SpeedSetting(key=key, slider=f"{key}_slider", label=f"{key}_value_text")


SCROLL_SPEED = _speed("scroll_speed")  # edge scroll and the keyboard camera
DRAG_SPEED = _speed("drag_speed")  # right-drag pan
SPEED_SETTINGS = (SCROLL_SPEED, DRAG_SPEED)


def percent_from_slider(value: float) -> int:
    """The percent the slider position `value` (0..1) stands for: the nearest
    step."""
    return MIN_PERCENT + STEP * round(clamp01(value) * STEPS)


def slider_from_percent(percent: int) -> float:
    """The slider position (0..1) of `percent`, so the drawn head sits on it."""
    return (percent - MIN_PERCENT) / (MAX_PERCENT - MIN_PERCENT)


def clamp_percent(value: float) -> int:
    """`value` clamped to MIN_PERCENT..MAX_PERCENT and rounded to the nearest
    step."""
    steps = round((min(MAX_PERCENT, max(MIN_PERCENT, value)) - MIN_PERCENT) / STEP)
    return MIN_PERCENT + STEP * steps


def saved_speed(saved: dict, key: str, default: int) -> int:
    """The speed (percent) saved under `key`, clamped to the range and rounded
    to a step. A missing key, or a value that isn't a number (null, a string,
    true/false, NaN, infinity, an integer too big for a float), gives `default`,
    so a hand-edited or old settings file still loads."""
    value = saved.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    try:
        number = float(value)
    except OverflowError:
        return default
    if not math.isfinite(number):
        return default
    return clamp_percent(number)
