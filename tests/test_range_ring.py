"""ui.range_ring's cache of rendered rings: one surface per (radius, outline,
width, blind spot), bounded, and the pixels are the same as an uncached draw."""

import pygame
import pytest

from ui import range_ring
from ui.range_ring import MAX_CACHED_RING_BYTES, draw_range_ring

GREEN = (0, 200, 0, 120)
RED = (255, 0, 0, 120)


@pytest.fixture(autouse=True)
def empty_cache():
    range_ring.clear_cache()
    yield
    range_ring.clear_cache()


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
        range_ring.clear_cache()
        first = _draw(radius, outline, 5, min_radius)  # built, then blitted
        again = _draw(radius, outline, 5, min_radius)  # from the cache

        assert _same_pixels(first, again)
        assert pygame.mask.from_surface(first, 1).count() > 0


def test_the_cache_is_bounded_in_bytes_and_drops_the_oldest():
    radius = 300  # 600 x 600 x 4 = 1.44 MB a ring
    fits = MAX_CACHED_RING_BYTES // range_ring._ring_bytes(radius)
    canvas = pygame.Surface((1, 1), pygame.SRCALPHA)
    for r in range(radius, radius + fits + 3):
        draw_range_ring(canvas, (0, 0), r, GREEN, 5)

    assert range_ring._ring_cache_bytes <= MAX_CACHED_RING_BYTES
    assert range_ring._ring_cache_bytes == sum(
        range_ring._ring_bytes(key[0]) for key in range_ring._ring_cache
    )
    assert (radius, GREEN, 5, 0) not in range_ring._ring_cache
    assert (radius + fits + 2, GREEN, 5, 0) in range_ring._ring_cache


def test_a_ring_bigger_than_the_whole_cache_is_drawn_but_not_kept():
    radius = int((MAX_CACHED_RING_BYTES / 4) ** 0.5 / 2) + 50  # just over the cache
    assert range_ring._ring_bytes(radius) > MAX_CACHED_RING_BYTES
    canvas = pygame.Surface((10, 10), pygame.SRCALPHA)

    draw_range_ring(canvas, (5, 5), radius, GREEN, 5)

    assert not range_ring._ring_cache
    assert range_ring._ring_cache_bytes == 0


def test_a_zero_radius_draws_nothing_and_caches_nothing():
    canvas = _draw(0)

    assert not range_ring._ring_cache
    assert pygame.mask.from_surface(canvas, 1).count() == 0
