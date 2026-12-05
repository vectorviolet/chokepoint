"""ui.range_ring's cache of rendered rings: one surface per (radius, outline,
width, blind spot), bounded, and the pixels are the same as an uncached draw."""

import pygame
import pytest

from ui import range_ring
from ui.range_ring import MAX_CACHED_RINGS, draw_range_ring

GREEN = (0, 200, 0, 120)
RED = (255, 0, 0, 120)


@pytest.fixture(autouse=True)
def empty_cache():
    range_ring._ring_cache.clear()
    yield
    range_ring._ring_cache.clear()


def _draw(radius, outline=GREEN, width=5, min_radius=0) -> pygame.Surface:
    canvas = pygame.Surface((400, 400), pygame.SRCALPHA)
    draw_range_ring(canvas, (200, 200), radius, outline, width, min_radius)
    return canvas


def _same_pixels(a: pygame.Surface, b: pygame.Surface) -> bool:
    return pygame.image.tobytes(a, "RGBA") == pygame.image.tobytes(b, "RGBA")


def test_the_same_ring_is_built_once():
    _draw(100)
    ring = next(iter(range_ring._ring_cache.values()))
    _draw(100)

    assert len(range_ring._ring_cache) == 1
    assert next(iter(range_ring._ring_cache.values())) is ring


@pytest.mark.parametrize(
    "other",
    [
        {"radius": 90},
        {"outline": RED},
        {"width": 3},
        {"min_radius": 30},
    ],
)
def test_a_different_radius_color_width_or_blind_spot_is_a_different_ring(other):
    _draw(100)
    _draw(**{"radius": 100, **other})

    assert len(range_ring._ring_cache) == 2


def test_a_cached_ring_draws_the_same_pixels_as_the_first_draw():
    for radius, outline, min_radius in [(100, GREEN, 0), (100, RED, 40)]:
        range_ring._ring_cache.clear()
        first = _draw(radius, outline, 5, min_radius)  # built, then blitted
        again = _draw(radius, outline, 5, min_radius)  # from the cache

        assert _same_pixels(first, again)
        assert pygame.mask.from_surface(first, 1).count() > 0


def test_the_cache_is_bounded_and_drops_the_oldest():
    for radius in range(10, 10 + MAX_CACHED_RINGS + 3):
        _draw(radius)

    assert len(range_ring._ring_cache) == MAX_CACHED_RINGS
    assert (10, GREEN, 5, 0) not in range_ring._ring_cache
    assert (10 + MAX_CACHED_RINGS + 2, GREEN, 5, 0) in range_ring._ring_cache


def test_a_zero_radius_draws_nothing_and_caches_nothing():
    canvas = _draw(0)

    assert not range_ring._ring_cache
    assert pygame.mask.from_surface(canvas, 1).count() == 0
