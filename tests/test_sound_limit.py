"""Many towers firing at once leave channels for every other sound (#305)."""

import pytest
from pygame import mixer

from app.game import MAX_COPIES_PER_SOUND, Game

SHOTS = ("tower_1_shoot", "tower_2_shoot", "tower_3_shoot")


@pytest.fixture
def game(fake_ticks):
    mixer.stop()
    yield Game()
    mixer.stop()


def play(game, name):
    return game.audio.play_sfx(str(game.assets.sound_path(name)))


def test_one_sound_plays_at_most_so_many_times_at_once(game):
    played = [play(game, "tower_2_shoot") for _ in range(20)]
    assert sum(channel is not None for channel in played) == MAX_COPIES_PER_SOUND


def test_every_tower_firing_leaves_room_for_other_sounds(game):
    for name in SHOTS * 20:
        play(game, name)
    others = ("click", "tower_placed", "enemy_destroyed", "denied")
    assert all(play(game, name) is not None for name in others)
