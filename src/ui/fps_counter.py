"""The Show FPS counter: a small "165 FPS" in the top-right.

It shows the engine's measured frame rate (`Application.fps`, the rate the
player actually gets, wait for the cap included), sampled `REFRESH_MS` of real
time apart so the number can be read instead of flickering every frame. The
text is rendered again only when the number changes. Cosmetic, on real time.
"""

from __future__ import annotations

import pygame

from ui.kill_feedback import render_outlined_label

REFRESH_MS = 250  # real time between samples of the measured rate
TEXT_SIZE = 26
TEXT_COLOR = (255, 255, 255)
MARGIN = 15  # px from the screen edge, as the HUD's own margin


class FpsCounter:
    """Shows `Application.fps` rounded to a whole number ("-- FPS" until the
    engine has measured one)."""

    def __init__(self, font_path) -> None:
        self._font = pygame.font.Font(font_path, TEXT_SIZE)
        self._elapsed_ms = 0.0
        self._label: pygame.Surface | None = None
        self._text = ""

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
            self._label = render_outlined_label(self._font, text, TEXT_COLOR)

    def reset(self) -> None:
        """Forgets the last sample, so the counter starts fresh when shown again."""
        self._elapsed_ms = 0.0
        self._label = None
        self._text = ""

    def rect(self, right: int) -> pygame.Rect:
        """Where the counter is drawn with its right edge at `right`, MARGIN from the top."""
        assert self._label is not None, "update() before rect() and draw()"
        return self._label.get_rect(topright=(right, MARGIN))

    def draw(self, surface: pygame.Surface, right: int) -> None:
        """Draws the counter with its right edge at `right`, MARGIN from the top."""
        assert self._label is not None, "update() before draw()"
        surface.blit(self._label, self.rect(right))
