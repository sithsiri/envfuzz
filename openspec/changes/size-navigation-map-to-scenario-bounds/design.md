# Design

## Context

See `proposal.md` for motivation. The default online navigation backend is SLAM Toolbox. The mission runner and Nav2 consume the SLAM occupancy grid on `/map`; Nav2's non-rolling global static layer resizes its master costmap to match the incoming map. The scenario already carries finite world bounds, while simulator-free grid code enforces a one-million-cell allocation ceiling.

## Goals / Non-Goals

**Goals:**
- Keep a stable global map extent large enough for every position in the declared scenario world, even before SLAM has observed the whole area.
- Keep Nav2's planning map and the runner's goal-coverage check on the same map geometry.
- Preserve SLAM as the source of observed occupancy and keep map construction isolated from simulator-free scenario contracts.

**Non-Goals:**
- Provide the robot a map of true obstacle locations before it senses them.
- Change map coverage scoring or count padded unknown cells as observed map coverage.
- Expand or change pre-existing localization maps used by AMCL.

## Decisions

1. **Add an online map-padding adapter for SLAM-based runs.** Remap the backend's raw occupancy map to a private input topic and publish a scenario-sized navigation map on the topic consumed by Nav2's global static layer and the mission bounds check. Keep the raw SLAM map available for inspection and map-quality metrics. This is needed because increasing only the Nav2 costmap dimensions is insufficient: the static layer normally resizes a non-rolling master costmap to the incoming map's geometry.

   **Alternative considered:** Configure a larger global-costmap width and height only. Rejected because those dimensions can be replaced by the smaller incoming SLAM map.

2. **Derive an axis-aligned map-frame rectangle from the scenario bounds.** Transform all four world-bound corners using the same initial scenario-to-map transform used for navigation goals, then use their map-frame envelope. Expand it by a default margin of the resolved global inflation radius plus the robot footprint radius plus one map cell, with an explicit configuration override. Round the origin and dimensions outward to exact cell boundaries at the current SLAM map resolution. The combined margin keeps valid scenario locations away from the grid edge and leaves room for robot geometry and obstacle costs.

   **Alternative considered:** Use the scenario's untransformed world coordinates directly as map bounds. Rejected because SLAM map axes can have a different origin or yaw than scenario coordinates.

3. **Re-embed each SLAM update into the padded grid.** Initialize padding to OccupancyGrid's unknown value (`-1`) and copy the latest SLAM-observed cell values into matching map-frame cells. Do not derive occupancy from the compiled SDF or Gazebo state. If SLAM's current map extends beyond the scenario envelope, take the union so observed cells are never cropped. Keep the resolved output extent fixed for the scenario unless this union is necessary.

   **Alternative considered:** Fill padding with free cells or rasterize the world geometry. Rejected because either would provide unobserved or ground-truth obstacle information and change the mapping challenge.

4. **Bound allocation and fail before goal dispatch.** Use the existing one-million-cell grid limit as the default maximum for the expanded map, with a configurable override. Gazebo, SLAM, and Nav2 start so the runtime can obtain the map and startup transform; if the resolved dimensions exceed the budget, emit a stable configuration failure before dispatching any navigation goal and include the calculated dimensions and cell count.

   **Alternative considered:** Allocate according to scenario bounds without a limit. Rejected because arbitrary scenario dimensions could allocate excessive memory.

5. **Apply the adapter only to online SLAM mapping backends.** Leave AMCL's supplied localization map unchanged; the existing active-map check continues to report if that fixed map does not cover a goal. This prevents changing a user's authored localization map under the guise of resizing it.

## Risks / Trade-offs

- [Unknown padded cells become part of the global planning grid, and the current planner permits unknown space] → Preserve `-1` values exactly, leave unknown-space planning policy unchanged, and rely on the sensor obstacle layer/controller for runtime obstacle avoidance; test that padded cells are not counted as SLAM coverage.
- [A moving SLAM map origin can make simple array padding misalign cells] → Reproject cell centers using OccupancyGrid origin and orientation metadata; test translated and rotated origins plus resolution-aligned edges.
- [The map adapter can become a bottleneck for frequent, large updates] → Enforce the cell ceiling, reuse allocated buffers when dimensions are stable, and measure update time in a representative simulation.
- [A transform or map update may not be ready at startup] → Keep the existing bounded readiness wait and map-bounds failure diagnostics; do not dispatch until the expanded map covers scenario bounds.
- [AMCL maps may not match scenario bounds] → Keep localization-map behavior unchanged and retain the existing goal check as the explicit fallback.

## Migration Plan

1. Add and unit-test pure occupancy-grid extent and re-embedding logic, then add the online adapter and route Nav2 plus mission bounds checks through its output.
2. Enable the adapter for SLAM Toolbox runs and record raw and resolved map metadata in the bundle.
3. Verify case 378's transformed target lies inside the padded global map before Nav2 dispatch; verify unknown padding remains unknown and map metrics use the raw SLAM map.
4. Roll back by disabling the adapter and restoring direct `/map` consumption; the existing goal-bounds guard will continue to fail explicitly for uncovered goals.
