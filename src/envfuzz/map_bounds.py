"""Simulator-free occupancy-grid coverage checks."""

from __future__ import annotations

from dataclasses import dataclass
import math


DEFAULT_MAX_MAP_CELLS = 1_000_000


@dataclass(frozen=True)
class MapBounds:
    """Occupancy-grid extent in its header frame, using half-open cell extents."""

    width: int
    height: int
    resolution: float
    origin_x: float
    origin_y: float
    origin_yaw: float = 0.0

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("map dimensions must be positive")
        if not math.isfinite(self.resolution) or self.resolution <= 0:
            raise ValueError("map resolution must be finite and positive")
        if not all(math.isfinite(value) for value in (self.origin_x, self.origin_y, self.origin_yaw)):
            raise ValueError("map origin must be finite")

    @property
    def extent_x(self) -> float:
        return self.width * self.resolution

    @property
    def extent_y(self) -> float:
        return self.height * self.resolution

    def contains(self, x: float, y: float) -> bool:
        """Return whether a header-frame point lies in the grid's cell area.

        The origin is the lower-left corner of cell (0, 0), not its center.
        The lower edges are inclusive and the upper edges are exclusive.
        """
        if not math.isfinite(x) or not math.isfinite(y):
            return False
        dx, dy = x - self.origin_x, y - self.origin_y
        c, s = math.cos(self.origin_yaw), math.sin(self.origin_yaw)
        local_x, local_y = c * dx + s * dy, -s * dx + c * dy
        return 0.0 <= local_x < self.extent_x and 0.0 <= local_y < self.extent_y

    def as_dict(self) -> dict[str, float | int]:
        return {
            "width": self.width, "height": self.height, "resolution": self.resolution,
            "origin_x": self.origin_x, "origin_y": self.origin_y,
            "origin_yaw": self.origin_yaw,
            "extent_x": self.extent_x, "extent_y": self.extent_y,
            "edge_convention": "lower-inclusive-upper-exclusive",
        }


def scenario_grid_bounds(
    world: dict[str, float], anchor: tuple[float, float], map_anchor: tuple[float, float],
    yaw_offset: float, source: MapBounds, margin: float,
    max_cells: int = DEFAULT_MAX_MAP_CELLS,
) -> tuple[MapBounds, tuple[int, int]]:
    """Return a source-grid-aligned envelope for scenario bounds and source map.

    The output uses the source map's resolution and orientation. The returned
    offset locates source cell (0, 0) inside the expanded grid.
    """
    if not math.isfinite(margin) or margin < 0:
        raise ValueError("map margin must be finite and non-negative")
    if max_cells <= 0:
        raise ValueError("maximum map cell count must be positive")
    ax, ay = anchor
    mx, my = map_anchor
    c, s = math.cos(yaw_offset), math.sin(yaw_offset)
    source_c, source_s = math.cos(source.origin_yaw), math.sin(source.origin_yaw)

    world_corners = [
        (world["min_x"], world["min_y"]), (world["min_x"], world["max_y"]),
        (world["max_x"], world["min_y"]), (world["max_x"], world["max_y"]),
    ]
    local_corners = []
    for x, y in world_corners:
        dx, dy = x - ax, y - ay
        map_x, map_y = mx + dx * c - dy * s, my + dx * s + dy * c
        local_corners.append((source_c * map_x + source_s * map_y,
                              -source_s * map_x + source_c * map_y))

    source_local_x = source_c * source.origin_x + source_s * source.origin_y
    source_local_y = -source_s * source.origin_x + source_c * source.origin_y
    resolution = source.resolution
    source_min_x, source_min_y = source_local_x, source_local_y
    source_max_x = source_local_x + source.extent_x
    source_max_y = source_local_y + source.extent_y
    min_x = min(min(x for x, _ in local_corners) - margin, source_min_x)
    min_y = min(min(y for _, y in local_corners) - margin, source_min_y)
    max_x = max(max(x for x, _ in local_corners) + margin, source_max_x)
    max_y = max(max(y for _, y in local_corners) + margin, source_max_y)

    start_x = source_local_x + math.floor((min_x - source_local_x) / resolution + 1e-12) * resolution
    start_y = source_local_y + math.floor((min_y - source_local_y) / resolution + 1e-12) * resolution
    width = max(1, math.ceil((max_x - start_x) / resolution - 1e-12))
    height = max(1, math.ceil((max_y - start_y) / resolution - 1e-12))
    cells = width * height
    if cells > max_cells:
        raise ValueError(f"scenario navigation map requires {width}x{height}={cells} cells; limit is {max_cells}")

    origin_x = source_c * start_x - source_s * start_y
    origin_y = source_s * start_x + source_c * start_y
    expanded = MapBounds(width, height, resolution, origin_x, origin_y, source.origin_yaw)
    offset = (
        round((source_local_x - start_x) / resolution),
        round((source_local_y - start_y) / resolution),
    )
    return expanded, offset


def pad_occupancy_data(
    width: int, height: int, data: list[int], target: MapBounds,
    offset: tuple[int, int], max_cells: int = DEFAULT_MAX_MAP_CELLS,
) -> list[int]:
    """Embed occupancy cells in a larger grid, leaving unobserved cells unknown."""
    if width <= 0 or height <= 0 or len(data) != width * height:
        raise ValueError("occupancy data dimensions do not match")
    if target.width * target.height > max_cells:
        raise ValueError(f"navigation map exceeds the {max_cells}-cell limit")
    offset_x, offset_y = offset
    if offset_x < 0 or offset_y < 0 or offset_x + width > target.width or offset_y + height > target.height:
        raise ValueError("source occupancy grid does not fit inside expanded map bounds")
    output = [-1] * (target.width * target.height)
    for row in range(height):
        source_start = row * width
        target_start = (row + offset_y) * target.width + offset_x
        output[target_start:target_start + width] = data[source_start:source_start + width]
    return output
