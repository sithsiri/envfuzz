"""Simulator-free tests for occupancy-grid coverage geometry."""

import math

import pytest

from envfuzz.map_bounds import MapBounds, pad_occupancy_data, scenario_grid_bounds


def test_contains_points_inside_and_outside_grid():
    bounds = MapBounds(4, 3, 0.5, 1.0, -2.0)

    assert bounds.contains(1.0, -2.0)
    assert bounds.contains(2.999, -0.501)
    assert not bounds.contains(0.999, -1.0)
    assert not bounds.contains(1.5, -2.001)
    assert not bounds.contains(math.inf, 0.0)


def test_rotated_origin_is_inverted_before_bounds_check():
    bounds = MapBounds(4, 2, 0.5, 10.0, 20.0, math.pi / 2)

    assert bounds.contains(9.5, 20.5)
    assert not bounds.contains(9.5, 19.9)
    assert not bounds.contains(10.0, 20.0 + 2.0)


@pytest.mark.parametrize("point, expected", [
    ((0.0, 0.0), True),
    ((0.5, 0.25), True),
    ((2.0, 0.5), False),
    ((1.0, 1.0), False),
])
def test_cell_edges_are_lower_inclusive_and_upper_exclusive(point, expected):
    assert MapBounds(2, 1, 0.5, 0.0, 0.0).contains(*point) is expected


def test_rejects_invalid_map_geometry():
    with pytest.raises(ValueError, match="positive"):
        MapBounds(0, 2, 0.5, 0.0, 0.0)


def test_scenario_grid_bounds_aligns_translated_world_and_includes_source_map():
    source = MapBounds(2, 2, 1.0, 10.0, 20.0)
    target, offset = scenario_grid_bounds(
        {"min_x": -1.0, "max_x": 1.0, "min_y": -1.0, "max_y": 1.0},
        anchor=(0.0, 0.0), map_anchor=(5.0, 5.0), yaw_offset=0.0,
        source=source, margin=0.0,
    )

    assert (target.width, target.height, target.resolution) == (8, 18, 1.0)
    assert (target.origin_x, target.origin_y, target.origin_yaw) == (4.0, 4.0, 0.0)
    assert offset == (6, 16)


def test_scenario_grid_bounds_rotates_world_rectangle_into_map_axes():
    source = MapBounds(2, 2, 0.5, 9.5, -0.5)
    target, offset = scenario_grid_bounds(
        {"min_x": -1.0, "max_x": 1.0, "min_y": -2.0, "max_y": 2.0},
        anchor=(0.0, 0.0), map_anchor=(10.0, 0.0), yaw_offset=math.pi / 2,
        source=source, margin=0.0,
    )

    assert (target.width, target.height) == (8, 4)
    assert (target.origin_x, target.origin_y) == pytest.approx((8.0, -1.0))
    assert offset == (3, 1)


def test_scenario_grid_bounds_keeps_exact_cell_boundaries_without_extra_row():
    source = MapBounds(1, 1, 0.5, 0.0, 0.0)
    target, offset = scenario_grid_bounds(
        {"min_x": 0.0, "max_x": 1.0, "min_y": 0.0, "max_y": 1.0},
        anchor=(0.0, 0.0), map_anchor=(0.0, 0.0), yaw_offset=0.0,
        source=source, margin=0.0,
    )

    assert (target.width, target.height) == (2, 2)
    assert (target.origin_x, target.origin_y) == (0.0, 0.0)
    assert offset == (0, 0)


def test_pad_occupancy_data_preserves_observed_values_and_marks_padding_unknown():
    target = MapBounds(4, 3, 0.5, -1.0, -0.5)

    padded = pad_occupancy_data(2, 2, [-1, 0, 50, 100], target, (1, 1))

    assert padded == [
        -1, -1, -1, -1,
        -1, -1, 0, -1,
        -1, 50, 100, -1,
    ]


def test_scenario_grid_bounds_and_padding_fail_clearly_over_cell_budget():
    with pytest.raises(ValueError, match=r"4x4=16 cells; limit is 15"):
        scenario_grid_bounds(
            {"min_x": -1.0, "max_x": 1.0, "min_y": -1.0, "max_y": 1.0},
            anchor=(0.0, 0.0), map_anchor=(0.0, 0.0), yaw_offset=0.0,
            source=MapBounds(1, 1, 0.5, 0.0, 0.0), margin=0.0, max_cells=15,
        )

    with pytest.raises(ValueError, match="does not fit"):
        pad_occupancy_data(1, 1, [100], MapBounds(1, 1, 0.5, 0.0, 0.0), (1, 0))
