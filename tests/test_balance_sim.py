"""scripts/balance_sim.py (#70): a tiny run plays through, its output is
the same for the same seed, and the bots buy through the game's rules."""

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def sim():
    return _load("balance_sim")


def _quiet(*args):
    pass


def _starting_money():
    from util.config_loader import gameplay_settings

    return gameplay_settings()["starting_money"]


@pytest.mark.slow
def test_tiny_run_is_deterministic_and_writes_its_tables(sim, tmp_path):
    outputs = []
    for run in ("a", "b"):
        out = tmp_path / run
        (result,) = sim.run(["gun_cannon"], waves=3, seed=5, out=out, report=_quiet)
        outputs.append({p.name: p.read_bytes() for p in sorted(out.iterdir())})
    assert outputs[0] == outputs[1]
    assert sorted(outputs[0]) == [
        "gun_cannon.csv",
        "income.png",
        "lives_left.png",
        "pressure.png",
        "report.md",
        "threat.png",
    ]
    report = outputs[0]["report.md"].decode()
    assert "![Lives left per wave](lives_left.png)" in report
    assert report.index("## Charts") < report.index("## Summary")

    assert [row["wave"] for row in result.rows] == [1, 2, 3]
    assert result.died_at is None
    first = result.rows[0]
    # The opener's guns came out of the starting money.
    assert first["spent"] == _starting_money()
    assert first["killed"] + first["escaped"] == 6  # wave 1: six grunts
    assert first["dmg_gun"] > 0 and first["dmg_cannon"] == 0
    assert "| gun_cannon | cleared 3 of 3 |" in outputs[0]["report.md"].decode()


def _fake_result(name, died_at, lives):
    from types import SimpleNamespace

    rows = [
        {
            "wave": wave,
            "lives": lives[wave - 1],
            "earned": 50 * wave,
            "spent_total_gun": 200 * wave,
            "spent_total_plane": 0,
        }
        for wave in range(1, len(lives) + 1)
    ]
    return SimpleNamespace(strategy=name, died_at=died_at, rows=rows)


def test_charts_are_written_at_a_fixed_size_and_are_byte_stable(tmp_path):
    charts = _load("balance_charts")
    results = [
        _fake_result("gun_spam", None, [10, 10, 9, 9]),
        _fake_result("minimal", 3, [10, 4, 0]),
    ]
    for run in ("a", "b"):
        (tmp_path / run).mkdir()
        written = charts.write_charts(results, 4, tmp_path / run)
    assert [c.file for c in written] == [
        "lives_left.png",
        "income.png",
        "threat.png",
        "pressure.png",
    ]
    for chart in written:
        data = (tmp_path / "a" / chart.file).read_bytes()
        assert data == (tmp_path / "b" / chart.file).read_bytes()
        assert data[:8] == bytes([0x89]) + b"PNG\r\n" + bytes([0x1A]) + b"\n"
        # The IHDR chunk: width and height.
        assert (
            int.from_bytes(data[16:20], "big"),
            int.from_bytes(data[20:24], "big"),
        ) == (charts.WIDTH_PX, charts.HEIGHT_PX)
        assert b"Software" not in data


def test_threat_is_the_total_scaled_hp_of_a_wave():
    charts = _load("balance_charts")
    # Wave 1: six grunts of 20 HP. Wave 2: nine grunts at 20 * 1.25 = 25 HP.
    assert charts.threat_per_wave(2) == [6 * 20, 9 * 25]


def test_money_spent_and_earned_add_up(sim):
    (result,) = sim.run(["missile"], waves=2, seed=1, report=_quiet)
    money = _starting_money()
    for row in result.rows:
        money += row["earned"] - row["spent"]
        assert row["money"] == money
        # All income is kill money, credited to the tower that killed.
        assert row["earned"] == sum(
            row[f"earned_{name}"] for name in ("gun", "missile", "cannon", "plane")
        )


def _new_sim(sim):
    import random

    from app.game import Game

    bots = sys.modules["balance_bots"]
    game = Game()
    game._start_new_game()
    line = game.game_state.flight_line.points
    tiles = bots.rank_tiles(game.tilemap, game.tower_config, random.Random(0), line)
    return game, sim.Sim(game, tiles)


def test_bot_waits_for_money_and_uses_the_placement_rules(sim):
    bots = sys.modules["balance_bots"]
    game, s = _new_sim(sim)
    game.game_state.money = 150
    assert s.apply(bots.Place(bots.GUN)) == bots.DONE
    assert s.apply(bots.Place(bots.GUN)) == bots.WAIT  # 50 left: saves up
    assert game.game_state.money == 50
    (tower,) = game.towers
    assert game.tilemap.buildable_grid[tower.row][tower.col]
    # Its tile is taken now: the next gun goes elsewhere.
    game.game_state.money = 100
    assert s.apply(bots.Place(bots.GUN)) == bots.DONE
    assert len({(t.row, t.col) for t in game.towers}) == 2
    assert s.apply(bots.Upgrade(bots.GUN)) == bots.SKIP  # guns have one level


class _FakeSim:
    """Records the steps a bot plays; money decides DONE or WAIT."""

    def __init__(self, level, money):
        self.gs = type("GS", (), {"level": level, "lives": 10})()
        self.money = money
        self.played = []

    def apply(self, step):
        bots = sys.modules["balance_bots"]
        if self.money <= 0:
            return bots.WAIT
        self.money -= 1
        self.played.append(step)
        return bots.DONE


def test_bot_plays_its_opener_then_switches_cycle_at_the_phase_wave(sim):
    bots = sys.modules["balance_bots"]
    bot = bots.StrikeGuns()
    early = _FakeSim(level=5, money=len(bots.GUN_OPENER) + 3)
    bot.act(early)
    assert early.played == [bots.Place(bots.GUN)] * (len(bots.GUN_OPENER) + 3)
    late = _FakeSim(level=bots.STRIKE_FROM_WAVE, money=3)
    bot.act(late)
    # The strike phase starts from its own first step.
    assert late.played == [bots.UnlockStrike()] + [bots.Place(bots.GUN)] * 2


# ── the new-player bots (#299) ────────────────────────────────────────────────


def test_the_late_builder_spends_once_per_wave_some_time_after_it_began(sim):
    bots = sys.modules["balance_bots"]
    bot = bots.NewLate()
    fake = _FakeSim(level=1, money=2)

    def look(at_ms, money=None):
        fake.gs.time_ms = at_ms
        if money is not None:
            fake.money = money
        before = len(fake.played)
        bot.act(fake)
        return len(fake.played) - before

    assert look(0) == 0  # presses start with nothing built
    assert look(bots.LATE_BUILD_MS - 1) == 0
    assert look(bots.LATE_BUILD_MS) == 2  # everything the money buys
    assert look(bots.LATE_BUILD_MS + 60_000, money=1) == 0  # not this wave
    fake.gs.level, start = 2, bots.LATE_BUILD_MS + 70_000
    assert look(start) == 0
    assert look(start + bots.LATE_BUILD_MS) == 1


def test_random_spots_reach_the_path_and_come_from_the_seed(sim):
    import random

    bots = sys.modules["balance_bots"]
    game, s = _new_sim(sim)

    def tiles(seed):
        rng = random.Random(seed)
        line = game.game_state.flight_line.points
        return bots.rank_tiles(game.tilemap, game.tower_config, rng, line)

    key = (bots.GUN, "random")
    assert tiles(1)[key] == tiles(1)[key] != tiles(2)[key]
    # The same tiles as "any" (they all reach the path), in another order.
    best = tiles(1)[(bots.GUN, "any")]
    assert sorted(tiles(1)[key]) == sorted(best) and tiles(1)[key] != best
    assert s.apply(bots.Place(bots.GUN, "random")) == bots.DONE
    (tower,) = game.towers
    assert (tower.row, tower.col) == s.tiles[key][0]


@pytest.mark.slow
@pytest.mark.parametrize("name", ["new_late", "new_spots"])
def test_a_new_player_clears_wave_10_with_half_the_lives(sim, name):
    """The owner's goal for the first waves (#299), on the report's seed.
    Leaks are fine; if a balance change breaks this, change the balance, not
    the bot."""
    (result,) = sim.run([name], waves=10, report=_quiet)
    assert result.died_at is None
    assert result.rows[-1]["wave"] == 10 and result.rows[-1]["lives"] >= 5


def test_no_sudden_jump_in_threat_between_waves_10_and_14():
    """Waves 11 to 13 lead evenly from the learning waves to wave 14 (#299)."""
    hp = _load("balance_charts").threat_per_wave(14)
    for wave in range(11, 15):
        assert 1 < hp[wave - 1] / hp[wave - 2] <= 1.75, f"wave {wave}"


def test_every_strategy_has_its_own_chart_color(sim):
    colors = _load("balance_charts").COLORS
    assert set(colors) == set(sim.STRATEGIES)
    assert len(set(colors.values())) == len(colors)


def test_upgrade_picks_the_first_bought_standing_tower(sim):
    bots = sys.modules["balance_bots"]
    game, s = _new_sim(sim)
    game.game_state.money = 10_000
    for _ in range(3):
        assert s.apply(bots.Place(bots.MISSILE)) == bots.DONE
    first, second, third = s.bought
    assert game.towers[0] is third  # the controller lists them newest first
    first.decrease_hp(first.hp, game)  # the first one bought is a wreck
    assert s.apply(bots.Upgrade(bots.MISSILE)) == bots.DONE
    assert (first.level, first.hp, second.level, third.level) == (1, 0, 2, 1)
    assert s.apply(bots.Upgrade(bots.MISSILE)) == bots.DONE
    assert third.level == 2  # the lowest level goes first
    # All destroyed: nothing left to upgrade.
    second.decrease_hp(second.hp, game)
    third.decrease_hp(third.hp, game)
    assert s.apply(bots.Upgrade(bots.MISSILE)) == bots.SKIP
    assert s.totals()["lost"] == 3


def test_the_strike_is_bought_and_upgraded_by_the_games_rules(sim):
    bots = sys.modules["balance_bots"]
    game, s = _new_sim(sim)
    price = game.strike_config.price
    assert s.apply(bots.UpgradeStrike("bombs")) == bots.SKIP  # still locked
    game.game_state.money = price - 1
    assert s.apply(bots.UnlockStrike()) == bots.WAIT
    game.game_state.money = price
    assert s.apply(bots.UnlockStrike()) == bots.DONE
    assert game.game_state.air_strike.unlocked and game.game_state.money == 0
    assert s.apply(bots.UnlockStrike()) == bots.SKIP
    assert s.apply(bots.UpgradeStrike("squadron")) == bots.WAIT
    upgrade = game.strike.next_price("squadron")
    game.game_state.money = upgrade
    assert s.apply(bots.UpgradeStrike("squadron")) == bots.DONE
    assert game.strike.plane_count == 2
    assert s.spent_by_type[bots.PLANE] == price + upgrade


def test_the_strike_fires_only_when_ready_with_enemies_on_the_line(sim):
    from gameplay.combat.enemy import Enemy

    game, s = _new_sim(sim)
    game.game_state.air_strike.unlocked = True
    s.use_strike()  # nobody to hit
    assert not s.bought

    path = game.tilemap.waypoints
    for i in range(6):
        enemy = Enemy(i, 1, 1, path, game.assets)
        enemy.position = path[0].lerp(path[1], i / 20)
        game.enemies.append(enemy)
    s.use_strike()
    assert (
        [t.is_flying for t in game.towers] == [True] == [t.is_flying for t in s.bought]
    )
    s.use_strike()  # cooling down
    assert len(game.towers) == 1


def test_a_stuck_wave_raises_instead_of_spinning(sim, monkeypatch):
    import pytest

    from app.game import Game

    monkeypatch.setattr(sim, "MAX_WAVE_TICKS", 50)
    # A game that never starts: its clock stands still, like a pause the
    # simulator doesn't undo.
    monkeypatch.setattr(Game, "_set_started", lambda self, started: None)
    with pytest.raises(RuntimeError, match="hasn't ended after 50 ticks"):
        sim.run_strategy("gun_spam", waves=1)


# ── --watch (#100) ────────────────────────────────────────────────────────────


def test_watch_needs_exactly_one_strategy(sim, capsys):
    with pytest.raises(SystemExit):
        sim.parse_args(["--watch"])
    assert "--watch needs exactly one --strategy" in capsys.readouterr().err
    assert sim.parse_args(["--watch", "--strategy", "minimal"]).watch


def test_watched_run_draws_writes_nothing_and_leaves_saves_alone(
    sim, tmp_path, monkeypatch, capsys
):
    from app.game import Game
    from smoke_test import snapshot  # scripts/ is on sys.path via balance_sim

    real_saves = sim.ROOT / "saves"
    before = snapshot(real_saves)
    drawn = []
    real_draw = Game.draw
    monkeypatch.setattr(Game, "draw", lambda self: drawn.append(1) or real_draw(self))
    out = tmp_path / "out"
    sim.main(["--watch", "--strategy", "gun_spam", "--out", str(out)], frames=5)
    assert len(drawn) == 5
    assert not out.exists()
    assert snapshot(real_saves) == before
    assert "gun_spam: stopped (watched; nothing written)" in capsys.readouterr().out


def _watcher(sim, monkeypatch, waves=1):
    import pygame

    watch = _load("balance_watch")
    run = sim.StrategyRun(
        "gun_spam",
        waves,
        game_class=watch.watched_game_class(sim._sim_game_class()),
        keep_camera=True,
    )
    watcher = watch.Watcher(run, lambda: sim.watch_summary(run))
    # The mouse rests mid-window: no edge scrolling.
    center = watcher.game.window.get_rect().center
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: center)
    return watcher, pygame


def _key(pygame, key, text=""):
    return pygame.event.Event(pygame.KEYDOWN, key=key, unicode=text)


def test_watch_keys_pause_change_speed_and_quit(sim, monkeypatch):
    watcher, pygame = _watcher(sim, monkeypatch)
    gs = watcher.game.game_state
    assert gs.speed == 4  # the bot's default speed
    watcher.handle_event(_key(pygame, pygame.K_MINUS, "-"))
    watcher.handle_event(_key(pygame, pygame.K_MINUS, "-"))
    watcher.handle_event(_key(pygame, pygame.K_MINUS, "-"))
    assert gs.speed == 1  # stops at x1
    watcher.handle_event(_key(pygame, pygame.K_EQUALS, "+"))
    assert gs.speed == 2
    # Paused: the game's ticks are dropped, fast-forward too.
    watcher.handle_event(_key(pygame, pygame.K_SPACE, " "))
    watcher.handle_event(_key(pygame, pygame.K_f, "f"))
    ticks = watcher.run.result.ticks
    for _ in range(3):
        watcher.frame()
    assert watcher.run.result.ticks == ticks
    watcher.handle_event(_key(pygame, pygame.K_SPACE, " "))
    watcher.frame()
    assert watcher.run.result.ticks > ticks  # fast-forward ticks on
    watcher.handle_event(_key(pygame, pygame.K_ESCAPE))
    assert not watcher.running


@pytest.mark.slow
def test_watched_run_matches_headless_and_shows_its_summary(sim, monkeypatch):
    watcher, pygame = _watcher(sim, monkeypatch)
    camera = watcher.game.camera
    view = (pygame.Vector2(camera._offset), camera.scale)
    summaries = []
    real_render = watcher._render_summary
    monkeypatch.setattr(
        watcher, "_render_summary", lambda: summaries.append(1) or real_render()
    )
    watcher.handle_event(_key(pygame, pygame.K_f, "f"))
    for _ in range(2_000):
        watcher.frame()
        if watcher.run.finished:
            break
    assert watcher.run.finished
    # The bot bought towers, but the camera stayed where the viewer left it.
    assert watcher.run.sim.bought
    assert (pygame.Vector2(camera._offset), camera.scale) == view
    for _ in range(3):
        watcher.frame()
    assert summaries == [1]  # built once, then reused
    # Nothing left to pause or fast-forward.
    watcher.handle_event(_key(pygame, pygame.K_SPACE, " "))
    watcher.handle_event(_key(pygame, pygame.K_f, "f"))
    assert not watcher.paused and not watcher.fast_forward
    headless = sim.run_strategy("gun_spam", waves=1)
    assert watcher.run.result.rows == headless.rows
    assert watcher.run.result.ticks == headless.ticks
    lines = sim.watch_summary(watcher.run)
    assert lines[0] == "gun_spam: cleared 1 of 1"
    assert "Waves cleared: 1" in lines


def test_the_strike_is_not_aimed_at_planes(sim):
    from balance_strike import best_line

    from gameplay.combat.enemy_factory import create_enemy

    game, s = _new_sim(sim)
    game.game_state.air_strike.unlocked = True
    line = game.game_state.flight_line.points
    for i in range(6):
        plane = create_enemy(i, 7, 1, line, game.assets)
        plane.position = line[0].lerp(line[1], i / 20)
        game.enemies.append(plane)
    s.use_strike()
    assert not s.bought
    strike = game.strike
    tilemap = game.tilemap
    size = (tilemap.map_width, tilemap.map_height)
    assert best_line(strike, game.enemies, tilemap.waypoints, size) is None

    walker = create_enemy(9, 1, 1, game.tilemap.waypoints, game.assets)
    game.enemies.append(walker)
    assert best_line(strike, game.enemies, tilemap.waypoints, size)[0] == 1
    s.use_strike()  # one enemy is left to hit: every one there is
    assert len(s.bought) == 1


def test_the_air_ring_is_beside_the_planes_line(sim):
    import balance_bots as bots
    from pygame.math import Vector2

    from gameplay.path_geometry import distance_to_path

    game, s = _new_sim(sim)
    ring = s.tiles[(bots.MISSILE, "air")]
    line = game.game_state.flight_line.points
    reach = game.tower_config.range_at(bots.MISSILE, 1)
    away = [distance_to_path(Vector2(c * 64 + 32, r * 64 + 32), line) for r, c in ring]
    assert len(ring) > 20
    assert max(away) <= reach
    assert max(away[:5]) < reach / 2
    game.game_state.money = 10_000
    assert s.apply(bots.Place(bots.MISSILE, "air")) == bots.DONE
    assert (game.towers[0].row, game.towers[0].col) == ring[0]


def test_a_runs_line_comes_from_its_seed_and_nothing_else_does(sim):
    import random

    def start(seed):
        return sim.StrategyRun("mixed_aa", waves=1, seed=seed)

    a, b, c = start(70), start(70), start(71)
    line = a.gs.flight_line
    assert line == b.gs.flight_line != c.gs.flight_line
    assert a.sim.tiles == b.sim.tiles

    # The other line changes the "air" tiles and no others: the bots' own random
    # order doesn't know of it.
    bots = sys.modules["balance_bots"]
    game = a.game
    other = bots.rank_tiles(
        game.tilemap, game.tower_config, random.Random(70), c.gs.flight_line.points
    )
    air = (bots.MISSILE, "air")
    assert other.pop(air) != a.sim.tiles[air]
    assert other == {key: v for key, v in a.sim.tiles.items() if key != air}
