"""ui.range_area: the merged range area (#225, #226), on pixels, and when it
is rebuilt. Towers and the camera are small stand-ins."""

import pygame
import pytest
from pygame.math import Vector2

from ui.range_area import EDGE, MARGIN_FRACTION, TINT, RangeArea

BLACK = (0, 0, 0, 255)


class FakeTower:
    def __init__(self, x, y, range_, min_range=0):
        self.position = Vector2(x, y)
        self.range = range_
        self.min_range = min_range


class FakeCamera:
    def __init__(self, size=(400, 300), top_left=(0, 0)):
        self.rect = pygame.Rect(top_left, size)
        self.scale = 1.0
        self.offset = Vector2(0, 0)

    def world_to_screen(self, pos):
        return Vector2(
            self.rect.left + self.offset.x + pos[0] * self.scale,
            self.rect.top + self.offset.y + pos[1] * self.scale,
        )


def render(camera, towers, area=None, surface_size=(500, 400)):
    area = area or RangeArea()
    surface = pygame.Surface(surface_size)
    surface.fill(BLACK)
    area.draw(surface, camera, towers)
    return surface


def tinted_black():
    """What the tint looks like over a black pixel."""
    probe = pygame.Surface((1, 1))
    probe.fill(BLACK)
    layer = pygame.Surface((1, 1), pygame.SRCALPHA)
    layer.fill(TINT)
    probe.blit(layer, (0, 0))
    return probe.get_at((0, 0))


def at(surface, x, y):
    return tuple(surface.get_at((x, y)))


def test_the_tint_is_not_stronger_where_ranges_overlap():
    camera = FakeCamera()
    towers = [FakeTower(150, 150, 70), FakeTower(220, 150, 70)]

    image = render(camera, towers)

    only_first, overlap, only_second = (
        at(image, 100, 150),
        at(image, 185, 150),
        at(image, 270, 150),
    )
    assert only_first == only_second == overlap == tuple(tinted_black())
    assert only_first != tuple(BLACK)


def test_there_is_no_edge_inside_the_area():
    camera = FakeCamera()
    towers = [FakeTower(150, 150, 70), FakeTower(220, 150, 70)]

    image = render(camera, towers)

    # The first circle's outline at (220, 150) lies inside the second one.
    assert at(image, 220, 150) == tuple(tinted_black())
    assert at(image, 150, 80) != tuple(tinted_black())  # the real outside edge there
    edge_over_black = pygame.Surface((1, 1))
    edge_over_black.fill(BLACK)
    layer = pygame.Surface((1, 1), pygame.SRCALPHA)
    layer.fill(EDGE)
    edge_over_black.blit(layer, (0, 0))
    assert at(image, 150, 80) == tuple(edge_over_black.get_at((0, 0)))


def test_outside_every_range_nothing_is_drawn():
    image = render(FakeCamera(), [FakeTower(150, 150, 50)])

    assert at(image, 300, 250) == tuple(BLACK)
    assert at(image, 10, 10) == tuple(BLACK)


def test_a_blind_spot_is_a_gap_where_no_other_tower_covers_it():
    image = render(FakeCamera(), [FakeTower(150, 150, 80, min_range=40)])

    assert at(image, 150, 150) == tuple(BLACK)  # the gap
    assert at(image, 150, 150 - 60) == tuple(tinted_black())  # the ring around it
    # the gap has an edge, like the outside of the area
    assert any(
        at(image, 150, y) not in (tuple(BLACK), tuple(tinted_black()))
        for y in range(150 - 45, 150 - 35)
    )


def test_a_blind_spot_another_tower_covers_is_filled():
    cannon = FakeTower(150, 150, 80, min_range=40)
    neighbor = FakeTower(190, 150, 60)  # covers the cannon's center

    image = render(FakeCamera(), [cannon, neighbor])

    assert at(image, 150, 150) == tuple(tinted_black())
    assert at(image, 160, 150) == tuple(tinted_black())


def test_a_blind_spot_is_partly_filled_by_a_partial_cover():
    cannon = FakeTower(150, 150, 80, min_range=40)
    neighbor = FakeTower(200, 150, 30)  # reaches x = 170..230: the gap's right side

    image = render(FakeCamera(), [cannon, neighbor])

    assert at(image, 180, 150) == tuple(tinted_black())  # covered part
    assert at(image, 130, 150) == tuple(BLACK)  # uncovered part stays a gap


# ── when it is rebuilt ───────────────────────────────────────────────────────


def draw_twice(area, camera, towers):
    surface = pygame.Surface((500, 400))
    area.draw(surface, camera, towers)
    area.draw(surface, camera, towers)


def test_an_unchanged_frame_does_no_rebuild():
    area, camera = RangeArea(), FakeCamera()
    towers = [FakeTower(150, 150, 70)]

    draw_twice(area, camera, towers)

    assert area.rebuilds == 1


def test_no_towers_draws_and_builds_nothing():
    area = RangeArea()

    image = render(FakeCamera(), [], area)

    assert area.rebuilds == 0
    assert at(image, 100, 100) == tuple(BLACK)


@pytest.mark.parametrize(
    "change",
    [
        lambda towers, camera: towers.append(FakeTower(300, 200, 50)),  # bought/loaded
        lambda towers, camera: towers.pop(),  # sold or destroyed
        lambda towers, camera: setattr(towers[0], "range", 90),  # upgraded
        lambda towers, camera: setattr(towers[0], "min_range", 20),
        lambda towers, camera: setattr(towers[0], "position", Vector2(160, 150)),
        lambda towers, camera: setattr(camera, "scale", 1.5),  # zoom
        lambda towers, camera: setattr(camera.rect, "size", (420, 300)),  # view size
    ],
    ids=["added", "removed", "range", "blind spot", "moved", "zoom", "view size"],
)
def test_each_relevant_change_does_exactly_one_rebuild(change):
    area, camera = RangeArea(), FakeCamera()
    towers = [FakeTower(150, 150, 70), FakeTower(250, 150, 50)]
    draw_twice(area, camera, towers)
    assert area.rebuilds == 1

    change(towers, camera)
    draw_twice(area, camera, towers)

    assert area.rebuilds == 2


def test_panning_within_the_margin_moves_the_area_without_a_rebuild():
    area, camera = RangeArea(), FakeCamera()
    towers = [FakeTower(200, 150, 70, min_range=20)]
    first = render(camera, towers, area)

    camera.offset = Vector2(-25, -17)
    second = render(camera, towers, area)

    assert area.rebuilds == 1
    # the same map point, shifted with the camera, has the same pixel
    for x, y in ((200, 150), (140, 150), (200, 90), (200, 215), (260, 150)):
        assert at(first, x, y) == at(second, x - 25, y - 17)


def test_panning_past_the_margin_rebuilds_once():
    area, camera = RangeArea(), FakeCamera()
    towers = [FakeTower(200, 150, 70)]
    render(camera, towers, area)
    far = int(camera.rect.w * MARGIN_FRACTION) + 60

    camera.offset = Vector2(-far, 0)
    render(camera, towers, area)
    render(camera, towers, area)

    assert area.rebuilds == 2


def test_the_area_is_drawn_only_inside_the_camera_rect():
    camera = FakeCamera(size=(200, 150), top_left=(100, 100))
    image = render(camera, [FakeTower(100, 100, 300)])  # covers the whole view

    assert at(image, 50, 50) == tuple(BLACK)  # outside the rect
    assert at(image, 150, 150) != tuple(BLACK)
    assert at(image, 350, 250) == tuple(BLACK)


@pytest.mark.parametrize("offset", [-10.0, -10.4, -10.5, -10.6, -10.9])
def test_the_area_stays_centered_on_its_tower_at_fractional_camera_offsets(offset):
    """Camera.draw() truncates a sprite's center to whole pixels; the area has
    to land on the same pixel, or it wobbles against the towers on a scroll."""
    camera = FakeCamera()
    camera.offset = Vector2(offset, offset)
    tower = FakeTower(200, 150, 70)

    image = render(camera, [tower])

    center = camera.world_to_screen(tower.position)
    x, y = int(center.x), int(center.y)
    row = [i for i in range(400) if at(image, i, y) != tuple(BLACK)]
    column = [i for i in range(300) if at(image, x, i) != tuple(BLACK)]
    # pygame's circle may be a pixel lopsided, the same way at every offset.
    reference = render(FakeCamera(), [FakeTower(x, y, 70)])
    assert row == [i for i in range(400) if at(reference, i, y) != tuple(BLACK)]
    assert column == [i for i in range(300) if at(reference, x, i) != tuple(BLACK)]
