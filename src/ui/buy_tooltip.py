"""The buy button tooltip: hovering a tower's buy button shows its name and
one line each for what it's good and bad at.

The tooltip's objects are declared in config/panels.yaml (`buy_tooltip_*` on
the game panel), so they scale and are styled with the rest of the HUD; the
texts come from the language files (`tower_<type>.name`, `.strength` and
`.weakness` in config/lang). This module fills
them in, widens the background to the longest line, and moves the tooltip
above the hovered button, clamped to the screen. Right of the name it draws the
keycap of the key that picks the tower (ui/keycaps.py, like Settings > KEYS),
which follows a rebind. It's hidden while the HUD is hidden or sliding (Tab),
and takes no clicks or hover itself. Unlike the other HUD buttons' tooltips
(ui/hud_tooltips.py) it shows at once, with no delay.
"""

import pygame
from pygamine import ALPHA_BLIT, PanelManager

from pygamine.util.localization import tr
from app.key_bindings import TOWER_ACTIONS, KeyBindings
from app.key_caps import cap_for
from ui.hud_slide import BUY_BUTTONS
from ui.keycaps import TOOLTIP_SCALE, KeycapRenderer

BG = "buy_tooltip_bg"
TEXTS = (
    "buy_tooltip_title_text",
    "buy_tooltip_strength_label",
    "buy_tooltip_weakness_label",
    "buy_tooltip_strength_text",
    "buy_tooltip_weakness_text",
)
BUY_TOOLTIP_OBJECTS = (BG, *TEXTS)
GAP = 8  # px between the tooltip and the top of the tower bar, at ui_scale 1
KEY_GAP = 16  # px between the name and its keycap, at ui_scale 1


class BuyTooltip:
    """Shows a tower's tooltip over its buy button while it's hovered."""

    def __init__(
        self,
        panel_manager: PanelManager,
        canvas: tuple[int, int],
        ui_scale: float,
        key_bindings: KeyBindings,
        font_path: str,
    ) -> None:
        self.tower_type: int | None = None
        self._key_bindings = key_bindings
        self._font_path = font_path
        # Where the keycap of the open tooltip is drawn (screen px).
        self.key_rect: pygame.Rect | None = None
        self.rebind(panel_manager, canvas, ui_scale)
        key_bindings.on_changed(self.refresh)

    def rebind(
        self,
        panel_manager: PanelManager,
        canvas: tuple[int, int],
        ui_scale: float = 1.0,
    ) -> None:
        """Pick up the objects of a freshly (re)built game panel, built at
        `ui_scale` (the HUD's scale; it sizes the gap to the tower bar)."""
        self._gap = round(GAP * ui_scale)
        self._key_gap = round(KEY_GAP * ui_scale)
        self._keycaps = KeycapRenderer(self._font_path, TOOLTIP_SCALE * ui_scale)
        panel = panel_manager["game"]
        self._screen = pygame.Rect((0, 0), canvas)
        self._bg = panel[BG]
        self._texts = [panel[name] for name in TEXTS]
        self._objects = [self._bg, *self._texts]
        self._buttons = [panel[name] for name in BUY_BUTTONS]
        self._bar = panel["tower_panel_bg"]
        # The background color as panels.yaml set it, for re-sizing it.
        self._bg_color = self._bg.images[None].get_at((0, 0))
        # Left padding (the title's offset) is mirrored on the right.
        self._pad = self._texts[0].rect.left - self._bg.rect.left
        for obj in self._objects:
            obj.visible = False  # decorative: never blocks a click or hover
            obj.active = False  # rebuilt objects start shown; re-open below
        shown, self.tower_type = self.tower_type, None
        self.show(shown)

    @property
    def is_open(self) -> bool:
        return self.tower_type is not None

    def update(self, mouse_pos, hud_shown: bool) -> None:
        """Show the hovered buy button's tooltip, or hide it. Buttons that
        slid away with the HUD take no hover, and the tooltip stays hidden
        until the HUD has settled back in place."""
        hovered = None
        if hud_shown:
            for tower_type, button in enumerate(self._buttons, start=1):
                if button.is_mouse_over(mouse_pos):
                    hovered = tower_type
                    break
        self.show(hovered)

    def show(self, tower_type: int | None) -> None:
        """Open the tooltip for `tower_type` above its button, or close it with
        None. Cheap to call every frame: nothing changes when it's the same."""
        if tower_type == self.tower_type:
            return
        self.tower_type = tower_type
        self.key_rect = None
        for obj in self._objects:
            obj.active = tower_type is not None
        if tower_type is None:
            return
        title, _, _, strength, weakness = self._texts
        title.set_text(tr(f"tower_{tower_type}.name"))
        strength.set_text(tr(f"tower_{tower_type}.strength"))
        weakness.set_text(tr(f"tower_{tower_type}.weakness"))
        key = self._key_bindings.key_for(TOWER_ACTIONS[tower_type - 1])
        self._draw_background(self._keycaps.render(cap_for(key, locked=False)))
        self._place(self._buttons[tower_type - 1].rect)

    def refresh(self) -> None:
        """Re-fill the open tooltip after a language change or a rebind."""
        shown, self.tower_type = self.tower_type, None
        self.show(shown)

    def _draw_background(self, cap: pygame.Surface) -> None:
        """A background as wide as the longest line (the name's line with its
        keycap included), with the keycap drawn on it, centered on the name."""
        bg, title = self._bg, self._texts[0]
        cap_rect = cap.get_rect(
            midleft=(title.rect.right + self._key_gap, title.rect.centery)
        )
        right = max(cap_rect.right, *(obj.rect.right for obj in self._texts))
        size = (right - bg.rect.left + self._pad, bg.rect.height)
        surface = pygame.Surface(size, pygame.SRCALPHA)
        surface.fill(self._bg_color)
        self.key_rect = cap_rect
        surface.blit(
            cap, cap_rect.move(-bg.rect.x, -bg.rect.y), special_flags=ALPHA_BLIT
        )
        bg.rect.size = size
        bg.add_surface(None, surface)

    def _place(self, button: pygame.Rect) -> None:
        """Centered above the button, clear of the tower bar (and the 1-4
        badges on it), clamped to the screen."""
        bg = self._bg.rect
        target = bg.copy()
        target.centerx = button.centerx
        target.bottom = min(button.top, self._bar.rect.top) - self._gap
        target.clamp_ip(self._screen)
        dx, dy = target.x - bg.x, target.y - bg.y
        for obj in self._objects:
            obj.rect.move_ip(dx, dy)
        assert self.key_rect is not None
        self.key_rect.move_ip(dx, dy)
