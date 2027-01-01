import logging
import random
from collections.abc import Callable
from typing import override

import pygame
from pygame import Rect

from app.game_events import GameEventsMixin
from app.skill_events import SkillEventsMixin
from app.frame_rate import DEFAULT as DEFAULT_FRAME_RATE
from app import ui_steps
from app.frame_rate import FrameRate, FrameRateOptions, is_valid
from app.game_save import GameSaveMixin
from app.area_events import AreaEventsMixin
from app.key_bindings import SAVE_KEY, KeyBindings
from app.menu_actions import BACK, ActionMenu, HeldKeys, action_of
from app.play_page import PlayPage
from app.save_slots import SaveSlots
from app.select_all_key import SelectAllKey
from app.settings_screen import SettingsScreen
from app.settings_tabs import close_hidden_rows, TOGGLE_SETTINGS
from app.volume_settings import VOLUME_SETTINGS, saved_volume
from app import keyboard_camera
from app.camera_settings import SPEED_SETTINGS, clamp_percent, saved_speed
from pygamine import ALPHA_BLIT
from pygamine import Application
from pygamine import AssetManager
from pygamine import Mouse
from pygamine import PanelManager
from pygamine import PanelLoader

from pygamine import (
    make_factory,
    make_text_factory,
    make_animated_factory,
    make_slider_factory,
    make_scrolling_panel_factory,
)
from util.config_loader import (
    LANG_DIR,
    gameplay_settings,
    hud_settings,
    load_settings,
    load_air_strike_config,
    load_tower_config,
)
from pygamine import Camera
from pygamine import VersionLabelStyle
from pygamine import logs
from pygamine import packaged_data_dir
from pygamine.util.localization import DEFAULT_LANGUAGE, localization
from pygamine import web
from util.paths import resource_path
from util.session_log import GAME_NAME
from util.constants import (
    TILE_SIZE,
    TICK_MS,
    MAX_FRAME_MS,
    WIN_WAVE,
)

logger = logging.getLogger(__name__)

# At most this many copies of one sound at a time. The three towers' shots then
# take at most 12 of the 16 channels: many towers firing can't drown out the rest.
MAX_COPIES_PER_SOUND = 4
# A mouse press this soon after the window regains focus after a focus-loss
# pause is the click that refocused it, and is dropped. Later ones are the
# player's (the focus may have come back without a click at all).
REFOCUS_CLICK_WINDOW_MS = 250
# The window and taskbar icon: the game icon at a small size.
WINDOW_ICON = resource_path("assets", "images", "icon", "icon_64.png")
from pygamine import Debug
from pygamine import SplashScreen, standard_splash_media
from pygamine import SaveStore
from pygamine import GameAudio
from gameplay.combat.shots import is_over_map
from gameplay.combat.enemy import Enemy
from ui.game_cursor import FIXED_KEY, GameCursor
from ui.fps_counter import FpsCounter
from ui.game_hud import GameHUD
from ui.hud_slide import PLACEMENT_HIDDEN, HudSlide
from ui.skill_bar import SkillBar
from ui.strike_aim import StrikeAim
from ui.path_arrows import FLIGHT_COLOR, PathArrows
from ui.bomb_impact_feedback import BombImpactFeedback, ExplosionFrames
from ui.death_feedback import DeathFeedback
from ui.hit_feedback import HitFeedback
from ui.debug_borders import count_lines, draw_world_borders
from ui.range_area import RangeArea
from ui.shot_smoke import ShotSmoke
from ui.kill_feedback import KillFeedback
from ui.spend_feedback import SpendFeedback
from ui.life_lost_feedback import LifeLostFeedback
from ui.place_sell_feedback import PlaceSellFeedback
from ui.buy_tooltip import BuyTooltip
from ui.hud_tooltips import HudTooltips
from ui.enemy_hp_label import EnemyHpLabel
from ui.tower_info import TowerInfoPanel
from ui.obstacle_info import ObstacleInfoPanel
from ui.area_menu import AreaMenu, area_factories
from ui.area_overlay import AreaOverlay
from ui.placement_overlay import PlacementOverlay
from ui.overlay_panel import (
    GAMEOVER_POPUP_OBJECTS,
    PAUSE_PANEL_OBJECTS,
    SELL_ALL_OBJECTS,
    VICTORY_POPUP_OBJECTS,
    GAMEOVER_BUTTONS,
    PAUSE_BUTTONS,
    SELL_ALL_BUTTONS,
    VICTORY_BUTTONS,
    OverlayPanel,
)
from ui.keycaps import KeycapRenderer, make_key_caps_factory
from ui.dark_widgets import block, dark_factories
from ui.settings_backdrop import (
    make_settings_backdrop_factory,
    make_settings_tab_factory,
)
from domain.game_state import GameState
from pygamine import Transform
from gameplay.area import AreaRules
from gameplay.flight_line import check_min_length, random_flight_line
from gameplay.tilemap import Tilemap
from gameplay.combat.tower_placement import TowerPlacementController
from gameplay.air_strike import AirStrikeControl
from gameplay.towers import PLANE_TYPE, BaseTower, PlaneTower, TowerFactory
from gameplay.combat.wave_manager import PLANE_WAVES, WaveManager
from gameplay.battle import BattleSimulation
from gameplay.menu_demo import MenuDemo

# The objects that keep to the screen's top-left corner when the UI shrinks (the
# music button, the counters, the tower info panel) are children of this one
# invisible object (`size: WINDOW` at [0, 0]) in each of these panels in
# config/panels.yaml: the loader scales a child's inset from its parent's origin,
# where it would remap a window-parented object about the screen's center and
# let it drift away from the corner.
CORNER_ANCHOR = "ui_corner"
MUSIC_BUTTON = "music_toggle_button"
CORNER_PANELS = ("main_menu", "play_menu", "credits", "settings", "game")


def _seeded_rng(seed: int | None) -> Callable[[], random.Random | None]:
    """`seed` makes every random choice repeatable (the menu demo's runs, the
    place/sell and kill effects): the README capture script uses it. Each call
    of the result gives the next effect its own seeded generator, in call
    order; None (the game) leaves them unseeded."""
    seeds = random.Random(seed) if seed is not None else None

    def rng() -> random.Random | None:
        return random.Random(seeds.getrandbits(64)) if seeds else None

    return rng


class _PanelLoader(PanelLoader):
    """The panel loader, with the text padding scaled like everything else
    (pygamine's loader scales only size, font size, speed and position) and the
    browser's Settings layout: the rows the web hides (Window size, Frame rate,
    Skip intro) leave no gap."""

    @override
    def _preprocess(self, data: dict) -> None:
        super()._preprocess(data)  # templates and layouts are resolved now
        for panel_def in data["panels"].values():
            for obj_def in panel_def.get("objects", {}).values():
                if "padding" in obj_def:
                    obj_def["padding"] = ui_steps.scale_padding(
                        obj_def["padding"], self.scale
                    )
        close_hidden_rows(data["panels"]["settings"]["objects"])


class Game(
    GameEventsMixin,
    AreaEventsMixin,
    SkillEventsMixin,
    GameSaveMixin,
    BattleSimulation,
    Application,
):
    """Top-level orchestrator.

    Responsibilities: wiring subsystems, routing input per panel,
    and running the update/draw pipeline. The battle itself (ticking towers,
    enemies and waves, and drawing them) is BattleSimulation's, shared with
    the main menu's live background.
    """

    # ── construction ──────────────────────────────────────────────────────────

    @staticmethod
    def _make_store(name: str) -> SaveStore:
        """A SaveStore in the packaged build's user-data folder, or SaveStore's own default
        (cwd-relative `saves/`) from source and in the browser."""
        directory = packaged_data_dir(GAME_NAME, "saves")
        return (
            SaveStore(name)
            if directory is None
            else SaveStore(name, directory=directory)
        )

    def __init__(self, seed: int | None = None):
        # The order of these steps matters; each is a consecutive part of the
        # construction. The resize guard is first; the settings are read before
        # the engine starts (it needs the window's); the GameState's money and
        # level listeners are registered by the HUD (`_build_hud`), then the
        # HUD slide's, then the spend listener (`_build_feedback_and_demo`); and
        # `rng()` is called in a fixed order (place/sell effects, hit effects,
        # kill effects, menu demo) so a seeded run repeats exactly (the README
        # capture script relies on it).
        rng = _seeded_rng(seed)
        # What each new run's line for the enemy planes is drawn from. The simulator
        # and the play-test save put their own here.
        self.flight_rng = random.Random(seed)

        # Guards on_canvas_resized() firing while Application.__init__ (called
        # below) sets up the very first display mode -- game_area/camera/
        # panel_manager don't exist yet at that point. Flipped True once the
        # rest of this constructor has finished building them.
        self._construction_complete = False

        saved_settings = self._load_settings()
        self._apply_saved_settings(saved_settings)
        self._init_run_settings(saved_settings)
        self._start_engine(saved_settings)
        self._load_key_bindings(saved_settings)
        self.select_all_key = SelectAllKey()
        self._load_frame_rate(saved_settings)
        self._load_ui_scale(saved_settings)
        self._build_world()
        self._build_panels()
        self._build_audio(saved_settings)
        self._build_hud()
        self._build_feedback(rng)
        self._build_tower_controller(saved_settings)
        self._build_skill()
        self._build_hud_extras()
        self._build_feedback_and_demo(rng)
        self._build_settings_and_handlers()
        self._construction_complete = True

    def _load_settings(self) -> dict:
        """config/settings.yaml, the shipped defaults kept for "reset to
        defaults", and the player's saved settings file (returned)."""
        self.settings = load_settings()
        gameplay = gameplay_settings(self.settings)
        camera = self.settings["camera"]
        audio = self.settings["audio"]
        self._default_audio_settings = dict(audio)  # kept for "reset to defaults"
        self._default_auto_pause = bool(gameplay.get("auto_pause_between_waves", False))
        self._default_keep_placing = bool(gameplay.get("keep_placing", False))
        self._default_toggles = {key: bool(gameplay[key]) for key in TOGGLE_SETTINGS}
        # The camera speeds (percent): missing or broken values load the shipped
        # default; out-of-range ones are clamped and rounded to a step.
        self._default_camera_speeds = {
            setting.key: clamp_percent(camera[setting.key])
            for setting in SPEED_SETTINGS
        }

        self.settings_store = self._make_store("settings")
        return self.settings_store.load()

    def _apply_saved_settings(self, saved_settings: dict) -> None:
        """The saved language, volumes, camera speeds, auto-pause and toggles
        (a missing or broken value loads the shipped default)."""
        audio = self.settings["audio"]
        # The language tables, and the saved language (English if there is
        # none or it isn't available: a hand-edited file, a removed language).
        localization.load(LANG_DIR)
        saved_language = saved_settings.get("language")
        localization.set_language(
            saved_language
            if isinstance(saved_language, str)
            and saved_language in localization.languages()
            else DEFAULT_LANGUAGE
        )
        # Missing (e.g. master in old settings files) or broken values load
        # at the shipped default; out-of-range ones are clamped to 0-1.
        for volume in VOLUME_SETTINGS:
            audio[volume.key] = saved_volume(
                saved_settings, volume.key, audio[volume.key]
            )

        self.camera_speeds: dict[str, int] = {
            key: saved_speed(saved_settings, key, default)
            for key, default in self._default_camera_speeds.items()
        }
        # 100% of the Scroll speed: camera.speed in config/settings.yaml.
        self._camera_base_speed = self.settings["camera"]["speed"]

        # Pause the run as each wave is cleared (the HUD's hourglass toggle).
        # A global setting: old settings files without it load as off.
        self.auto_pause: bool = bool(
            saved_settings.get("auto_pause_between_waves", self._default_auto_pause)
        )

        # The ON/OFF settings (TOGGLE_SETTINGS). Old settings files without
        # them load at the shipped default.
        self.toggles: dict[str, bool] = {
            key: bool(saved_settings.get(key, default))
            for key, default in self._default_toggles.items()
        }

    def _init_run_settings(self, saved_settings: dict) -> None:
        """Window focus state, the save file and the new-run values."""
        # Window focus (pause on focus loss, no edge scroll while unfocused):
        # `_window_focused` follows pygame.key.get_focused() every update();
        # a focus-lost event only marks `_focus_lost_pending`, acted on in
        # update() if the window is still unfocused (see _sync_focus).
        self._window_focused = True  # read from the real window below
        self._focus_lost_pending = False
        self._paused_by_focus_loss = False
        # Wall-clock ms until which a press is the refocusing click (dropped);
        # None: nothing to drop.
        self._swallow_press_until: int | None = None
        self._swallow_release = False
        # Menu keys whose release still counts (see _note_place).
        self._held_keys = HeldKeys()
        self._panel_builds = 0

        gameplay = gameplay_settings(self.settings)
        self.save_slots = SaveSlots(self._make_store)
        self.save_store = self.save_slots.active_store  # the active slot's
        self._starting_money = gameplay["starting_money"]
        self._starting_lives = gameplay["starting_lives"]
        # panels.yaml's positions/sizes/font sizes are authored for this
        # resolution; _load_panel_layout() shrinks (never grows) UI chrome
        # by the same factor the canvas falls short of it, so buttons/panels
        # stay fully on-screen at smaller windows instead of overflowing.
        self._authored_ui_size = tuple(self.settings["window"]["size"])

    def _start_engine(self, saved_settings: dict) -> None:
        """Application.__init__ (the first display mode), then the saved window
        mode and size."""
        window = self.settings["window"]
        # The engine sets the window icon (before the first set_mode, after the DPI call);
        # the browser has no window icon, so it skips it.
        super().__init__(
            tuple(window["size"]),
            window["title"],
            window["fps"],
            Mouse(TILE_SIZE),
            window_icon=WINDOW_ICON,
        )
        if not web.is_web():  # the browser has no window modes or sizes to restore
            self.restore_window_settings(saved_settings)
        if web.is_web():
            web.watch_focus()
        self._window_focused = self._read_window_focus()  # the display exists now

    def _load_key_bindings(self, saved_settings: dict) -> None:
        """The keyboard actions and their keys: the saved ones, or the defaults
        for a missing, old or broken entry. After the engine has started
        (pygame must be initialized for the key names)."""
        self.key_bindings = KeyBindings()
        self.key_bindings.load(saved_settings.get(SAVE_KEY))

    def _load_frame_rate(self, saved_settings: dict) -> None:
        """The frame cap: the saved choice (a missing or invalid one loads the
        default, which follows the screen), applied at once; the screen's
        refresh rate is read again on a window mode change and when Settings opens."""
        self._fallback_fps = int(self.settings["window"]["fps"])
        self.frame_rate_options = FrameRateOptions(
            self.refresh_rate(), self._fallback_fps
        )
        saved_frame_rate = saved_settings.get("frame_rate")
        self.frame_rate: FrameRate = DEFAULT_FRAME_RATE
        if is_valid(saved_frame_rate):
            self.frame_rate = saved_frame_rate
        self._apply_frame_rate()

    def _load_ui_scale(self, saved_settings: dict) -> None:
        """The UI scale step (Settings > DISPLAY): a missing or invalid saved value
        loads the default. Read before the panels are built, which use it."""
        saved_step = saved_settings.get("ui_scale")
        # `ui_scale_step` is the step the player *chose* (the row shows and saves it);
        # the panels are built at `_applied_ui_step`, which catches up after the
        # last click on the row (see `choose_ui_scale`).
        self.ui_scale_step: ui_steps.UiScaleStep = ui_steps.default_step()
        self._applied_ui_step = self.ui_scale_step
        self._ui_scale_wait_ms: float | None = None  # None: nothing pending
        self._held_buttons: set[int] = set()  # mouse buttons currently down
        # What the settings file holds (`save_settings`); None until Settings
        # first opens (`note_saved_settings`).
        self._saved_settings: dict | None = None
        # The right button press being held has panned the map (a drag): its
        # release is then no right-click, unless the press was a quick one
        # (GameEventsMixin._pass_to_camera). Set when a camera event leaves the
        # camera dragging, cleared by the next right press and by every right
        # release (handle_event), wherever that release went.
        self._right_dragged = False
        # The world point at the viewport's center when the drag began.
        self._drag_start_center = pygame.Vector2()
        if ui_steps.is_valid(saved_step):
            self.ui_scale_step = saved_step

    def _build_world(self) -> None:
        """The run's state, the map and the camera."""
        camera = self.settings["camera"]
        gameplay = gameplay_settings(self.settings)
        self.towers: list[BaseTower] = []
        self.enemies: list[Enemy] = []
        self.wave_manager: WaveManager | None = None

        # The map viewport is the whole canvas. self.size is the canvas as
        # restored from the saved window settings above -- on_canvas_resized()
        # is skipped during construction, so this is the only place a saved
        # non-default size reaches the viewport at startup.
        self.game_area = Rect(0, 0, *self.size)
        self.game_state = GameState(
            start_money=gameplay["starting_money"],
            start_lives=gameplay["starting_lives"],
        )
        self._last_frame_ticks: int | None = None  # wall clock of the previous update()
        self._tick_backlog_ms = 0.0  # real time not yet simulated as whole ticks
        self.assets = AssetManager()
        self.tower_config = load_tower_config()
        self.strike_config = load_air_strike_config()
        self.tilemap = Tilemap("assets/maps/tiled_tilemap.tmx")
        self.camera = Camera(
            self.game_area,
            self.tilemap.map_width,
            self.tilemap.map_height,
            scroll_rect=Rect(0, 0, *self.size),
            edge_scroll_zone=camera["edge_scroll_zone"],
            speed=camera["speed"],
            zoom_step=camera["zoom_step"],
            zoom_min=camera["zoom_min"],
            zoom_max=camera["zoom_max"],
        )
        self._apply_camera_settings()
        check_min_length(
            PLANE_WAVES.min_line, (self.tilemap.map_width, self.tilemap.map_height)
        )
        self.path_arrows = PathArrows(
            self.tilemap.routes,
            (self.tilemap.map_width, self.tilemap.map_height),
            self._before_first_round,
        )
        self.flight_arrows = PathArrows(
            [],  # the run's line, once one is entered (_enter_run)
            (self.tilemap.map_width, self.tilemap.map_height),
            self._first_planes_due,
            color=FLIGHT_COLOR,
        )

    def _first_planes_due(self) -> bool:
        waves = self.wave_manager  # None until a run is entered
        return waves is not None and waves.first_planes_due

    def _before_first_round(self) -> bool:
        waves = self.wave_manager  # None until a run is entered
        if waves is None or self.game_state.is_started:
            return False
        return not waves.has_begun

    def _build_panels(self) -> None:
        window_transform = Transform((0, 0), self.size)
        self.panel_manager = PanelManager(starting_tab="main_menu")

        self.load_panels(window_transform)
        self.game_cursor = GameCursor(self.mouse, self.assets.image_path)

    def _build_audio(self, saved_settings: dict) -> None:
        audio = self.settings["audio"]
        self.audio = GameAudio(
            str(self.assets.sound_path("bg_music")),
            autoplay=False,
            max_copies_per_sound=MAX_COPIES_PER_SOUND,
        )
        for volume in VOLUME_SETTINGS:
            getattr(self.audio, volume.setter)(audio[volume.key])
        if not saved_settings.get("music_on", True):
            self.audio.pause_music()  # muted last session; kept by show_splash()
        # Whether the background track was ever started (a muted start leaves it
        # off until the player turns the music on, see _toggle_music).
        self._music_started = False

    def _build_hud(self) -> None:
        hud = hud_settings(self.settings)
        self.hud = GameHUD(
            self.game_state,
            self.tower_config,
            self.panel_manager,
            money_style=hud["money_style"],
            roll_ms=hud["money_roll_ms"],
        )

    def _build_feedback(self, rng: Callable[[], random.Random | None]) -> None:
        """The place/sell, bomb impact, hit and death effects."""
        self.place_sell_feedback = PlaceSellFeedback(
            [self.assets.get_image(f"black_smoke_{i}") for i in range(13)],
            self.assets.get_image("coin_sheet"),
            self.audio.play_sfx,
            self.assets.sound_path("tower_placed"),
            self.assets.sound_path("tower_sold"),
            rng=rng(),
        )
        # One explosion animation cache for the bombs and the deaths.
        explosion_frames = ExplosionFrames(self.assets)
        self.bomb_impacts: BombImpactFeedback = BombImpactFeedback(
            self.assets,
            self.audio.play_sfx,
            self.assets.sound_path("bomb_impact"),
            frames=explosion_frames,
            reduce_flashing=self.toggles["reduce_flashing"],
        )
        self.hit_feedback: HitFeedback = HitFeedback(
            rng=rng(), reduce_flashing=self.toggles["reduce_flashing"]
        )
        self.shot_smoke: ShotSmoke = ShotSmoke()
        self.range_area = RangeArea()
        self.death_feedback: DeathFeedback = DeathFeedback(
            self.audio.play_sfx,
            self.assets.sound_path("enemy_destroyed"),
            self.assets.sound_path("heavy_destroyed"),
            frames=explosion_frames,
            reduce_flashing=self.toggles["reduce_flashing"],
        )

    def _build_tower_controller(self, saved_settings: dict) -> None:
        self.tower_controller = TowerPlacementController(
            self.towers,
            self.tower_config,
            self.game_state,
            self.camera,
            self.panel_manager,
            self.tilemap,
            self._make_tower,
            self.game_area,
            self.key_bindings,
            feedback=self.place_sell_feedback,
            enemies=self.enemies,
            on_tower_sold=self._tower_sold,
            on_denied=self._deny_purchase,
        )
        self.placement_overlay = PlacementOverlay(
            self.tower_controller,
            self.assets,
            self.camera,
            self.game_area,
            self.panel_manager,
            self.key_bindings,
            self.tower_config,
            self.game_state,
            ui_scale=self.ui_scale,
        )
        # Keep placing after a placement (the HUD toggle / a Shift press). A
        # global setting: old settings files without it load as off.
        self.keep_placing = bool(
            saved_settings.get("keep_placing", self._default_keep_placing)
        )

    def _make_tower(self, tower_type: int, row: int, col: int) -> BaseTower:
        """A new level-1 tower of `tower_type` on tile (row, col), for a purchase."""
        return TowerFactory.create(
            tower_type,
            row,
            col,
            self.tower_config,
            self.assets,
            self.audio,
            self.tilemap.map_width,
            map_height=self.tilemap.map_height,
        )

    def _make_plane(self, position, angle: int) -> PlaneTower:
        """A plane of an air strike at `position` (world), flying `angle`."""
        plane = TowerFactory.create(
            PLANE_TYPE,
            int(position.y // TILE_SIZE),
            int(position.x // TILE_SIZE),
            self.tower_config,
            self.assets,
            self.audio,
            self.tilemap.map_width,
            level=self.game_state.plane_level,
            map_height=self.tilemap.map_height,
        )
        assert isinstance(plane, PlaneTower)
        plane.record = self.game_state.air_strike
        plane.place(position)
        plane.set_angle(angle)
        return plane

    def _build_skill(self) -> None:
        """The air strike: its rules, its HUD button and panel, and the aiming
        band."""
        self.strike = AirStrikeControl(
            self.game_state,
            self.strike_config,
            self.towers,
            self._make_plane,
            (self.tilemap.map_width, self.tilemap.map_height),
        )
        self.aiming = False
        self._aim_press = False  # the left button is down on the map while aiming
        self.skill_bar = SkillBar(
            self.assets, self.strike, self.key_bindings, self.size, self.ui_scale
        )
        self._lay_out_skill_bar(self.size)
        self.strike_aim = StrikeAim(self.assets, self.strike, self.tilemap)
        self.tower_controller.extra_ui = self._is_over_skill_bar

    def _lay_out_skill_bar(self, canvas: tuple[int, int]) -> None:
        control_panel = self.panel_manager["game"]["control_panel_bg"].rect
        self.skill_bar.layout(canvas, self.ui_scale, control_panel)

    def _is_over_skill_bar(self, mouse_pos: tuple) -> bool:
        return self.skill_bar.is_over(mouse_pos)

    def _build_hud_extras(self) -> None:
        """The enemy HP label, the version label's style, the HUD's slide and
        the tower info and pause panels."""
        self.enemy_hp_label = EnemyHpLabel(self.assets.font_path("anton"))
        # The version in the menus' bottom-right corner (drawn in draw(), never
        # in a battle); the Settings toggle turns it on and off.
        # White at full opacity: the menus show the demo map, a mid-tone one even
        # under the dark overlay, and the engine's default (light gray, opacity
        # 110) came out near 2:1 on it. Pure white is the most any color can do
        # (about 4.8:1 on the brightest frames, tested in test_version_label.py).
        self.version_label.style = VersionLabelStyle(
            font_file=str(self.assets.font_path("fira_sans")),
            color=(255, 255, 255),
            opacity=255,
        )
        self.version_label.enabled = self.toggles["version_label"]
        self.hud_slide = HudSlide(
            self.panel_manager,
            self.size,
            self.game_state,
            self.ui_scale,
            extra={"skill": (self.skill_bar,)},
        )
        self.tower_info = TowerInfoPanel(self.panel_manager, self.game_state)
        self.obstacle_info = ObstacleInfoPanel(self.panel_manager, self.game_state)
        self._build_area_selection()
        self.pause_panel = self._popup(PAUSE_PANEL_OBJECTS, PAUSE_BUTTONS)
        self.victory_panel = self._popup(VICTORY_POPUP_OBJECTS, VICTORY_BUTTONS)
        self.game_over_panel = self._popup(GAMEOVER_POPUP_OBJECTS, GAMEOVER_BUTTONS)
        self.sell_question = self._popup(SELL_ALL_OBJECTS, SELL_ALL_BUTTONS)
        self._resume_on_unpause = False  # was the run going when the menu opened?
        self._shown: tuple | None = None  # page and popup, see _note_place
        self.itch_url = self.settings["links"]["itch_page"]
        # Web: Reset wants windowed but a fullscreen request was still pending
        # (the engine ignores calls meanwhile); update() asks again once it settles.
        self._web_windowed_wanted = False
        self._build_tooltips()

    def _build_area_selection(self) -> None:
        """The area selection (#294): its rules, menu and marks on the map. Its
        input is app.area_events'."""
        self.area_rules = AreaRules(
            self.game_state,
            self.towers,
            self.tilemap,
            self.tower_config,
            self.tower_controller,
            self._obstacles_cleared,
        )
        self.area_menu = AreaMenu(self.panel_manager, self.key_bindings)
        self.area_overlay = AreaOverlay(self.assets, self.tilemap, self.ui_scale)

    def _popup(self, names: tuple, buttons: tuple) -> OverlayPanel:
        return OverlayPanel(self.panel_manager, names, buttons, self.menu_controller)

    def _build_tooltips(self) -> None:
        """The HUD buttons' tooltips: the towers', the control panel's and the
        tower info panel's."""
        bold = str(self.assets.font_path("fira_sans_bold"))
        self.buy_tooltip = BuyTooltip(
            self.panel_manager, self.size, self.ui_scale, self.key_bindings, bold
        )
        self.hud_tooltips = HudTooltips(
            self.panel_manager,
            self.size,
            self.ui_scale,
            game_state=self.game_state,
            key_bindings=self.key_bindings,
            mouse=self.mouse,
            font_path=bold,
            selected_tower=self._selected_tower,
            skill_bar=self.skill_bar,
        )

    def _build_feedback_and_demo(self, rng: Callable[[], random.Random | None]) -> None:
        """The kill, spend and life-lost effects, the menu demo and the splash."""
        self.kill_feedback = KillFeedback(
            self.assets.get_image("coin_sheet"),
            self.assets.font_path("fira_sans_bold"),
            rng=rng(),
        )
        self.hud.pending_money = lambda: self.kill_feedback.pending_money
        self.hud.wreck_prices = lambda: [t.repair_price for t in self._repair_scope()]
        # Coins spent (a tower bought or upgraded, the air strike): one hook
        # for the red "-$N" and the counter's tint.
        self.spend_feedback = SpendFeedback(
            self.assets.font_path("fira_sans_bold"), self.ui_scale
        )
        self.fps_counter = FpsCounter(
            self.assets.font_path("fira_sans_bold"), self.ui_scale
        )
        self.game_state.add_spend_listener(self._on_money_spent)
        self.set_reduce_flashing(self.toggles["reduce_flashing"])
        self.life_lost_feedback = LifeLostFeedback(
            self.assets.sound_path("life_lost"), self.audio.effective_sfx_volume
        )

        # Behind the menus: a battle playing itself, in a world of its own.
        self.menu_demo = MenuDemo(
            self.tilemap.pristine_copy(),  # clearing in a run leaves it alone
            self.assets,
            self.tower_config,
            self.size,
            rng=rng(),
            reduce_flashing=self.toggles["reduce_flashing"],
        )
        self.menu_overlay = pygame.Surface(self.size, pygame.SRCALPHA)
        self.menu_overlay.fill((0, 0, 0, 120))
        # "Skip intro": no splash is set up, so run() goes straight to the menu.
        # The web build never shows it (its clip plays from a thread and its
        # loop blocks the browser); whether it should is the owner's call, #186.
        self.splash = (
            None
            if self.toggles["skip_intro"] or web.is_web()
            else SplashScreen(standard_splash_media(self.audio), skip_completely=True)
        )

    def _build_settings_and_handlers(self) -> None:
        """The wave manager, the Settings page, the per-panel event handlers
        and the keyboard controllers over the finished panels."""
        self._init_wave_manager()

        self.click_sound_path = self.assets.sound_path("click")
        self.settings_screen = SettingsScreen(self)
        self.play_page = PlayPage(self)
        self.handlers = {
            "main_menu": self._handle_main_menu_event,
            "play_menu": self.play_page.handle_event,
            "credits": self._handle_credits_event,
            "settings": self.settings_screen.handle_event,
            "thanks": self._handle_thanks_event,
            "game": self._handle_game_event,
        }
        self.settings_screen.bind()
        self._refresh_auto_pause_button()
        self._build_menu_controllers()
        self.settings_screen.build_controller()
        self._show_path_entrance()

    @override
    def show_splash(self) -> None:
        # Read before the splash: it plays its clip through this same
        # GameAudio, and play_music()/stop_music() clear the paused flag.
        muted = self.audio.is_music_paused
        try:
            super().show_splash()
        except SystemExit:
            # The window was closed during the splash: the engine quits without
            # ending the log session, and the next start would report a crash.
            logs.end_session()
            raise
        if muted:  # the music toggle was off when the settings were saved
            # The track is not started at all: in the browser a track starts
            # asynchronously, so a pause right after play() came first and was
            # lost, and the music played while the button showed it off (#255).
            # The splash's own play/stop cleared the flag; set it again.
            self.audio.pause_music()
        else:
            self._start_music()
        self.refresh_music_toggles()  # icons and labels follow the audio

    def _start_music(self) -> None:
        """Starts the background track (looped, playing)."""
        self.audio.play_music(str(self.assets.sound_path("bg_music")))
        self._music_started = True

    def menu_controller(self, buttons: list) -> ActionMenu:
        """Keyboard navigation over `buttons` with the menus' switch sounds."""
        return ActionMenu(
            buttons,
            self.audio,
            self.assets.sound_path("switch_up"),
            self.assets.sound_path("switch_down"),
        )

    def _build_menu_controllers(self) -> None:
        """(Re-)builds the menus' keyboard-nav controllers from the current panel
        objects -- they hold direct button references, so a canvas resize
        (which rebuilds those objects) must rebuild these too. Settings' own
        is `SettingsScreen.build_controller()`."""
        # The first is focused to begin with.
        stops = {
            "main_menu": ("play", "settings", "credits", "exit", MUSIC_BUTTON),
            "credits": ("back", MUSIC_BUTTON),
            "thanks": ("thanks_rate", "thanks_back"),
        }
        self.menu_controllers = {
            panel: self.menu_controller([self.panel_manager[panel][n] for n in names])
            for panel, names in stops.items()
        }
        self.play_page.bind()

    def load_panels(self, window_transform) -> None:
        self.assets.load_manifest("config/assets.yaml")
        missing = self.assets.validate()
        if missing:
            raise RuntimeError("Missing assets:\n" + "\n".join(missing))
        self._load_panel_layout(window_transform)

    def _load_panel_layout(self, window_transform) -> None:
        """The YAML-parsing half of load_panels(), split out so a canvas
        resize can re-run just this part (positions/sizes depend on the
        window_transform passed in) without re-parsing config/assets.yaml."""
        loader = _PanelLoader(self.panel_manager, window_transform, self.assets)
        loader.authored_size = self._authored_ui_size
        fit = min(
            1.0,
            window_transform.width / self._authored_ui_size[0],
            window_transform.height / self._authored_ui_size[1],
        )
        # The shrink to the canvas, times the chosen UI scale (Settings > DISPLAY).
        # Every rebuild uses the chosen step, so one for another reason (a window
        # resize, F11) also settles a resize that was still waiting.
        self._applied_ui_step = self.ui_scale_step
        self._ui_scale_wait_ms = None
        loader.scale = max(
            ui_steps.MIN_SCALE, fit * ui_steps.factor(self.ui_scale_step)
        )
        self.ui_scale = loader.scale  # the UI chrome's size relative to the layout
        self._panel_builds += 1  # a held key's press was on the old objects
        self.version_label.ui_scale = self.ui_scale
        loader.register("object", make_factory(self.assets), default=True)
        loader.register("text", make_text_factory(self.assets))
        loader.register("animated", make_animated_factory(self.assets))
        loader.register("slider", make_slider_factory(self.assets))
        loader.register("scrolling_panel", make_scrolling_panel_factory(self.assets))
        loader.register(
            "settings_backdrop", make_settings_backdrop_factory(loader.scale)
        )
        loader.register("settings_tab", make_settings_tab_factory())
        for type_name, factory in dark_factories(
            loader.scale, self.assets.image_path
        ).items():
            loader.register(type_name, factory)
        for type_name, factory in area_factories(self.assets, loader.scale).items():
            loader.register(type_name, factory)
        loader.register(
            "key_caps",
            make_key_caps_factory(
                KeycapRenderer(
                    str(self.assets.font_path("fira_sans_bold")), loader.scale
                ),
                lambda action, part: self.settings_screen.key_caps(action, part),
                lambda name: self.panel_manager["settings"][name].rect,
            ),
        )

        loader.load("config/panels.yaml")
        for name in CORNER_PANELS:
            # The anchor has done its job (its children are placed): collapse it
            # to a point so nothing treats it as a window-sized object (a click,
            # the HUD's over-the-UI test, the cursor, the debug outlines).
            self.panel_manager[name][CORNER_ANCHOR].rect.size = (0, 0)
        self.panel_manager["game"]["victory_subtitle_text"].set_params(wave=WIN_WAVE)
        self._bind_popup_objects()

    def _bind_popup_objects(self) -> None:
        """Single source of truth for what draws last on the game panel: the
        pause, victory and game over popups and the Sell all question (the panels are rebuilt on every
        canvas resize, so this re-runs from _load_panel_layout). Any new modal
        on the game panel must be added here, or the run's effects draw over it."""
        panel = self.panel_manager["game"]
        names = (
            *PAUSE_PANEL_OBJECTS,
            *VICTORY_POPUP_OBJECTS,
            *GAMEOVER_POPUP_OBJECTS,
            *SELL_ALL_OBJECTS,
        )
        self._popup_object_ids = {id(panel[name]) for name in names}

    def _apply_frame_rate(self) -> None:
        """Reads the screen's refresh rate again (it changes with the window
        mode and the monitor), then applies the cap the current choice means on
        this screen. The stored choice itself is never changed here (a number the
        player picked survives a visit to another monitor). The row's text is the
        caller's job (`update_frame_rate()`), as the panels may not exist yet."""
        refresh = self.refresh_rate()
        if refresh != self.frame_rate_options.refresh_rate:
            self.frame_rate_options = FrameRateOptions(refresh, self._fallback_fps)
        options = self.frame_rate_options
        self.set_fps_limit(options.entry(self.frame_rate).cap)

    def update_frame_rate(self) -> None:
        """`_apply_frame_rate()` and the row's text."""
        self._apply_frame_rate()
        self.settings_screen.refresh_frame_rate_label()

    def set_frame_rate(self, choice: FrameRate) -> None:
        """Picks a Frame rate entry (one of `frame_rate_options.entries`)."""
        assert is_valid(choice), choice
        self.frame_rate = choice
        self.update_frame_rate()

    def _set_ui_scale(self, step: ui_steps.UiScaleStep) -> None:
        """Picks a UI scale step (one of `ui_steps.STEPS`) and applies it at once:
        every panel is rebuilt at the new scale through the same path a canvas
        resize takes (`_reflow_panels`), which keeps the open Settings tab, the
        keyboard focus and the run. Nothing waits (Reset, tests); the row uses
        `choose_ui_scale`."""
        assert ui_steps.is_valid(step), step
        self.ui_scale_step = step
        self._ui_scale_wait_ms = None
        self.apply_ui_scale()

    def apply_ui_scale(self) -> None:
        """Rebuilds the panels if they aren't at the chosen step yet."""
        self._ui_scale_wait_ms = None
        if self._applied_ui_step != self.ui_scale_step:
            self._reflow_panels(self.size)

    def choose_ui_scale(self, step: ui_steps.UiScaleStep) -> None:
        """The UI scale row's click: the row shows (and the page saves) the chosen
        step at once, but the panels are rebuilt `ui_steps.APPLY_DELAY_MS` after the
        *last* choice (`_tick_ui_scale`), so the `>` under the mouse can be clicked
        again where it is. Each choice restarts the wait; choosing the step the
        panels already have leaves nothing to rebuild."""
        assert ui_steps.is_valid(step), step
        self.ui_scale_step = step
        self.settings_screen.refresh_ui_scale_label()
        self._ui_scale_wait_ms = (
            None if step == self._applied_ui_step else float(ui_steps.APPLY_DELAY_MS)
        )

    @property
    def left_button_down(self) -> bool:
        """The left button is down: a slider may be dragging. Needs both the
        press record (`_held_buttons`) and the real state (`get_pressed()`), so a
        release that never arrived (the button let go outside the window) can't
        leave it "down" for good."""
        return 1 in self._held_buttons and pygame.mouse.get_pressed()[0]

    def _tick_ui_scale(self, frame_ms: float) -> None:
        """Called every frame with the measured frame time: counts the wait down
        and rebuilds when it is over and no mouse button is down (a press and its
        release must land on the same layout). A pending rebuild is also applied
        at once once Settings is no longer the open page, by any route."""
        if self._ui_scale_wait_ms is None:
            return
        if self.panel_manager.current_panel != "settings":
            self.apply_ui_scale()
            return
        self._ui_scale_wait_ms = max(0.0, self._ui_scale_wait_ms - frame_ms)
        if self._ui_scale_wait_ms == 0.0 and not self._held_buttons:
            self.apply_ui_scale()

    def set_language(self, code: str) -> None:
        """Switches the language at once: every key-driven text re-renders
        (pygamine), then the texts the game formats itself are rebuilt. Saved
        with the other settings. Raises KeyError, changing nothing, for an
        unknown code. Always switch through here, not localization alone, so
        the texts built in code follow."""
        localization.set_language(code)
        self._refresh_language_texts()

    def _refresh_language_texts(self) -> None:
        """Re-sets every text the game builds in code, in the current language."""
        self.settings_screen.refresh_language()
        self.play_page.refresh()
        self.refresh_music_toggles()
        self._refresh_game_language_texts()

    def _refresh_game_language_texts(self) -> None:
        """The in-run texts built in code: HUD, tower panel, open tooltip."""
        self.hud.refresh_language()
        self.tower_info.show(self.tower_info.tower)
        self.obstacle_info.show(self.obstacle_info.obstacle)
        self.buy_tooltip.refresh()

    def set_camera_speed(self, key: str, percent: int) -> None:
        """Sets the Scroll speed or Drag speed (`key`: one of SPEED_SETTINGS) to
        `percent` (25-200 in steps of 5), applied at once. Raises ValueError,
        changing nothing, for any other value."""
        if key not in self.camera_speeds or clamp_percent(percent) != percent:
            raise ValueError(f"invalid camera speed {key!r}: {percent!r}")
        self.camera_speeds[key] = percent
        self._apply_camera_settings()

    def _apply_camera_settings(self) -> None:
        """Hands the CONTROLS settings to the camera: edge scroll and right-drag
        pan on or off, the scroll speed (a share of `camera.speed`, which the
        edge scroll and the keyboard both use) and the drag factor (1.0 = the
        map follows the mouse 1:1). Turning drag pan off ends a drag in progress."""
        self.camera.edge_scroll_enabled = self.toggles["edge_scroll"]
        self.camera.drag_pan_enabled = self.toggles["drag_pan"]
        self.camera.speed = (
            self._camera_base_speed * self.camera_speeds["scroll_speed"] / 100
        )
        self.camera.drag_pan_sensitivity = self.camera_speeds["drag_speed"] / 100

    # ── settings persistence ─────────────────────────────────────────────────
    #
    # Window mode/resolution persistence itself lives in Application now
    # (restore_window_settings/window_settings/reset_window_settings) --
    # these just merge that with this project's own audio settings.

    @property
    def keep_placing(self) -> bool:
        """The keep-placing toggle, held by the placement controller."""
        return self.tower_controller.keep_placing

    @keep_placing.setter
    def keep_placing(self, on: bool) -> None:
        self.tower_controller.keep_placing = on
        self._refresh_keep_placing_button()

    def set_toggle(self, key: str, on: bool) -> None:
        """Sets the ON/OFF setting `key` (one of TOGGLE_SETTINGS). Reduce
        flashing reaches the game's and the menu demo's feedback at once;
        the version label shows or hides at once; Skip intro is only read at
        the next launch."""
        assert key in self.toggles, key
        self.toggles[key] = on
        if key == "reduce_flashing":
            self.set_reduce_flashing(on)
            self.menu_demo.set_reduce_flashing(on)
        elif key == "version_label":
            self.version_label.enabled = on
        elif key in ("edge_scroll", "drag_pan"):
            self._apply_camera_settings()
        self.settings_screen.refresh_toggle_boxes()

    def settings_snapshot(self) -> dict:
        """Everything the settings file holds, as it is right now."""
        return {
            **({} if web.is_web() else self.window_settings()),
            **{
                volume.key: getattr(self.audio, volume.getter)()
                for volume in VOLUME_SETTINGS
            },
            "music_on": not self.audio.is_music_paused,
            "auto_pause_between_waves": self.auto_pause,
            "keep_placing": self.keep_placing,
            "language": localization.language,
            "frame_rate": self.frame_rate,
            "ui_scale": self.ui_scale_step,
            SAVE_KEY: self.key_bindings.to_dict(),
            **self.toggles,
            **self.camera_speeds,
        }

    def save_settings(self) -> None:
        """Writes the settings file and remembers what it holds."""
        snapshot = self.settings_snapshot()
        logger.info("Saving the settings")
        self.settings_store.save(snapshot)
        self._saved_settings = snapshot

    def save_settings_if_changed(self) -> None:
        """Writes the settings file only if a setting differs from what was last
        saved (or first seen by `note_saved_settings`). The Settings page calls
        this once per frame, so every change is saved once, by any route."""
        if self.settings_snapshot() != self._saved_settings:
            self.save_settings()

    def note_saved_settings(self) -> None:
        """Takes the settings as they are as the saved state (the file was
        loaded from them or written from them), so the next change is the one
        `save_settings_if_changed` sees."""
        self._saved_settings = self.settings_snapshot()

    def _request_web_windowed(self) -> None:
        """Asks the browser to leave fullscreen. The engine drops the call while
        an earlier request is pending, so keep wanting it until `window_mode`
        says windowed (a refused request leaves the browser windowed too)."""
        self.set_windowed()
        self._web_windowed_wanted = self.window_mode != "windowed"

    def reset_settings(self) -> None:
        """Restores window mode/size, the UI scale, the frame rate, the three volumes, the
        camera checkboxes and speeds, the keys and the language (English)
        to the shipped defaults (not merely the values from the last save), then
        persists immediately (like every other Settings change, see
        `SettingsScreen.update`)."""
        # First, so a window size change below already lays the panels out at it.
        self._set_ui_scale(ui_steps.default_step())
        if web.is_web():
            # No window settings to restore; the default is no fullscreen.
            self._request_web_windowed()
        else:
            self.reset_window_settings()
        for volume in VOLUME_SETTINGS:
            getattr(self.audio, volume.setter)(self._default_audio_settings[volume.key])
        self.life_lost_feedback.apply_volume()
        self.auto_pause = self._default_auto_pause
        self._refresh_auto_pause_button()
        self.keep_placing = self._default_keep_placing
        for key, default in self._default_toggles.items():
            self.set_toggle(key, default)
        for speed_key, percent in self._default_camera_speeds.items():
            self.set_camera_speed(speed_key, percent)
        self.key_bindings.reset()
        localization.set_language(DEFAULT_LANGUAGE)
        self.frame_rate = DEFAULT_FRAME_RATE
        self._apply_frame_rate()

        self.settings_screen.bind()  # sliders, labels (language too) and window labels
        self._refresh_game_language_texts()
        self.save_settings()

    # ── BattleSimulation hooks ───────────────────────────────────────────────

    @override
    def _on_tower_positions(self, positions: set[tuple]) -> None:
        self.tower_controller.tower_positions = positions

    @override
    def set_reduce_flashing(self, on: bool) -> None:
        super().set_reduce_flashing(on)
        self.kill_feedback.reduce_flashing = on
        self.hud.reduce_flashing = on
        self.path_arrows.reduce_flashing = on
        self.flight_arrows.reduce_flashing = on
        if on:  # no animation: the number is the real balance from now on
            self._snap_money()

    def _snap_money(self) -> None:
        """The HUD number is the real balance at once: the coins in flight stop
        holding any of it back."""
        self.kill_feedback.settle()
        self.hud.snap_money()

    def _on_money_spent(self, amount: int) -> None:
        """The one place the spend effect is started (GameState's spend listener):
        the red "-$amount" under the counter and the counter's red tint."""
        self.spend_feedback.add_spend(amount)
        self.hud.tint_money()

    @override
    def _on_enemy_killed(self, enemy) -> None:
        self.kill_feedback.add_kill(
            enemy.position,
            enemy.kill_money,
            self.camera.world_to_screen(enemy.position),
        )

    @override
    def _on_enemy_escaped(self, enemy) -> None:
        lives_before = self.game_state.lives
        super()._on_enemy_escaped(enemy)
        if self.game_state.lives == 0:
            # The last life: the game-over screen takes over, no pulse.
            if not self.game_over_panel.is_open:
                self.save_store.delete()  # a lost run isn't continuable
                self._trigger_game_over()
            return
        self.life_lost_feedback.lives_lost(lives_before - self.game_state.lives)

    def _show_path_entrance(self) -> None:
        """Point the camera at where enemies spawn -- the map's top-left
        corner it would otherwise open on is empty grass."""
        self.camera.center_on(self.tilemap.waypoints[0])

    def _pick_flight_line(self) -> None:
        """A new random line for this run's enemy planes."""
        self.game_state.flight_line = random_flight_line(
            self.flight_rng,
            (self.tilemap.map_width, self.tilemap.map_height),
            PLANE_WAVES.min_line,
        )

    def _init_wave_manager(self) -> None:
        if not self.tilemap.waypoints:
            raise RuntimeError("TMX has no Paths/polyline; enemies have nowhere to go")
        self.wave_manager = WaveManager(
            self.tilemap.waypoints,
            self.assets,
        )
        self.wave_manager.on_wave_cleared = self._on_wave_cleared

    def _on_wave_cleared(self) -> None:
        """Clearing round WIN_WAVE wins the run: the victory popup opens
        there, before the next round starts, so the HUD still shows that
        round behind it. Otherwise auto-pause: the run stops as each wave is
        cleared, as if the start/pause button had been pressed. Either way,
        starting again lets the wave manager carry on to the next wave as
        usual."""
        logger.info("Wave %d cleared", self.game_state.level)
        if not self._open_victory_if_won() and self.auto_pause:
            self._set_started(False)

    # ── victory popup ─────────────────────────────────────────────────────────

    def _open_victory_if_won(self) -> bool:
        """Opens the victory popup if round WIN_WAVE has just been cleared
        and the run isn't won yet; says whether it did. Called when a wave
        is cleared, and on load for a run saved with that wave already
        cleared (the hook won't fire again for it)."""
        if self.game_state.level != WIN_WAVE or self.game_state.has_won:
            return False
        self._trigger_victory()
        return True

    def _trigger_victory(self) -> None:
        logger.info("Run won at wave %d", self.game_state.level)
        self.game_state.has_won = True
        self._set_started(False)
        self.victory_panel.open()

    # ── game over popup ──────────────────────────────────────────────────────

    def _trigger_game_over(self) -> None:
        logger.info("Run lost at wave %d", self.game_state.level)
        self._set_started(False)
        self.game_over_panel.open()

    # ── window mode changes ──────────────────────────────────────────────────
    #
    # F11, the Window mode row, Reset, a saved mode and a resolution pick all end
    # in one of these three (the engine looks them up at call time). The engine
    # tells on_canvas_resized() only when the canvas size changes, and fullscreen
    # and borderless share one size, so the refresh rate is read again here too:
    # the two modes can be on monitors that run at different rates.

    @override
    def set_fullscreen(self) -> None:
        super().set_fullscreen()
        self._after_window_mode_change()

    @override
    def set_borderless_fullscreen(self) -> None:
        super().set_borderless_fullscreen()
        self._after_window_mode_change()

    @override
    def set_windowed(self) -> None:
        super().set_windowed()
        self._after_window_mode_change()

    def _after_window_mode_change(self) -> None:
        if self._construction_complete:  # the first modes are set in __init__
            self.update_frame_rate()

    # ── canvas resize ────────────────────────────────────────────────────────

    @override
    def on_canvas_resized(self, new_size: tuple[int, int]) -> None:
        if not self._construction_complete:
            return  # Application.__init__ is still setting up the first display mode
        self._apply_frame_rate()  # the canvas size changed (see also the mode setters)
        self._reflow_camera(new_size)
        self._reflow_panels(new_size)

    def _reflow_camera(self, new_size: tuple[int, int]) -> None:
        """game_area IS camera.rect (same Rect object, shared by reference
        with TowerPlacementController and PlacementOverlay too) -- mutating it in place propagates
        everywhere it's already shared, no reassignment needed."""
        w, h = new_size
        self.game_area.update(0, 0, w, h)
        self.camera.scroll_rect.update(0, 0, w, h)
        self.camera._clamp_offset()

    def _reflow_panels(self, new_size: tuple[int, int]) -> None:
        """Rebuilds every panel object against the new canvas size, reusing
        the existing panel_manager (add_object() overwrites by name, so
        stale objects are simply replaced) rather than replacing it -- that
        keeps the stored panel_manager references of TowerPlacementController
        and PlacementOverlay valid. GameHUD is re-bound rather than reconstructed so its
        already-registered GameState listeners aren't duplicated (GameState
        has no listener-removal mechanism)."""
        self._load_panel_layout(Transform((0, 0), new_size))
        self.hud.rebind_panel(self.panel_manager)
        self.tower_info.rebind(self.panel_manager)
        self.obstacle_info.rebind(self.panel_manager)
        self.pause_panel.rebind(self.panel_manager)
        self.victory_panel.rebind(self.panel_manager)
        self.game_over_panel.rebind(self.panel_manager)
        self.sell_question.rebind(self.panel_manager)
        if self.sell_question.is_open:
            self._write_sell_question()
        self.area_menu.rebind(self.panel_manager)
        self.area_overlay.set_ui_scale(self.ui_scale)
        self.buy_tooltip.rebind(self.panel_manager, new_size, self.ui_scale)
        self.hud_slide.rebind(self.panel_manager, new_size, self.ui_scale)
        self.hud_tooltips.rebind(self.panel_manager, new_size, self.ui_scale)
        self.fps_counter.ui_scale = self.ui_scale
        self.spend_feedback.ui_scale = self.ui_scale
        self.placement_overlay.set_ui_scale(self.ui_scale)
        self._lay_out_skill_bar(new_size)
        self.settings_screen.bind()
        self._build_menu_controllers()
        self._sync_game_ui()
        self.menu_demo.resize(new_size)
        self.menu_overlay = pygame.Surface(new_size, pygame.SRCALPHA)
        self.menu_overlay.fill((0, 0, 0, 120))

    # ── update ────────────────────────────────────────────────────────────────

    @override
    def update(self) -> None:
        if self._web_windowed_wanted:
            self._request_web_windowed()
        self._sync_focus()
        if not self._window_focused:
            self._action_press = None
            self._aim_press = False
            self.skill_bar.cancel_press()
            self._cut_off_area_drag()
        self._drop_cut_off_press()  # a popup opened by Esc or by the battle
        self._hold_music_paused()
        self._end_drag_without_release()
        frame_ms = self._elapsed_frame_ms()
        self._tick_ui_scale(frame_ms)
        self.panel_manager.update()
        if self.panel_manager.current_panel == "game":
            self._update_game(frame_ms)
        else:
            self.hud_tooltips.hide()
            self.menu_demo.update(frame_ms)
        if self.toggles["show_fps"]:
            self.fps_counter.update(frame_ms, self.fps)
        else:
            self.fps_counter.reset()
        self._update_cursor()
        if self.panel_manager.current_panel == "settings":
            self.settings_screen.update()
        self._note_place()  # the battle may have opened a popup

    def _end_drag_without_release(self) -> None:
        """While the right button is held and the camera is blocked (a popup or
        another page is open, or the window lost focus), the camera forgets that
        press: a drag in progress ends, and a press that hasn't moved far enough
        to be a drag yet is dropped, so the map can't jump by the whole distance
        when the block ends. (Whether a drag's release is a right-click is
        `_right_dragged`'s.) Turning drag pan off and on again ends both (the
        camera's public way); the setting itself is unchanged."""
        if 3 not in self._held_buttons:
            return
        if (
            self.panel_manager.current_panel != "game"
            or self._any_popup_open()
            or not self._window_focused
        ):
            self._right_press_ms = None  # its release is no quick click any more
            self.camera.drag_pan_enabled = False
            self.camera.drag_pan_enabled = self.toggles["drag_pan"]

    def _update_cursor(self) -> None:
        """The one place the mouse cursor's state is chosen, once per frame (after
        the frame's updates, so it matches what is on screen and what a click would
        do): the hand over a clickable widget, on a battle's map the crosshair while
        placing a tower and the hand over a tower to select, the lock over a gray key
        of Settings > KEYS, else the pointer. A popup
        (pause menu, victory, game over) takes the widgets it owns and nothing behind
        it; a HUD slid away with Tab has no hover, as no click."""
        panel_name = self.panel_manager.current_panel
        panel = self.panel_manager[panel_name]
        position = self.mouse.position
        only = None
        target = None
        if panel_name == "play_menu":
            if self.play_page.open_popup is not None:
                only = self.play_page.popup_object_ids()
        elif panel_name == "settings":
            if popup := self.settings_screen.popup_objects():
                only = {id(obj) for obj in popup}
            elif self.settings_screen.is_over_fixed_key(position):
                target = FIXED_KEY
        elif panel_name == "game":
            if self._any_popup_open():
                only = self._popup_object_ids
            else:
                target = self._battle_cursor_target(position)
        self.game_cursor.update(panel, position, target, only)

    def _placement_hidden_groups(self) -> tuple[str, ...]:
        """The HUD groups that slide away while a tower is being placed: every
        panel but the money counter, and with the "Hide tower panel while
        placing" setting on the tower bar and the skill's button too. Aiming the
        air strike hides the same, but never the button being used. None when
        neither."""
        placing = self.tower_controller.is_construct_mode()
        if not (placing or self.aiming):
            return ()
        if not self.toggles["hide_tower_panel_while_placing"]:
            return PLACEMENT_HIDDEN
        skill = ("skill",) if placing else ()
        return (*PLACEMENT_HIDDEN, "tower_bar", *skill)

    def _elapsed_frame_ms(self) -> float:
        """Wall-clock ms since the previous update(), capped at MAX_FRAME_MS."""
        now = pygame.time.get_ticks()
        last, self._last_frame_ticks = self._last_frame_ticks, now
        if last is None:
            return 0.0
        return float(min(MAX_FRAME_MS, max(0, now - last)))

    def _scroll_camera(self, frames: float) -> None:
        """Edge scroll and the keyboard camera, `frames` ticks' worth of real time.
        Neither runs behind a popup (pause menu, victory, game over) or with the
        window unfocused, so the map can't drift. The keyboard (W/A/S/D, the
        arrows) also works while the run is paused and while placing a tower, but
        not during a right-drag. Together with the edge scroll it never goes
        past `camera.speed` on an axis."""
        if self._any_popup_open() or not self._window_focused:
            return
        before = keyboard_camera.center_of(self.camera)
        self.camera.update_with_mouse(self.mouse.position, frames)
        if not self.camera.is_dragging:
            keyboard_camera.scroll(
                self.camera,
                keyboard_camera.direction(
                    self.key_bindings, self.select_all_key.ignored_by_camera()
                ),
                self.camera.speed * frames,
                keyboard_camera.moved_since(self.camera, before),
            )

    def _update_game(self, frame_ms: float) -> None:
        # Input-driven motion follows real time; the simulation runs in fixed
        # ticks so the same game plays out at any frame rate.
        # No scrolling behind the menu, nor while the window is unfocused
        # (whatever "Pause on focus loss" says), so the map can't drift.
        self._scroll_camera(frame_ms / TICK_MS)
        self.hud_slide.set_placement_hidden(self._placement_hidden_groups())
        self.hud_slide.update(frame_ms)
        self.kill_feedback.update(frame_ms)
        self.spend_feedback.update(frame_ms)
        # The number shows the whole balance while the pause menu or a popup (victory,
        # game over) is open. The wave pause and the start/pause button don't snap: the
        # coins keep flying on real time then, so the last kill of a wave still animates.
        if self.kill_feedback.pending_money and self._any_popup_open():
            self._snap_money()
        self.hud.update(frame_ms)
        self._update_skill(frame_ms)
        self.place_sell_feedback.update(frame_ms)
        self.bomb_impacts.update(frame_ms)
        self.hit_feedback.update(frame_ms)
        self.death_feedback.update(frame_ms)
        self.life_lost_feedback.update(frame_ms)
        self.path_arrows.update(frame_ms)
        self.flight_arrows.update(frame_ms)
        self.mouse.update()
        self.tower_controller.update_cursor(self.mouse.position)
        self._tick_backlog_ms += frame_ms
        while self._tick_backlog_ms >= TICK_MS:
            self._tick_backlog_ms -= TICK_MS
            self._tick()
        self.tower_info.show(self._selected_tower())
        self.obstacle_info.show(self.game_state.selected_obstacle)
        self._update_area()
        self._update_tooltips()

    def _update_tooltips(self) -> None:
        """No tooltip behind a popup, nor on a part of the HUD that is slid
        away or sliding."""
        usable = not self._any_popup_open() and not self.hud_slide.is_sliding
        self.buy_tooltip.update(self.mouse.position, usable and self.hud_slide.shown)
        if not usable:
            self.skill_bar.clear_hover()
        if usable:
            groups = self.hud_slide.groups
            self.hud_tooltips.update(
                controls=groups["controls"].shown,
                tower_info=groups["tower_info"].shown,
                skill=groups["skill"].shown,
            )
        else:
            self.hud_tooltips.hide()

    # ── event handling ────────────────────────────────────────────────────────

    @override
    def handle_event(self, event):
        left = (
            event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP)
            and event.button == 1
        )
        # A new press, or a lost focus: an older press on a tower panel button is over.
        if event.type == pygame.WINDOWFOCUSLOST or (
            left and event.type == pygame.MOUSEBUTTONDOWN
        ):
            self._action_press = None
        if event.type == pygame.WINDOWFOCUSLOST:
            self._aim_press = False
            self._cut_off_area_drag()
        self.select_all_key.note(event)
        self._route_event(event)
        self._note_place()  # the event may have led elsewhere
        self._drop_cut_off_press()  # this event may have opened a popup, hidden the HUD
        if left and event.type == pygame.MOUSEBUTTONUP:
            self._action_press = None  # whoever got this release: the press is over
            self._area_drag = None
        if event.type == pygame.MOUSEBUTTONUP and event.button == 3:
            self._right_dragged = False  # whoever got this release: the press is over

    def _route_event(self, event) -> None:
        self._track_held_buttons(event)
        if self._handle_focus_event(event):
            return
        if self._swallow_input(event):
            return
        self.settings_screen.tabs.note_input(
            event
        )  # on every page: which device moved last
        if self._is_stale_release(event):
            return
        self._dispatch_to_panel(event)
        if controller := self.menu_controllers.get(self.panel_manager.current_panel):
            controller.handle_event(event, self.mouse.position)
        panel = self.panel_manager.current_panel
        # Read before the handler: the press that closes the question is its own.
        was_asking = (
            self.settings_screen.popup_objects() is not None
            or self.play_page.open_popup is not None
        )
        if self.panel_manager.current_panel == "game":
            self.hud_tooltips.handle_event(event)
        if handler := self.handlers.get(self.panel_manager.current_panel):
            handler(event)
        if was_asking or self.panel_manager.current_panel != panel:
            return  # nothing behind a question, nor on a page just opened
        self._handle_music_toggle(event)

    def _dispatch_to_panel(self, event) -> None:
        """The event to the shown panel's objects; under a Settings question
        only to the question's, so no slider behind it moves."""
        popup = None
        if self.panel_manager.current_panel == "settings":
            popup = self.settings_screen.popup_objects()
        if popup is None:
            self.panel_manager.handle_event(event, self.mouse.position)
            return
        for obj in popup:
            if handle := getattr(obj, "handle_event", None):
                handle(event, self.mouse.position)

    def _menu_here(self) -> tuple[object, ActionMenu | None]:
        """The open popup, if any, and the keyboard menu of what is shown
        (Settings has its own)."""
        panel = self.panel_manager.current_panel
        if panel == "play_menu":
            return self.play_page.open_popup, self.play_page.menu
        if panel != "game":
            return None, self.menu_controllers.get(panel)
        for popup in self._popups():
            if popup.is_open:
                return popup, popup.menu
        return None, None

    def _note_place(self) -> None:
        """Keeps up with where the player is: the page, popup, panel build,
        Settings tab and swap question (not the focused stop: overlapping
        presses on one page all count). When that changes, menu keys already
        down stop counting; on a page or popup just shown, a hover left from last time is
        dropped, so one button is lit (the next mouse motion brings it back)."""
        panel = self.panel_manager.current_panel
        popup, menu = self._menu_here()
        shown = (panel, popup, self._panel_builds)
        if shown != self._shown:
            self._shown = shown
            for button in menu.buttons if menu else ():
                button.clear_hover()
            if panel == "game":
                self._block_hud(popup is not None)
        within = self.settings_screen.place() if panel == "settings" else None
        self._held_keys.at((shown, within))

    def _block_hud(self, blocked: bool) -> None:
        """No HUD button stays lit behind a popup (nor lights under it)."""
        popups = self._popup_object_ids
        hud = self.panel_manager["game"].values()
        block((obj for obj in hud if id(obj) not in popups), blocked)

    def use_key(self, key: int) -> None:
        """`key` has done its work as it went down: its release does nothing,
        wherever the focus is by then."""
        self._held_keys.release(key)

    def _is_stale_release(self, event) -> bool:
        """Notes a menu key going down, and says whether a release must do
        nothing: its key went down somewhere else or already did its work."""
        self._note_place()
        if action_of(event) is None:
            return False
        if event.type == pygame.KEYDOWN:
            if not getattr(event, "repeat", False):
                self._held_keys.press(event.key)
            return False
        if self._held_keys.release(event.key):
            return False
        self.settings_screen.key_released(event)
        return True

    def _forget_held_keys(self) -> None:
        """The window lost focus: what was down no longer counts."""
        self._held_keys.forget()
        self.settings_screen.stop_repeat()

    def _track_held_buttons(self, event) -> None:
        if event.type == pygame.MOUSEBUTTONDOWN:
            self._held_buttons.add(event.button)
            if event.button == 3:
                self._right_dragged = False  # a new press, not yet a drag
                self._right_press_ms = pygame.time.get_ticks()
        elif event.type == pygame.MOUSEBUTTONUP:
            self._held_buttons.discard(event.button)

    def _handle_focus_event(self, event) -> bool:
        """Window focus bookkeeping for `event`; True when it ends the routing
        (a focus event on the web, any focus change on the desktop)."""
        if web.is_web():
            # The browser's page state is the only truth there (web.py); stray
            # SDL focus events must not clear the flag or arm the swallow.
            if event.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWFOCUSGAINED):
                return True
            # Events are handled before update(): a click that refocuses the
            # page must be swallowed here, not a frame later.
            if not self._window_focused and web.is_page_focused():
                self._window_focused = True
                self._on_focus_gained()
        elif event.type == pygame.WINDOWFOCUSLOST:
            self._forget_held_keys()
            self._window_focused = False
            self._focus_lost_pending = True  # acted on in update(): _sync_focus
            return True
        elif event.type == pygame.WINDOWFOCUSGAINED:
            self._window_focused = True
            self._focus_lost_pending = False
            self._on_focus_gained()
            return True
        return False

    def _handle_music_toggle(self, event) -> None:
        """The menus' music toggle (the game's is on the pause menu instead)."""
        panel = self.panel_manager[self.panel_manager.current_panel]
        if "music_toggle_button" in panel and self.activate(
            panel["music_toggle_button"], event
        ):
            self._toggle_music()

    # A method so tests can replace it on the instance.
    def _read_window_focus(self) -> bool:  # noqa: PLR6301
        """The window's real focus: the browser's on the web (pygbag's SDL
        doesn't report it reliably), SDL's on the desktop."""
        return web.is_page_focused() if web.is_web() else pygame.key.get_focused()

    def _on_focus_gained(self) -> None:
        """No auto-resume: the pause menu stays open. The click that brings
        the window back must not land on it, so the first press is dropped."""
        self._swallow_press_until = (
            pygame.time.get_ticks() + REFOCUS_CLICK_WINDOW_MS
            if self._paused_by_focus_loss
            else None
        )
        self._paused_by_focus_loss = False

    def _sync_focus(self) -> None:
        """Called each update(). The window's real focus decides, not the
        events alone: SDL sends a focus-lost/-gained pair when the window
        mode changes (F11), and the splash's own event loop takes the focus
        events of the intro. A focus-lost event only counts if the window is
        still unfocused now; then, with "Pause on focus loss" on, a battle
        with no popup open gets the pause menu exactly as with Esc (nothing in
        the menus).

        On the web the browser's own record decides instead (web.py): a hidden
        tab runs no frames, so the player may be back before the next update
        and the loss counts although the focus is already back. The web has no
        F11 lost/gained pair to ignore (fullscreen is the browser's)."""
        was_focused = self._window_focused
        self._window_focused = self._read_window_focus()
        pending, self._focus_lost_pending = self._focus_lost_pending, False
        if web.is_web():
            lost = web.take_focus_loss()
            if self._window_focused and not was_focused:
                self._on_focus_gained()  # no gained event reaches the game
        else:
            lost = pending and not self._window_focused
        if lost:
            self._forget_held_keys()
            self.settings_screen.cancel_binding(everything=True)
        if (
            lost
            and self.toggles["pause_on_focus_loss"]
            and self.panel_manager.current_panel == "game"
            and not self._any_popup_open()
        ):
            self._open_pause_menu()
            # Only a pause the window is still away from has a refocusing click
            # to swallow; a tab switched back to (focus already back) has none.
            self._paused_by_focus_loss = not self._window_focused

    def _swallow_input(self, event) -> bool:
        """True for a mouse press within REFOCUS_CLICK_WINDOW_MS of a
        focus-loss pause getting its focus back, and for that press's
        release: clicking the window to refocus it must not hit the pause
        menu's buttons. A later press (focus came back without a click) is
        the player's, and disarms this."""
        if (
            event.type == pygame.MOUSEBUTTONDOWN
            and self._swallow_press_until is not None
        ):
            until, self._swallow_press_until = self._swallow_press_until, None
            if pygame.time.get_ticks() <= until:
                self._swallow_release = True
                return True
        if event.type == pygame.MOUSEBUTTONUP and self._swallow_release:
            self._swallow_release = False
            return True
        return False

    # ── render pipeline ───────────────────────────────────────────────────────

    @override
    def draw(self):
        canvas = self.window
        canvas.fill((0, 0, 0))
        if self.panel_manager.current_panel == "game":
            self._draw_game()
        else:
            self.menu_demo.draw(canvas)
            canvas.blit(self.menu_overlay, (0, 0), special_flags=ALPHA_BLIT)
        if self.panel_manager.current_panel == "game":
            self._draw_game_panel(canvas)
        else:
            self.panel_manager.draw(canvas)
            # Menus only, never over a battle: Settings opened from the pause
            # menu is still the battle's. The notice draws after the label.
            if self.settings_screen.return_panel != "game":
                self.version_label.draw(canvas)
            self._draw_fps_counter(canvas)

    def _draw_game_panel(self, canvas: pygame.Surface) -> None:
        """The HUD, then the run's real-time effects drawn over it (the
        kill coins flying to the counter, which pops as they land), then the
        popups last (pause menu, victory, game over): nothing from the run
        is ever drawn over them."""
        objects = [
            obj
            for obj in self.panel_manager["game"].values()
            if hasattr(obj, "draw") and getattr(obj, "active", True)
        ]
        popups = self._popup_object_ids
        with self.hud_slide.shifted():
            for obj in objects:
                if id(obj) not in popups:
                    obj.draw(canvas)
            self.skill_bar.draw(canvas)
            if not self._any_popup_open():  # not over a popup's overlay
                self.placement_overlay.draw_shortcuts(canvas)
                self.tower_info.draw_hp_fill(canvas)
        self._draw_kill_coins()
        self._draw_fps_counter(canvas)  # over the HUD, under the popups
        self.hud_tooltips.draw(canvas)  # over the FPS counter beside the panel
        for obj in objects:
            if id(obj) in popups:
                obj.draw(canvas)

    def _draw_fps_counter(self, canvas: pygame.Surface) -> None:
        """The Show FPS counter, top-right. In a battle the HUD's control panel
        owns the corner (its left edge, which doesn't move when Tab slides it
        away), so the counter sits just left of it, level with its top; the F1
        panel, which shows the rate itself, is drawn over that corner, so the
        counter steps aside."""
        if not self.toggles["show_fps"] or self._is_in_debug_mode:
            return
        self.fps_counter.draw(canvas, *self._fps_counter_anchor(canvas))

    def _fps_counter_anchor(self, canvas: pygame.Surface) -> tuple[int, int]:
        """The counter's right edge and top: the corner, or in a battle the spot
        left of the control panel and level with its top."""
        margin = self.fps_counter.margin
        if self.panel_manager.current_panel == "game":
            control_panel = self.panel_manager["game"]["control_panel_bg"].rect
            return control_panel.left - margin, control_panel.top
        return canvas.get_width() - margin, margin

    def _popups(self) -> tuple[OverlayPanel, ...]:
        return (
            self.victory_panel,
            self.game_over_panel,
            self.pause_panel,
            self.sell_question,
        )

    def _any_popup_open(self) -> bool:
        return any(popup.is_open for popup in self._popups())

    @override
    def _draw_ground_marks(self, surface: pygame.Surface, camera) -> None:
        self.path_arrows.draw(surface, camera)

    @override
    def _draw_air_marks(self, surface: pygame.Surface, camera) -> None:
        self.flight_arrows.draw(surface, camera)

    def _draw_game(self) -> None:
        canvas = self.window
        old_clip = canvas.get_clip()
        canvas.set_clip(self.game_area)
        self._draw_battle(canvas, self.camera)
        self.place_sell_feedback.draw(canvas, self.camera)
        self.kill_feedback.draw_texts(canvas, self.camera)
        self.obstacle_info.draw_outline(canvas, self.camera)
        self.placement_overlay.draw(
            canvas, self.mouse.position, preview=self._live_box is None
        )
        self._draw_area(canvas)
        self._draw_strike_aim(canvas)
        self.enemy_hp_label.draw(canvas, self.camera, self._selected_enemy())
        if self._show_debug_borders and not self._any_popup_open():
            self._draw_world_borders(canvas)
        self.life_lost_feedback.draw(canvas)  # under the HUD
        canvas.set_clip(old_clip)

    def _draw_kill_coins(self) -> None:
        """Coins fly to the money counter's resting place -- where it shows
        even while the HUD is hidden, since a kill brings it back -- and the
        counter, wherever it's drawn now, pops as they land."""
        canvas = self.window
        panel = self.panel_manager["game"]
        self.kill_feedback.draw_coins(canvas, panel["coin_image"].rect.center)
        offset = self.hud_slide.offset("money")
        self.hud.draw_money_odometer(canvas, offset)
        counter = panel["coin_text"].rect.move(offset)
        self.kill_feedback.draw_pop(canvas, counter)
        self.spend_feedback.draw(canvas, counter)

    @override
    def _show_placement_ranges(self) -> bool:
        return (
            self.toggles["show_tower_ranges_while_placing"]
            and self.tower_controller.is_construct_mode()
        )

    def _selected_tower(self) -> BaseTower | None:
        """The selected tower or plane, if it's still there (a tower may have
        been sold or destroyed since, a plane may have left the map)."""
        selected = self.game_state.selected_tower
        return selected if selected in self.towers else None

    def _selected_enemy(self) -> Enemy | None:
        """The enemy clicked for its HP numbers, if they can be shown: not for a
        plane that has crossed the map's edge. (The tick clears the selection once
        the enemy dies or escapes.)"""
        selected = self.game_state.selected_enemy
        if selected is None or selected not in self.enemies:
            return None
        return selected if is_over_map(selected, self) else None

    # ── debug ─────────────────────────────────────────────────────────────────

    def _draw_world_borders(self, canvas: pygame.Surface) -> None:
        """F2's borders for the battle's sprites, drawn with the battle so the
        HUD and the popups cover them, as they cover the sprites. The engine
        outlines the HUD's own objects afterward."""
        draw_world_borders(
            canvas,
            self.camera,
            self,
            self.game_area,
            self.tower_controller.object_at(self.mouse.position),
            self._selected_tower(),
        )

    @override
    def draw_debug(self):
        if not self._is_in_debug_mode:
            return

        debug_info = [self.mouse.info(), self.camera.info()]
        Debug.draw(self.window, Debug.get_font("Consolas", 20, system=True), debug_info)

    @override
    def debug_lines(self) -> list[str]:
        if self.panel_manager.current_panel != "game":
            return []  # the menus' demo battle is not the player's
        return count_lines(self)

    # ── exit ──────────────────────────────────────────────────────────────────

    # Whether the exit request being handled is the back action's key (Esc)
    # rather than the window's close button: the engine sends both to
    # on_exit_request().
    _back_key_pressed = False

    @override
    def _handle_core_event(self, event) -> None:
        self._back_key_pressed = action_of(event) == BACK
        try:
            super()._handle_core_event(event)
        finally:
            self._back_key_pressed = False

    @override
    def on_exit_request(self):
        """Esc (and the window's close button -- pygamine routes both here).
        In a run it opens or closes the pause menu; on Settings it acts as
        Back; elsewhere it goes back to the main menu, or quits from it. The
        web build can't quit (the tab stays open): it shows the thanks screen."""
        panel = self.panel_manager.current_panel
        if panel == "main_menu":
            if web.is_web():
                self._open_thanks()
            else:
                self.exit()
        elif panel == "settings":
            self._back_from_settings()
        elif panel == "game":
            self._go_back_in_run()
        elif panel == "play_menu":
            self.play_page.go_back()
        elif panel in ("credits", "thanks"):
            self.panel_manager.current_panel = "main_menu"

    def _go_back_in_run(self) -> None:
        if self.victory_panel.is_open or self.game_over_panel.is_open:
            # As before the pause menu: the popup's run ends here.
            self._leave_run_for_main_menu(save=not self.game_over_panel.is_open)
        elif self.sell_question.is_open:
            self._close_sell_question()
        elif self.pause_panel.is_open:
            self._close_pause_menu()
        else:
            self._open_pause_menu()

    def _back_from_settings(self) -> None:
        # Esc ends a question or a waiting row first, leaving nothing.
        if self.settings_screen.close_reset_question():
            return
        if self.settings_screen.cancel_binding():
            return
        if self._back_key_pressed:
            self.settings_screen.go_back()
        else:  # the window's close button
            self.settings_screen.leave()

    @override
    def cycle_window_mode(self, step: int = 1) -> None:
        """F11 and the Window mode row. F11 changes nothing while the KEYS tab
        waits for a key or asks about a swap (it is a reserved key there; the
        engine handles F11 before the page sees it)."""
        if self.settings_screen.is_rebinding:
            return
        super().cycle_window_mode(step)

    @override
    def exit(self) -> None:
        self.save_settings()
        super().exit()
