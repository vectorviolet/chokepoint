# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Testing

```bash
uv run --group dev pytest tests/ -q -n auto               # fast: skips @pytest.mark.slow, in parallel
uv run --group dev pytest tests/ -q -n auto -m ""         # full: what CI runs (slow tests too)
```

Run the fast command while iterating and the full one before you report. `-n auto` is
pytest-xdist: each worker is its own process with its own pygame display, mixer and class state,
and every test gets its own `tmp_path` (so its own saves folder). The tests must stay independent
of each other and of order. Mark a test `@pytest.mark.slow` (a whole simulated battle or script
run of 3+ seconds) only if it can't be made cheaper; the marker is registered in `pyproject.toml`.

`tests/conftest.py` runs pygame headless (`SDL_VIDEODRIVER=dummy`) and points every
`SaveStore` at a temporary folder (the autouse `saves_in_tmp` fixture).

**Asset sources:** every file under `assets/` must be listed in `assets/SOURCES.yaml` with its
source (a pack, `own`, or `unknown` plus a `todo`) and its original file name. Each source needs
its license text in `licenses/assets/<source>.txt`. CREDITS.md's asset section is generated from
`SOURCES.yaml` by `scripts/gen_credits.py`; don't edit it by hand (the Music, Software and
Trademarks sections around it are hand-written). `tests/test_sources.py` enforces all of this.
Never add an asset whose origin and license you can't state.

**Code style:** run `uv run --group dev ruff format .` and `uv run --group dev ruff check .`
before every commit. Formatting is Black-compatible (`[tool.ruff.format]` in `pyproject.toml`);
lint is pyflakes-only (`[tool.ruff.lint]`). CI fails on `ruff format --check .` and on lint
errors. Keep pure reformatting out of feature commits; a repo-wide reformat goes in its own
commit, with its hash added to `.git-blame-ignore-revs`.

**Spelling:** American English everywhere (code, comments, docs, devlog, player-visible text):
color, center, gray, behavior, defense, -ize. Run `uv run --group dev codespell` before
committing; CI runs it in the "Spelling (codespell)" job, a required check in the "Protect main"
ruleset. Config, skip list and ignored words are in `[tool.codespell]` in `pyproject.toml`;
pygamine's shared list (`src/pygamine/pygamine/devtools/codespell-en-us.txt`, so codespell needs the submodule checked out) adds British forms the built-in dictionaries miss. Asset file names and
save/config keys read from disk keep their spelling (e.g. Kenney's `button_grey`). Add a real
false positive to `ignore-words-list` with a comment saying why.

**Type checking:** run `uv run --group dev mypy` too (CI's "Type check (mypy)" job, a required
check). It checks `src/` (not the pygamine submodule, whose types it still uses) with
mypy's default, non-strict checks; the config is `[tool.mypy]` in `pyproject.toml`. Where
mypy can't see that a value is set, use `assert x is not None` rather than a silent `if not x: return`;
handle None for real only where it can happen. A `# type: ignore[code]` names its error code and says why on the line
above. Game's mixins (`app.game_events`, `app.game_save`) skip `attr-defined`/`has-type` for now.

**Always run simulations and tests in a temporary folder, never against the real `saves/`.**
A `Game()` saves and deletes its save exactly like the real game does: losing a run deletes
`saves/save.json`, and one headless balance simulation once deleted the player's real save
that way. So:

- Tests rely on the `saves_in_tmp` fixture; don't bypass it.
- Any ad-hoc script that builds a `Game()` (balance sims, screenshot or GIF recorders,
  benchmarks) must redirect saves before it does. For example:
  `monkeypatch`/patch `SaveStore` to `directory=<temp dir>`, or replace `SaveStore.save` and
  `SaveStore.delete` with no-ops. Alternatively, run it with a temporary directory as the cwd.
- Never run such a script in a way that can write to, overwrite or delete `saves/`.

### Play-test save

To play-test a PR from a ready-made run, inside its **worktree** (never the main checkout):

```bash
uv run python scripts/make_playtest_save.py --out saves   # then: uv run python __main__.py → Continue
```

It writes `save.json` and `settings.json` into `--out`: 100,000 coins (`--money`), wave 10
(`--level`) about half spawned and paused (at high levels many of its first enemies reach the end
while it fills; the script prints how many are on the path), one tower of every type at every
level beside the path, the plane upgrade bought with one plane starting its flight at the map's
left edge, music/SFX volume 0 (music on), auto-pause off, Skip intro on (so play-tests open on the menu; the game's own default stays off), windowed. The wave fills under
`BattleSimulation.waves_only()`: towers idle, no fighting, escapes cost no lives. It builds the
run with a real `Game()` (saves redirected) and the game's own save code, so it always matches
the save format. It refuses existing files without `--overwrite`
and refuses the main checkout's own `saves/`.

### Building a distributable

`pyinstaller chokepoint.spec --noconfirm` produces a standalone onedir bundle in
`dist/` (bundling `assets/` + `config/`); the tag-triggered
`.github/workflows/release.yml` builds Windows/macOS/Linux zips and publishes a
GitHub Release (the browser build has its own jobs, see "Web build"). Because the game loads assets/config by **cwd-relative** paths,
`__main__.py` chdirs into `util.paths.resource_root()` at startup — which is the
project root from source and `sys._MEIPASS` when frozen — so the same relative
paths resolve in both. `config_loader` anchors to that root too.

### Web build (browser, pygbag)

The game also runs in a desktop browser (`sys.platform == "emscripten"`, packaged by pygbag; ADR
0010). `web/main.py` is its entry point (staged as `main.py` next to `src/`, `assets/` and `config/`;
it runs `Game().run_async()`). `scripts/build_web.py` is a `WebBuildConfig` for pygamine's shared web build (`pygamine.devtools.web_build`, ADR 0008 there; the loading and "click to play" page is its template, the logo is copied next to `index.html`). It stages that folder (the one list of what goes
in is the config; tested in `tests/test_build_web.py`) and runs the pinned pygbag into
`build/web/` (staging in `build/web-stage/`, not PyInstaller's `build/chokepoint`); `--stage-only`
skips pygbag (CI runs it on every PR) and `--check-limits` checks an existing `build/web`. The release workflow's `web` job zips `build/web` after checking
it against itch.io's HTML5 limits (file count, sizes, name length), `publish-web` pushes it to the itch.io
`html5` channel and `attach-web` adds it to the GitHub Release; the owner's
one-time itch.io setup is in CONTRIBUTING.md. A new file the browser needs at runtime must be in a staged
folder, a desktop-only one goes in the script's exclude lists. A web failure never blocks the
desktop release (no desktop job needs `web`), and a desktop failure never blocks the web push
(`publish-web` needs only `web`). `.github/workflows/web-smoke.yml` (pygamine's reusable workflow, pinned to a pygamine tag) builds the bundle and starts it in headless Chrome on pushes to `main` and on demand; it is not a required check and never runs on PRs (it needs pygbag's CDN). Locally, after `scripts/build_web.py`: `uv run python -m pygamine.devtools.web_smoke`.

Everything browser-specific goes through pygamine's `pygamine.web` module (`from pygamine import web`: `is_web()`, which reads
`sys.platform` at call time, `open_in_new_tab()`, `is_fullscreen()`, `watch_focus()`, `take_focus_loss()`, `is_page_focused()` and the fullscreen helpers the engine itself uses; ADR 0006 in the engine); the game has no web helpers of its own, and nothing touches pygbag's `platform.window` outside that module. What differs on the web: no splash (#186 asks whether
that is right), Exit (button and Esc on the main menu) opens the `thanks` panel (a green panel like
the pause menu's, with a link to the itch.io page, `links.itch_page` in `config/settings.yaml`) instead of quitting, the GAME tab
has no Skip intro row, and DISPLAY shows no Window size and no Frame rate row (the browser paces the frames; the engine ignores the cap there) while the Window mode row becomes a
Fullscreen checkbox (`WEB_HIDDEN_ROWS` and `SettingsTab.visible_rows`, the one list the keyboard order
and click dispatch use; the rows below a hidden one close up, in both tabs; `SettingsScreen._apply_web_display_rows`). F11 and that row both go through the engine's `Application.cycle_window_mode()`, which on the web only *requests* browser fullscreen (the browser answers a frame or more later, or refuses); `Game` overrides it only to do nothing while a KEYS row waits for a key (see "Key bindings"). The box reads `window_mode`, which is the requested mode at once and the browser's real state once the request settles, and `SettingsScreen.update()` (called by `Game.update()`) re-reads it every `FULLSCREEN_POLL_FRAMES` while Settings is open, so a refusal or an Esc out of fullscreen ends up empty. Reset asks `set_windowed()`. After F11 the engine's bottom-center label names the new mode, and on the first frame it shows the private-window notice (`notice.private_window`, once per page load; the engine's default, on): both texts come from `config/lang` (`window_mode.*`, `notice.private_window`; the unused-key test lists them through `ModeLabel.TEXT_KEYS` and `Notice.TEXT_KEYS`) and are drawn by the engine in its own font. Saves and settings are in `localStorage` (pygamine's `SaveStore`). Translucent blits pass
`special_flags=ALPHA_BLIT` (pygamine; `0` on desktop), which matters in the browser. The music is
OGG (the browser can't decode MP3). `tests/test_web.py` pretends to be the browser by patching
`sys.platform` and `platform.window` (the `browser` fixture in `tests/conftest.py`, a copy of pygamine's fake page: fullscreen requests are answered by `browser.settle()` or `reject()`); test new web branches the same way.

## Working with git

- Before every push, run `git fetch` and `git log origin/main..HEAD --oneline`; push only if
  every listed commit is intended. Otherwise stop and report.
- Never push a commit that points a submodule at a commit not yet on its remote; push the
  submodule first and check it's on origin.
- Only one agent session works in a repo at a time. If HEAD or the working tree changes
  unexpectedly, stop and report.

## Devlog

Every PR that adds a feature or settles a design decision adds or updates an entry in
`docs/devlog/` (`YYYY-MM-DD-short-title.md`: context, options with screenshots, decision and who
made it, rejected alternatives, result). Architecture and system choices get an ADR in
`docs/decisions/` (`NNNN-title.md`). Images are PNGs of this game in `docs/devlog/img/`, at most
1280 px wide. Templates are in both READMEs. `CHANGELOG.md` stays short.

Every PR also adds one short line under `## [Unreleased]` in `CHANGELOG.md`, linking the PR and
its devlog entry if it has one: user-visible changes under Added / Changed / Removed / Fixed (Keep a
Changelog order), tooling, CI and docs under "Development", the last section. Append the line at the
end of its subsection; when two PRs both add lines, the second to merge resolves the conflict while
rebasing on `main`, which is expected.

The index tables in `docs/devlog/README.md` and `docs/decisions/README.md` are generated: add your
entry file (with its `<!-- index | refs: #N, PR #M -->` line under the title), run
`uv run python -m pygamine.devtools.devlog_index --generator "python -m pygamine.devtools.devlog_index gen" gen` (pygamine's tool), and commit the README with it. Never edit a table by
hand; `tests/test_devlog_index.py` runs the same tool's `check` in CI. The READMEs list what an entry needs.

**Store page:** the itch.io page's settings are `docs/store/store.yaml`; `docs/store/description.html`
and `CHECKLIST.md` are generated from it by `uv run python scripts/gen_store.py gen` (pygamine's store tool; never edit them by
hand; `tests/test_store.py` fails when they're stale or the YAML disagrees with the repo). A change
players see updates the YAML in the same PR; the owner pastes. `scripts/gen_store.py drift`
compares the public page (weekly workflow, pygamine's reusable one). See `docs/store/README.md`.

## Architecture

### Subsystems wired by Game

| Object | Class | Responsibility |
|--------|-------|----------------|
| `wave_manager` | `WaveManager` | Reads `config/waves.yaml`; spawns enemies on a timer; advances `game_state.level` when wave clears. `on_wave_cleared` fires once per wave as its last enemy goes; `Game` opens the victory popup there when round `WIN_WAVE` is cleared (before the counter moves on; its subtitle is built from `WIN_WAVE`), and otherwise uses it for auto-pause between waves (the HUD's hourglass toggle, the global `auto_pause_between_waves` setting), which pauses the run there until start is pressed |
| `hud` | `GameHUD` | Draws money, lives, level, tower prices; subscribes to `GameState` listeners. Grays out the buy buttons of towers you can't afford (`refresh_buy_buttons()`, also the plane's level-2 look) and flashes the money counter red on a refused pick (`flash_money()`, real time via `update()`). The plane-upgrade button (a plane icon with an up arrow, no text; click or U) is grayed the same way while the upgrade is unaffordable (a click or U is still denied, with the sound and the money flash) and once bought shows as maxed (`refresh_plane_upgrade()`, run with `refresh_buy_buttons()`: the yellow `btn_active` look with the icon in full color, `maxed` states in `config/panels.yaml`, clicks ignored; maxed wins over unaffordable); `refresh_language()` rebuilds its texts, the prices and the round counter. The money number lags the real balance (which is paid on the kill, as always): it shows `GameState.money` minus `KillFeedback.pending_money` (the coin shares still flying; `shown_money`, never below 0), so it grows as each coin lands and drops at once when you spend. `Game._snap_money()` shows the real balance at once (pause menu, victory and game-over popups, Reduce flashing; not the wave pause or the start/pause button, the coins keep flying then); load and new game do the same through `refresh()`. `hud.money_style` in `config/settings.yaml` (missing keys take `HUD_DEFAULTS`; not a Settings option) is `count_up` (the number jumps per coin) or `odometer` (`ui/odometer.py`: the digits roll, drawn over the plate by `draw_money_odometer()`, the text object only lays the plate out) |
| `tower_controller` | `TowerPlacementController` | Handles buy/place/select/upgrade/sell; shares the `towers` list reference. A tower you can't afford can't be picked (button or number key): `on_denied` is told instead (`Game._deny_purchase`: a denied sound and the money flash). `keep_placing` (the HUD's toggle, flipped by a Shift press; the global `keep_placing` setting, `Game.keep_placing`) keeps placement mode on after a placement while the type is still affordable. Over a tile that can't be built on, the preview is tinted red |
| `game_cursor` | `GameCursor` | The mouse cursor: pygamine's hardware cursor states (`Mouse.set_cursors`, its ADR 0011) with Kenney's pointer, hand and crosshair (`assets/images/ui/cursors/`, hotspots in `CURSOR_STATES`, whole-number scaling; the web keeps pygamine's software default). `Game._update_cursor()` is the one place that picks the state, once per frame at the end of `update()`: the hand over a hoverable widget or slider (a popup, when open, owns the widgets: nothing behind it counts) or a tower buy button, on the map the crosshair while placing and the hand over a selectable tower or plane or the selected tower's buttons (`TowerPlacementController.cursor_target()`), else the pointer. A hardware cursor is never in `capture_readme.py`'s captures. The hand skips the overlay icons (`OVERLAYS`) and a button in the `maxed` state, and the map hand follows `_handle_selection()`'s click order (an enemy on a tower: no hand). A new clickable object must be a hoverable one (or reported by `cursor_target()`) to get the hand |
| `tower_info` | `TowerInfoPanel` | The selected tower's info panel (`tower_info_*` objects in `config/panels.yaml`): kills, money earned, range, blind spot (the heavy cannon's minimum range; "-" for the rest), damage, fire rate, HP bar, and "current → next" upgrade previews below max level. A click on a flying plane (its sprite padded like an enemy's; planes win over enemies and ground towers under the cursor) opens it on that plane: Splash, Speed and Bombs (per second) rows instead of Range, Blind spot and Fire rate, HP "-" with no bar, previews for the global plane upgrade, no sell/upgrade buttons; it closes when the plane leaves the map. Refreshed every frame from `_selected_tower()`; slides away with the HUD on Tab. Kills/money are credited to the tower whose shot or bomb landed the killing blow (`Enemy.decrease_hp(..., source=tower)`) and saved with it |
| `kill_feedback` | `KillFeedback` | Kill rewards: a floating "+$N" over the kill (drawn through the camera) and coins flying to the money counter, both on real time (plays out while paused, ignores x2/x4), capped at `MAX_EFFECTS`. Fed by the `_on_enemy_killed` hook; the menu demo has none. Each coin carries a share of its kill's reward (`pending_money` sums the shares in flight, derived from the live coins so it can't drift; a kill with no room for coins holds nothing back). Reduce flashing: no shares held back and no counter pop |
| `spend_feedback` | `SpendFeedback` | Coins spent: a red floating "-$N" rising beside the money counter, to its right, so it never covers the tower info panel below it (drawn over the HUD after the kill coins, at the counter's slid position) and the counter's red tint (`GameHUD.tint_money()`, `SPEND_TINT_MS`, skipped with Reduce flashing). One source: `GameState.decrease_money()` (the only way coins are spent: a tower bought, a tower or the planes upgraded) reports to `add_spend_listener()` callbacks and `Game._on_money_spent()` starts both. Real time, cosmetic, never a widget (no clicks); the text style is `kill_feedback.render_outlined_label()`'s. A refused purchase spends nothing and keeps its denied flash |
| `life_lost_feedback` | `LifeLostFeedback` | A bell (its own reserved mixer channel 2, outside pygamine's SFX pool, at master × SFX volume: `GameAudio.effective_sfx_volume()`) and a red edge vignette pulsing ~0.4 s when lives are lost; stacks up to `MAX_STRENGTH`, real time. Skipped on the last life (game over) and absent from the menu demo |
| `place_sell_feedback` | `PlaceSellFeedback` | Placing a tower: a thud and a dust puff on its tile; selling: a coin clink and coins bursting from the tile. Sounds via `audio.play_sfx` (the SFX pool); effects in world space through the camera, on real time (cosmetic: they play out while paused and ignore x2/x4), capped at `MAX_EFFECTS`. Told by the placement controller (`feedback=`); the menu demo has none |
| `bomb_impacts` | `BombImpactFeedback` | Where a plane's bomb lands: an explosion sized to its splash radius (smoke + fireball, drawn over ground towers and enemies but under planes and HP bars, through the camera) and an impact sound via `audio.play_sfx`, capped at one per 150 ms and 3 per second. The bomb deals its damage at impact on game time and calls `ctx.bomb_landed()`; the explosion is cosmetic and runs on real time (plays out while paused, ignores x2/x4), at most `MAX_EXPLOSIONS`. The menu demo has its own, silent |
| `hit_feedback` | `HitFeedback` | A hit enemy or tower (`ctx.target_hit()`, called from `Enemy.decrease_hp` and `BaseTower.decrease_hp` when damage is applied) flashes white for `FLASH_MS` (a white silhouette of each drawn surface in its `flash_parts()`, in the feedback's own LRU keyed on that surface, drawn right over it) with a small procedural spark at the impact point (the target's edge facing the shot). With `reduce_flashing` on (Settings > DISPLAY) no flash is drawn; the spark stays. Rate-capped per target (`HIT_MIN_INTERVAL_MS`) so gunfire doesn't strobe, at most `MAX_EFFECTS` at once. Cosmetic, on real time (plays out while paused, ignores x2/x4), no sound. The menu demo has its own |
| `death_feedback` | `DeathFeedback` | A killed enemy (`BattleSimulation.enemy_killed`, every kill path) explodes: the bomb impacts' smoke + fireball (`ExplosionFrames`), `ENEMY_BLAST_SIZE` world px, `TANK_BLAST_SIZE` for a tank (`big_death_blast`). A tower destroyed by tanks (`ctx.tower_destroyed()`, called from `BaseTower.decrease_hp` on the hit that takes its HP to 0, or at removal if it never was, e.g. loaded at 0 HP; `destruction_reported`) explodes bigger (`TOWER_BLAST_SIZE`) and leaves a scorched rubble decal on its tile, held `DECAL_HOLD_MS` then fading over `DECAL_FADE_MS`. Sold towers (coin effect only), planes leaving the map and escaped enemies show nothing. Sounds via `audio.play_sfx`, rate-capped like the bomb impacts (`SfxRateCap`), one cap each for soldiers, tanks and towers (a tank skips its sound right after a tower's, the same file). Cosmetic, on real time, keeps only positions (outlives the dead), at most `MAX_EFFECTS` enemy blasts, `MAX_TOWER_BLASTS` tower blasts (their own list) and `MAX_DECALS` decals. Shares the owner's `ExplosionFrames` with `bomb_impacts`. With `reduce_flashing` on the blasts' fireballs are drawn at `REDUCED_FIREBALL_ALPHA` (smoke and rubble unchanged), like the bomb impacts'. The menu demo has its own, silent |

### Panel / UI system

Panels are defined in `config/panels.yaml` and loaded by `PanelLoaderExt` (in `src/pygamine/pygamine/panels/panel_loader_ext.py`, the engine submodule), which extends the base `PanelLoader` with **object-level template inheritance** via `object_templates:`.

YAML keys for image objects: `position`, `size`, `asset`, `hover`, `states`, `nine_slice`, `extends`.  
YAML keys for text objects: `type: text`, `position`, `text_key` (a key in `config/lang`; with `text_params` for `{placeholders}`) or a literal `text` for text that is never translated (numbers, `<` `>`, the credits' names), `font`, `font_size`, `color`.

`nine_slice` uses `core.image.nine_slice_scale()` — `corner` is the corner region size **in source pixels**. Only edges/center are stretched; corners are pixel-perfect.

### Localization

Every player-visible string is in `config/lang/en.yaml` (the fallback) and `tr.yaml`, through
pygamine's localization (`pygamine/docs/decisions/0001-localization.md`): panels use `text_key:`,
code uses `tr("key", **params)` (`from pygamine.util.localization import tr`), money and every decimal number go through
`util/text.py` (`money()`, `reward()`, `decimal()`; Turkish uses a decimal comma, from `format.decimal_separator`). Logs, debug overlays and balance tools stay
English. `Game.__init__` loads the folder and sets the saved language (`language` in the settings
file; English if missing or unknown). A language switch must go through `Game.set_language(code)`
(the GAME tab's Language row, `SettingsScreen._cycle_language`): pygamine re-renders every `text_key` label, then
`_refresh_language_texts()` rebuilds the texts the game sets itself with `set_text(tr(...))` (window
mode, the pause menu's music button, prices, the open
tooltip and tower panel). Texts in a `states:` block aren't key-driven (engine limit): set them from
code and refresh them there. A round counter or subtitle with a number is a `text_key`
with `text_params`, updated with `set_params()`. To add a language, drop `<code>.yaml` in
`config/lang` with the same keys and `{placeholders}`; the Language row finds it. To add a string,
add its key to **both** files: `tests/test_localization.py` fails on a missing key or placeholder, a
key nothing uses, and a glyph the fonts (Anton, Fira Sans Regular and Bold) can't draw;
`tests/test_localization_fit.py` measures every text in both languages. Turkish captions and every language's `_meta.name`
(shown on the Language row) are written in capitals by hand (İ and I, never a case function). Every tower in
`towers.yaml` needs its `tower_<type>.name/strength/weakness` keys (tested). The folder is `config_loader.LANG_DIR`. codespell skips `config/lang/tr.yaml`.

### Settings tabs

The Settings page's code is `SettingsScreen` (`src/app/settings_screen.py`, one per game as `Game.settings_screen`): the panel binding after each rebuild (`bind()`), the labels, the open tab (`tab`), where Back leads (`return_panel`), the keyboard controller, the events and the rows' handlers. `Game` keeps what the rest of the game also uses and the engine calls: the values (`toggles`, `camera_speeds`, `frame_rate`, `ui_scale_step`, the volumes on `audio`), saving and resetting them (`save_settings()`, `reset_settings()`), the setters (`set_toggle`, `set_language`, `set_camera_speed`, `set_frame_rate`, `choose_ui_scale`) and the panels' (re)build. A new tab only needs `SETTINGS_TABS` (its rows' handlers are `SettingsScreen` methods) and its panel objects.

The Settings page (#149) is one dark panel (`settings_backdrop` in `config/panels.yaml`, drawn by `ui/settings_backdrop.py`: x 190, y 190, 1540 x 700, corner radius 14, black at alpha 195, in the 1920x1080 layout; everything scales with `Game.ui_scale`, see "UI scale" below) with a darker strip on its left (300 px) holding the tabs one below the other, and the open tab's rows to its right. "SETTINGS" (centered, y 60) is the only title: the page has no logo (it doesn't extend `menu_chrome`; the other menu pages keep theirs). Back and Reset sit 24 px under the panel (y 914, 72 px high, Anton 34 text on both, colors, hover look, actions and keyboard order as before): Back 300 wide with its left edge on the panel's (x 190, as wide as the tab strip), Reset 340 wide with its right edge on the panel's (x 1390 to 1730). Credits' Back has the same size and text (300 x 72, Anton 34, at its old lower-left place); Back on the Play page stays in its button column (#134). The Play and Credits pages have no title of their own (#234): Continue sits where PLAY does on the main menu (so Back lands where SETTINGS is), and the credits scroller starts with the lockup, then Developer. The tabs (DISPLAY, AUDIO, GAME, CONTROLS, KEYS; five tabs fit) are listed in `SETTINGS_TABS` (`src/app/settings_tabs.py`). In `config/panels.yaml` each tab has a button `tab_<key>_button` (type `settings_tab`: no picture, a hoverable click target 300 x 76 at x 190, y 210 + 84 per tab, with an Anton 32 text child) and a group object `<key>_tab` (x 510, y 210, 1210 x 660, the same on every tab); the backdrop draws the tab's look (idle: light gray text; hovered or keyboard-focused: white text and a faint lighter background; open: yellow text, a lighter background and a yellow bar on its left edge). The text color is set from code by `SettingsTabs.refresh()` (pygamine #55, per-state text color, is open). A setting is one **row**: an invisible object `<name>_row` (1210 x 80, at y 80 per row inside its group; its `parent:` is the group) whose children are the line: the name `<name>_label_text` (Fira Sans 30, light gray, 32 px in from the left), and in the control column (the right 460 px, 24 px in from the edge, the same on every row and tab) either `< value >` (`_back_button` 56 x 56, `_value_text` Fira Sans Bold 34 white centered between the arrows, `_next_button`, each button with a `_text`) or a slider (`_slider` 330 x 28) followed by its percentage text. The templates for all of these are `settings_*` in `object_templates:` (copy an existing row and rename). Row numbers are in `config/panels.yaml`'s templates; the backdrop's own (tab and highlight colors, line inset) are constants at the top of `ui/settings_backdrop.py`. `SettingsTabs` shows only the open tab's group (a hidden object takes no events and isn't drawn; `Game.activate()` refuses inactive buttons) and highlights its button; Settings opens on DISPLAY (`SettingsScreen.open`). `SettingsTabs.refresh()` (every frame while Settings is open: `SettingsScreen.update()`, called by `Game.update()`; and when a tab opens or the focus moves) tells the backdrop which rows are visible, which tab is open or lit, and which **one** row is lit (a lighter background): the row under the mouse when the mouse moved last (`note_input()`, called from `Game.handle_event` for every event on every page, tracks whether the mouse or a key came last, so opening Settings with the keyboard lights the focus, and with a click the row under the mouse), else the row holding the keyboard focus. While a press that began on a slider is held, that slider's row stays lit wherever the pointer goes (`note_press()`). Enter and Space never act on anything but the lit row: a mouse move over a checkbox row (anywhere on it) gives its box the focus (`SettingsScreen._focus_hovered_checkbox()`, with the switch sound, on a move only, so the keyboard isn't pulled back to a resting mouse); when the mouse is over a row with no box (its name, value or slider) and the focus is on anything else (another row's button, Back, Reset or a tab), `refresh()` moves the focus to the open tab's button (Enter there only reopens the tab). Thin lines are drawn between the visible rows only (a line above a row only when the row above has the same left edge, so the KEYS tab's two columns don't get a line across). The keyboard controller (`SettingsScreen.controller`, not in `Game.menu_controllers`) is rebuilt on each tab change: tab buttons, the open tab's row buttons, Back, Reset (sliders can't take focus); Up/Down (and W/S) move through that list, so on the vertical strip Down walks the tabs and then into the rows, and each `< value >` row takes two stops (its `<`, then its `>`) and each checkbox row one (its box); Enter and Space press the focused button; Left/Right do nothing. Reset to default covers every tab. A tab lists its rows by name in `row_names` (top to bottom, sliders' rows too; `tests/test_settings_layout.py` checks it against the YAML) and its focusable buttons in `rows`. The web hides rows by name, `WEB_HIDDEN_ROWS` (Window size, Frame rate, Skip intro): `_PanelLoader` (in `game.py`) calls `close_hidden_rows` while the YAML is loaded, which moves the rows below a hidden row of any tab up by its pitch (a row's children move with it), `SettingsScreen._apply_web_display_rows` deactivates the row object, and the tab's `visible_rows` / `visible_row_names` leave it out of the keyboard order, the click dispatch and the backdrop's lines and highlight. `tests/test_settings_layout.py` checks the layout in both languages at 1920x1080 and 1280x720 on the desktop and in the fake browser: names end before their controls, every value fits between its arrows, everything is inside the panel (which touches neither the title nor Back and Reset), Back and Reset line up with the panel (edges, size, top, texts in both languages) and overlap neither the version label, the FPS counter nor the bottom-center notice and F11 label,  the panel, strip and control column don't move between tabs, rows are evenly spaced, the lit row follows the mouse or focus and never lands on a hidden row, and clicks and drags at the drawn places work.

To add a row to a tab (a row is three edits: its objects, its name and its entries): (1) copy a row's objects in panels.yaml into the tab's group (`parent: <key>_tab`, its own y: 80 more than the row above); (2) add its name to the tab's `row_names` in `SETTINGS_TABS` (without it the row gets no lines or highlight and `SettingsTabs.refresh()` raises `ValueError` once its button has the focus); (3) add one `SettingsRow(button, handler, arg)` per `<` / `>` button to that tab's `rows` (the `SettingsScreen` method that handles it, called as
`handler(arg)`; the same list gives the keyboard focus order and the click dispatch). A slider row has no `rows` entry (sliders take no focus), only the first two edits. A tab with no rows yet stays `shown=False` (its button hidden). The GAME tab's Language row (`language_*` objects, `SettingsScreen._cycle_language`, saved as `language`) is not a toggle: Reset returns it to English. A new setting also needs its reset line in
`Game.reset_settings` and its saving in `Game.save_settings`. The checkbox rows (the ON/OFF settings; DISPLAY: Show FPS, Reduce flashing, Version label; GAME: Skip intro, Pause on focus loss, Show tower ranges while placing, Hide tower panel while placing; CONTROLS: Edge scroll, Right-drag pan, see "Camera controls") are the `TOGGLE_SETTINGS` list in `settings_tabs.py`: add a key there (plus its default under `gameplay` in `config/settings.yaml` and the row's `<key>_row_button` and `<key>_check_button` objects, copied from a checkbox row in `config/panels.yaml`) and `Game.toggles` loads, saves, resets and shows it; the tab lists it with `toggle_rows(key)`. A checkbox row has no `< value >`: the box (`<key>_check_button`, 56 x 56 where a `>` would be, the pictures in `assets/images/ui/checkbox/`, state `CHECKED` or empty, set by `SettingsScreen.refresh_toggle_boxes()`; hover and keyboard focus swap in its lighter pictures) is the row's one keyboard stop, and `<key>_row_button` (a hoverable object with no picture, the whole row, so the hand shows on all of it) takes the mouse: a click anywhere on the row, the box included, calls `SettingsScreen._toggle_setting(key)` once (`SettingsScreen._row_activated`: the mouse goes to the area, only the keys to the box), which calls `Game.set_toggle`. A `SettingsRow` can be for one platform only (`platform="web"`/`"desktop"`): the Window mode row has its arrows on the desktop and the Fullscreen checkbox in the browser (`SettingsScreen._apply_web_display_rows` hides the other set). Skip intro is read once at startup (no `SplashScreen` is built when on, so `run()` opens the menu at once). Pause on focus loss: a `WINDOWFOCUSLOST` event only marks a pending loss, and `Game._sync_focus()` (each `update()`) opens the pause menu if `pygame.key.get_focused()` is still False, in a battle with no popup open (so F11's focus blip doesn't pause; it never resumes on focus back, and a mouse press within `REFOCUS_CLICK_WINDOW_MS` of refocusing a focus-loss pause is swallowed). On the web the browser decides instead: `web.watch_focus()` (page script on `visibilitychange` and `blur`) latches a loss, `_sync_focus()` pauses on the latch even if the page is focused again (a hidden tab runs no frames), and the refocus-click swallow is armed when `web.is_page_focused()` turns true again. `Game._window_focused` is read from `get_focused()` (the browser's focus on the web) each update and stops camera edge scrolling whatever the toggle says. Hide tower panel while placing (GAME, off by default) is read by `Game._placement_hidden_groups()` each `_update_game()`: while a tower is being placed (`TowerPlacementController.is_construct_mode()`) the HUD groups in `hud_slide.PLACEMENT_HIDDEN` (level, lives, tower info, controls; never the money counter) slide away through `HudSlide.set_placement_hidden()`, plus the tower bar with the setting on; they take no clicks, hover or tooltip until placement ends, independently of Tab, and the selected tower's sell/upgrade buttons are not drawn (a pick also clears `selected_tower`, so no range ring of a selected tower stays). Show tower ranges while placing (GAME, off by default; `show_tower_ranges_while_placing`, replacing #132's "Keep selection while buying"; an old settings file's `keep_selection_while_buying` is ignored) is read by `Game._show_placement_ranges()` in each `BattleSimulation._draw_battle()`: while a tower is being placed and it is on, the ranges of all ground towers (planes and a destroyed tower not yet removed are left out) are drawn as one merged area by `Game.range_area` (`ui/range_area.py`, #226): a light white tint that is no stronger where ranges overlap, one thin white edge around the outside, a heavy cannon's blind spot a gap (with an edge) only where no other tower covers it. It is drawn after the terrain and before any tower; the cursor's green/red ring and a selected tower's ring (`draw_range()`, `ui/range_ring.py`) are separate and unchanged; the menu demo never shows it. `RangeArea` builds the area from pygame masks into one translucent surface in zoomed map pixels (a tower's center is its position times the zoom, rounded; `ALPHA_BLIT` on the blit), covering the view plus `MARGIN_FRACTION` on each side, and rebuilds it only when the towers' positions or ranges, the zoom, the view size change or the view leaves the covered part, so panning within the margin only shifts it (`rebuilds` counts builds; tested in `tests/test_range_area.py`). Its memory is 1.96 times the view at 4 bytes a pixel (15.5 MiB at 1080p) plus at most 4 MiB of disc masks; the ring cache of `range_ring.py` (16 MiB) now only holds the cursor's and the selected tower's rings. UI scale (DISPLAY, `< 100% >`; `ui_scale_*` objects, `SettingsScreen._cycle_ui_scale`, `src/app/ui_steps.py`, saved as `ui_scale`) is a step of `ui_steps.STEPS` (80 / 90 / 100 / 110 / 125; a missing or invalid saved value loads `ui_steps.default_step()`, Reset too: 100 on the desktop, 125 on the web, read at call time; a valid saved step is kept on both). It is the one place for the base too: 100% is `BASE_PERCENT` (80) of the authored layout, so 125% is exactly the authored size. `Game._load_panel_layout()` sets `loader.scale` (and `ui_scale`) to the fit to the canvas times `ui_steps.factor(step)`, at least `MIN_SCALE` (1/3, the smallest the nine-slice buttons draw at: below 800x450 at 100% several steps look the same, and the layout overflows only below 640x360). `Game.ui_scale_step` is the step the player *chose* (the row shows and saves it); `_applied_ui_step` is what the panels were built at. A click on the row (`Game.choose_ui_scale`) changes the first at once and `_tick_ui_scale()` (called from `update()` with the measured frame time) rebuilds `ui_steps.APPLY_DELAY_MS` (600 ms) after the *last* click, so `>` can be clicked again in the same place; going back to the applied step cancels it, a held mouse button postpones it to the release. `Game.apply_ui_scale()` (leaving Settings by any route, a tab switch) and `_set_ui_scale(step)` (Reset, tests) rebuild at once, through `_reflow_panels()`, the path a window resize takes (it keeps the open tab, the focus and the run); every panel rebuild uses the chosen step and clears a pending one. What the loader doesn't scale is scaled in code: text `padding` (`_PanelLoader._preprocess`), the 1-4 badges (`TowerPlacementController.set_ui_scale`, `shortcut_overhang()` also sets the tower bar's slide margin), the "-$N" (`SpendFeedback.ui_scale`) and the tooltip gap; things at map positions (sell/upgrade buttons, HP labels, "+$N", effects) are not scaled. **Corner objects** (the music button, `level_text`, `live_text`, `coin_text`, `tower_info_bg`) are children of the invisible `ui_corner` object (`CORNER_ANCHOR`, first object of each panel in `CORNER_PANELS`; `size: WINDOW` at [0, 0] while loading, so its position isn't remapped, collapsed to a point after): the loader scales a child's inset from its parent's origin, where a window-parented object is remapped about the screen's center and drifts from the corner. A new top-left object needs `parent: ui_corner`. Frame rate (DISPLAY, `< 165 (SCREEN) >`; `frame_rate_*` objects, `SettingsScreen._cycle_frame_rate`, `src/app/frame_rate.py`) is not a toggle: `Game.frame_rate` holds a *choice* (`"screen"`, `"no limit"` or a number, saved as `frame_rate`; exactly what the player picked, never rewritten by a lookup, and `"screen"` only when the player picks the screen entry) and `FrameRateOptions` is the one place that knows the list (`FRAME_RATES`, the screen's `refresh_rate()` added in order when it isn't in it, then No limit) and which entry a choice means *on this screen*: a number equal to the refresh rate is the screen entry, never a second one, and a number with no entry here acts as the default (the stored value stays). The default `"screen"` follows the monitor (a plain cap at the refresh rate, marked "(SCREEN)"; with no known refresh rate a plain `window.fps` from `config/settings.yaml`, which must be one of `FRAME_RATES`); a missing or invalid saved value loads it. `Game._apply_frame_rate()` re-reads `refresh_rate()` and calls `set_fps_limit()` at startup, in `on_canvas_resized()` (the canvas size changed), after every window mode change (`Game` overrides `set_fullscreen`, `set_borderless_fullscreen` and `set_windowed`, which F11, the Window mode row, Reset and saved modes all go through; fullscreen and borderless share a canvas size, so the engine's hook alone misses them) and when Settings opens (`Game.update_frame_rate()` also refreshes the row); it is only a frame cap, the game never calls `set_vsync()` and the word VSync appears in no text. Scripts that need no cap call `game.set_fps_limit(None)` after their last resolution change. Show FPS (`show_fps`, off by default) draws `ui/fps_counter.py`'s `FpsCounter`, the engine's measured `Application.fps` sampled every `REFRESH_MS`, cached until the number changes, by `Game._draw_fps_counter()`: top-right, in a battle left of the HUD control panel (which owns that corner) and level with its top, font size and margin scaled by `ui_scale` like the version label's (`Game.ui_scale`, set by `_load_panel_layout`), over the HUD and under the popups, skipped while F1's panel is on. Version label is `Game.set_toggle("version_label", on)`, which sets `version_label.enabled` (the engine's `VersionLabel`, `v1.1.0` in a packaged build or the web, `v1.1.0-dev` from source, read from `pyproject.toml`, which `chokepoint.spec` and `scripts/build_web.py` bundle; `Game.draw()` draws it on every menu panel and never in a battle, its popups included; `ui_scale` follows the panel loader's scale; ADR 0007 in the engine). Reduce flashing is `Game.set_toggle("reduce_flashing", on)`, which sets the `reduce_flashing` flag of the game's and the menu demo's feedback classes (`BattleSimulation.set_reduce_flashing()`). The panel loader
links each `parent:` child to its parent, so a parent's `active` covers its children.

### Camera controls

Settings > CONTROLS (#119): the `edge_scroll` and `drag_pan` checkboxes (`TOGGLE_SETTINGS`, both on by default) and the Scroll speed and Drag speed sliders (`app/camera_settings.py`: `SPEED_SETTINGS`, 25 to 200% in steps of 5, default 100, saved as whole percents `scroll_speed` and `drag_speed`; the slider's 0..1 maps to the percent only there, and `SettingsScreen._on_speed_changed` moves the head onto the stored step). `Game._apply_camera_settings()` hands them to pygamine's `Camera` (`edge_scroll_enabled`, `drag_pan_enabled`, `speed` = `camera.speed` in `config/settings.yaml` times Scroll speed, `drag_pan_sensitivity` = Drag speed; the menu demo's camera is untouched). Scroll speed also drives the keyboard camera, and the speeds work with their checkbox off. The keyboard camera (`app/keyboard_camera.py`, `Game._scroll_camera()` each `_update_game()`): the move keys (W/A/S/D by default, rebindable in KEYS, `KeyBindings.keys_for()`) and the arrows read from `pygame.key.get_pressed()` each frame (so no release can be lost to a popup, a page change or focus loss), not from key events; a diagonal has the same total speed, opposite keys cancel, a key and its arrow count once, and Ctrl, Alt or Meta held means no scroll. Edge scroll and the keyboard run while the run is paused or a tower is being placed, never behind a popup (pause menu, victory, game over) or with the window unfocused; the keyboard also not during a right-drag. Edge scroll plus keyboard stay within `camera.speed` on each axis. The step goes through `Camera.center_on()` (pygamine has no public "move by"). The camera gets each button and motion event's own position (`GameEventsMixin._canvas_position()`: `event.pos` through the mouse's `offset` and `scale`, as `Mouse.update()` does; `mouse.position` is read before the frame's events are pumped, so it can be a motion behind; the wheel uses the live position). A right-button release that ended a drag is not a right-click: `Game._right_dragged` is set when a camera event leaves it dragging, cleared by every right press and every right release (also one a popup or another page gets, in `handle_event`), and passed as `ended_drag` to `TowerPlacementController.handle_event`, which then keeps the placement and the selection (also when a popup interrupted the drag). A right press on the HUD (`is_over_ui()`) is shown to the camera as outside the map, so it starts no drag; a drag that began on the map may pass over the HUD. While the right button is held and a popup, another page or lost focus blocks the camera, `Game.update()` makes it forget the press (`_end_drag_without_release`), a pending one too, so the map can't jump when the block ends. Tests: `tests/test_camera_controls.py`.

### Key bindings

Settings > KEYS (#129): two columns of seven rows (`LEFT_COLUMN`, `RIGHT_COLUMN` in `src/app/key_bindings.py`, the one list of actions and default keys; the keyboard focus goes down the left column, then the right). `KeyBindings` wraps pygamine's `InputMap`; the hotkeys (`game_events.py`), `TowerPlacementController` (tower keys and the 1-4 badges, which show `key_label()` of the player's key), the keyboard camera (`keys_for()` with `get_pressed()`) and the tab all ask it. Rules stay with the callers (U and Shift are plain presses, Space and the tower keys unchanged). Left and right Shift are one key (`canonical()`); Esc and F11 are locked actions with a row of their own, F1, F2 and the modifiers are reserved with no row, the arrows and number pad are fixed alternates. Saved as `key_bindings` in the settings file; a broken entry loads the defaults (`KeyBindings.load()`); Reset calls `reset()`. `KeyRebinder` (`app/key_rebinder.py`) holds the waiting row and the swap question; `SettingsScreen` routes events to it first (a KEYUP of the bound key is held back so it can't press the focused row). The engine handles Esc and F11 before `handle_event`: `Game.on_exit_request` cancels a wait first and `Game.cycle_window_mode` does nothing while one waits. The keycaps are drawn in code (`ui/keycaps.py`, Fira Sans Bold, no images; names from `app/key_names.py` and `keys.*` in `config/lang`, upper-cased by `format.upper_from/upper_to` for Turkish). The `key_caps` panel type reads `SettingsScreen.key_caps()`. Tests: `tests/test_key_bindings.py`, `tests/test_keys_tab.py`.

### Towers

- Ground towers' barrels turn smoothly (cosmetic): `aim_angle` is the target's direction, set each tick; the drawn `barrel_angle` turns toward it at `TURN_RATE_DEG_PER_S` of game time, the shortest way, at most one tick's worth per update (so a tower built mid-run doesn't snap). Firing never waits for it. `RotatableObject.rotate_to_angle_cached` draws 2° steps, redraws only when the (image, step) pair changes, and takes rotated images from a shared LRU cache (`MAX_CACHED_ROTATIONS`), re-centered on the position. The missile still spawns at the tower's center: moving it to the barrel tip would change damage timing
- Types 1 & 3 deal instant-hit damage to the target whichever way the barrel points (the `MuzzleFlash` is cosmetic)
- Type 4: plane that flies across the map, dropping `Bomb` projectiles (splash damage) along its path, only those that land on the map even at the fastest game speed (`Bomb.landing_offset` at `MAX_GAME_SPEED`: a bomb drifts on with the plane's momentum). Bombs still falling when the plane leaves the map and is removed carry on and land as usual (credited to the departed plane)

Shots in flight outlive their shooter: when a plane leaves the map, a tower is sold or destroyed, or a tank dies or escapes, its shots still flying (bullets with `outlives_source = True`: `Projectile`, `Bomb`, `TankBullet`; not the instant-hit muzzle flashes) are adopted where the source is removed (`_tower_removed` for a plane or a destroyed tower, `_tower_sold` from the placement controller, `_tank_removed` on a tank's death or escape) and listed in `BattleSimulation.orphan_shots`. They hit as they would have, credited to the departed source. A tower's orphans update in its old place in the tower order, so the same shot lands first and takes the kill. Tank shells update at the start of the enemy phase, before a cleared wave can auto-pause the run. They are drawn with the towers' or the enemies' bullets. Shots in flight aren't saved; `_clear_orphan_shots()` drops them on new game, load and each new menu demo run

Targeting goes through per-tick spatial grids (`src/gameplay/combat/targeting.py`): `BattleSimulation` builds an `EnemyGrid` for ground towers in `_update_towers` and a `TowerGrid` (as `tower_grid`) for tanks in `_update_enemies`. They must pick exactly what a full scan would (nearest, first in list on a tie, inclusive range; a tower's optional blind spot, `min_ranges` in `config/towers.yaml` -- only the heavy cannon has one -- is exclusive at its edge: targetable when `min_range < distance <= range`); `tests/test_targeting.py` checks that against the old algorithms.

### Debug keys

F1 and F2 are pygamine's (its ADR 0014); the game adds the battle's part in `src/ui/debug_borders.py`.
**F1** shows the engine's panel (frame times, window, panel, version) with three more lines during a
battle, from `Game.debug_lines()`: enemies, towers (ground and planes) and shots in flight (orphans
included, muzzle flashes not), counted by `count_lines()`; `Game.draw_debug()` keeps the mouse and
camera info block at the top left. **F2** outlines the HUD's objects (the engine) and, in a battle with
no popup open, the world's sprites: `Game._draw_world_borders()` calls `draw_world_borders()` at the
end of `_draw_game()`, so the HUD and popups cover the outlines like they cover the sprites (not in the
engine's `draw_debug_borders()` hook, which runs after them; the menu demo has none). Colors: green =
the sprite as drawn (`Camera.draw()`'s box; a turret's platform, a tank's turret and a plane's shadow
get their own), red = the area a shot uses (a missile's or shell's `EXPLODE_DISTANCE`, a bomb's
`radius`), cyan = the click area (`click_rect()` and `tile_rect()` in `tower_placement.py`, which the
clicks use; a ground tower's tile coincides with its platform's green box, so there the shared edge
alternates cyan and green dashes), white cross = the `position` that distances use, magenta = the range (a plane's is its
splash radius) and a cannon's blind spot, only for the hovered and the selected tower, yellow = the
object under the mouse (`TowerPlacementController.object_at()`, the click order; none over the HUD or the selected tower's sell/upgrade buttons) with a label. The
numbers must come from the game's own constants and methods, not copies; `tests/test_debug_borders.py`
draws each part (sprite, platform, turret, shadow) alone and compares its box with its own pixels. Nothing runs with both keys off.

### Projectiles / IGameContext

`Projectile` and `MuzzleFlash` (in `src/gameplay/combat/projectile.py`) receive an `IGameContext` on `update()`. `Game` satisfies this protocol via `.enemies`, `.towers`, `.tower_grid` (this tick's `TowerGrid` or `None`, which tanks use), `.speed`, `.time_ms`, `.map_width`, `.map_height`, `.increase_money()`, `.bomb_landed()`, `.target_hit()` and `.tower_destroyed()`. This avoids circular imports — projectiles never import `Game`. A shot's shared helpers (`discard_shot`, `is_out_of_bounds`) are in `gameplay/combat/shots.py`; `SfxPlayer` (`play_sfx`) in the same `domain/protocols.py` types the `audio` that towers and the placement controller take.

Tower lookups are `TowerConfig` methods taking the 1-based type and level (`range_at(type, level)`, `buy_price(type)`, `price_at`, ...); don't index its lists with `type - 1`. The tower type numbers (`GUN_TYPE`, `MISSILE_TYPE`, `CANNON_TYPE`, `PLANE_TYPE`, `GROUND_TOWER_TYPES`, `MUZZLE_FLASH_TYPES`) are in `domain/game_state.py`. Enemies are created by `create_enemy()` (`gameplay/combat/enemy_factory.py`, which also holds `TANK_TYPES`): the wave manager and the save's restore both use it.

### Config files

`docs/stats/` (the stats reference) is generated from `towers.yaml`, `enemies.yaml`, `waves.yaml`
and `settings.yaml` by `scripts/gen_stats.py`: after a config change run
`uv run python scripts/gen_stats.py` and commit the pages; `tests/test_stats_docs.py` runs `--check`
in CI. It also draws the tower and enemy pictures in `docs/stats/images/` from the asset keys in
`config/assets.yaml` (platform plus turret, as the game draws them) and `--check` compares them as
decoded pixels, not PNG bytes. `.github/workflows/wiki.yml` mirrors the pages and pictures to the GitHub wiki on a push to `main`.

### Simulation timing

Gameplay runs on a fixed tick, independent of the frame rate: `Game.update()` measures real frame time and `_update_game()` runs one `_tick()` per `TICK_MS` of it (`TICKS_PER_SECOND = 165` in `util/constants.py`, the frame cap the per-tick speeds were tuned at; the Frame rate setting changes how often the game draws, never the game speed, tested in `tests/test_frame_rate.py`). Each tick advances `GameState.time_ms` by `TICK_MS × speed` while the game is started, then updates towers and enemies.

- Per-tick motion (enemy/projectile/plane/bomb speeds in code and config) is multiplied by `speed`.
- Every gameplay timer (spawn intervals, reloads, tank fire, fuses, flashes, wave delays) compares against game time (`game_state.time_ms`, `ctx.time_ms`, or an owner's `.now`), never `pygame.time.get_ticks()`, so pausing freezes it and x2/x4 runs it faster in step with motion.
- Input-driven motion (camera edge scroll, the keyboard camera, the menu demo's camera) follows real time instead.
- Tests set game time directly (`gs.time_ms`, `ctx.time_ms`, `tower.now`); the `fake_ticks` fixture only drives the wall clock `update()` reads.

### Adding a new tower type

1. Add stats to `config/towers.yaml`
2. Subclass `BaseTower` (or reuse `GroundTower` if behavior matches)
3. Register in `TowerFactory.create()`
4. Add assets to `config/assets.yaml`: sprites in `assets/images/towers/`, the buy button in `assets/images/hud/tower_bar/`
5. Add buy button to `config/panels.yaml` and price display to `GameHUD`