"""The Show FPS counter: a small "165 FPS" in the top-right.

It shows the engine's measured frame rate (`Application.fps`, the rate the
player actually gets, wait for the cap included), sampled `REFRESH_MS` of real
time apart so the number can be read instead of flickering every frame. The
text is rendered again only when the number changes. Cosmetic, on real time.
`ui_scale` multiplies the font size and the margin, like the version label's:
the game sets it to the panels' own scale.
"""

from __future__ import annotations

import math

import pygame

from ui.kill_feedback import OUTLINE_THICKNESS, TEXT_OUTLINE
from ui.outlined_text import render_outlined

REFRESH_MS = 250  # real time between samples of the measured rate
TEXT_SIZE = 26  # at ui_scale 1
TEXT_COLOR = (255, 255, 255)
MARGIN = 15  # px from the screen edge at ui_scale 1, as the HUD's own margin


class FpsCounter:
    """Shows `Application.fps` rounded to a whole number ("-- FPS" until the
    engine has measured one)."""

    def __init__(self, font_path, ui_scale: float = 1.0) -> None:
        self._font_path = font_path
        self._ui_scale = 1.0
        self._font = self._make_font()
        self.ui_scale = ui_scale
        self._elapsed_ms = 0.0
        self._label: pygame.Surface | None = None
        self._text = ""

    def _make_font(self) -> pygame.font.Font:
        return pygame.font.Font(
            self._font_path, max(1, round(TEXT_SIZE * self._ui_scale))
        )

    @property
    def ui_scale(self) -> float:
        """Multiplies the font size and the margin (1.0 by default)."""
        return self._ui_scale

    @ui_scale.setter
    def ui_scale(self, value: float) -> None:
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"ui_scale must be finite and positive, got {value!r}")
        if value == self._ui_scale:
            return
        self._ui_scale = value
        self._font = self._make_font()
        self._label = None  # rendered again at the new size by the next update()
        self._elapsed_ms = 0.0

    @property
    def margin(self) -> int:
        """The distance from the screen's right and top edges, scaled."""
        return round(MARGIN * self._ui_scale)

    @property
    def text(self) -> str:
        """The text on screen now ("" before the first sample)."""
        return self._text

    def update(self, frame_ms: float, fps: float | None) -> None:
        """Called every frame while the counter is shown: takes a new sample
        when none was taken yet or `REFRESH_MS` have passed since the last."""
        self._elapsed_ms += frame_ms
        if self._label is not None and self._elapsed_ms < REFRESH_MS:
            return
        self._elapsed_ms = 0.0
        text = "-- FPS" if fps is None else f"{round(fps)} FPS"
        if text != self._text or self._label is None:
            self._text = text
            self._label = render_outlined(
                self._font, text, TEXT_COLOR, TEXT_OUTLINE, OUTLINE_THICKNESS
            )

    def reset(self) -> None:
        """Forgets the last sample, so the counter starts fresh when shown again."""
        self._elapsed_ms = 0.0
        self._label = None
        self._text = ""

    def rect(self, right: int, top: int) -> pygame.Rect:
        """Where the counter is drawn: its right edge at `right`, its top at `top`."""
        assert self._label is not None, "update() before rect() and draw()"
        return self._label.get_rect(topright=(right, top))

    def draw(self, surface: pygame.Surface, right: int, top: int) -> None:
        """Draws the counter with its right edge at `right` and its top at `top`."""
        assert self._label is not None, "update() before draw()"
        surface.blit(self._label, self.rect(right, top))
