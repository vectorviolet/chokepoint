"""Spending feedback: a red floating "-$N" that rises beside the money counter (to its
right, clear of the tower info panel below it) whenever coins are spent (a tower bought, a tower or the planes upgraded).

It is told by one hook: `GameState.decrease_money()` reports every spend to its
spend listeners, and `Game` registers `SpendFeedback.add_spend()` (plus the
counter's red tint, `GameHUD.tint_money()`) there, so the three ways to spend
share this one effect. Like the other feedback it is cosmetic and runs on real
time: it plays out while paused, ignores x2/x4 and never takes a click (nothing
here is a widget). The look follows the kill reward's "+$N" (`ui.kill_feedback`):
the same bold font, size, dark outline and fade, in red.
"""

from __future__ import annotations

from dataclasses import dataclass

import pygame
from pygamine import clamp01

from ui.kill_feedback import OUTLINE_THICKNESS, TEXT_OUTLINE, TEXT_SIZE
from ui.outlined_text import render_outlined
from util.text import spend

TEXT_LIFE_MS = 800  # real time, as the kill reward's text
TEXT_RISE = 24  # px up over the text's life
TEXT_GAP = 12  # px between the counter's right edge and the text
TEXT_COLOR = (255, 64, 64)  # the HUD's red, a little lighter for the dark outline
MAX_TEXTS = 6  # alive at once (rapid clicks with Keep placing)


@dataclass
class _Text:
    label: pygame.Surface
    elapsed_ms: float = 0.0  # real time since the spend


class SpendFeedback:
    """`ui_scale` (the HUD's scale, `Game.ui_scale`) sizes the text, its gap to the
    counter and its rise, so the "-$N" stays in proportion to the counter it
    belongs to (the kill reward's "+$N", over the map, is not scaled)."""

    def __init__(self, font_path, ui_scale: float = 1.0) -> None:
        self._font_path = font_path
        self.texts: list[_Text] = []
        self.ui_scale = ui_scale

    @property
    def ui_scale(self) -> float:
        return self._ui_scale

    @ui_scale.setter
    def ui_scale(self, value: float) -> None:
        assert value > 0, value
        self._ui_scale = value
        self._font = pygame.font.Font(self._font_path, max(1, round(TEXT_SIZE * value)))

    def add_spend(self, amount: int) -> None:
        """`amount` coins were spent: a "-$amount" starts rising."""
        label = render_outlined(
            self._font, spend(amount), TEXT_COLOR, TEXT_OUTLINE, OUTLINE_THICKNESS
        )
        self.texts.append(_Text(label))
        del self.texts[:-MAX_TEXTS]  # the oldest goes first

    def clear(self) -> None:
        self.texts.clear()

    def update(self, frame_ms: float) -> None:
        """frame_ms: real time since the last frame."""
        for text in self.texts:
            text.elapsed_ms += frame_ms
        self.texts = [t for t in self.texts if t.elapsed_ms < TEXT_LIFE_MS]

    def draw(self, surface: pygame.Surface, counter: pygame.Rect) -> None:
        """Over the HUD, beside the counter (to its right, never over the tower info panel
        below it): `counter` is the money counter's rect as it is drawn now (screen)."""
        for text in self.texts:
            t = clamp01(text.elapsed_ms / TEXT_LIFE_MS)
            full_rise = TEXT_RISE * self._ui_scale
            rise = full_rise * (1 - (1 - t) ** 2)
            text.label.set_alpha(round(255 * (1 - t * t)))
            surface.blit(
                text.label,
                text.label.get_rect(
                    midleft=(
                        counter.right + TEXT_GAP * self._ui_scale,
                        counter.centery + full_rise - rise,
                    )
                ),
            )
