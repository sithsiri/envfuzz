# Proposal

## Why

The active SLAM map can cover less area than the scenario's declared world, so a valid goal may lie outside Nav2's global costmap before the robot has explored the area. Size the map from the scenario bounds at episode startup so every valid start and goal fits in the navigation map.

## What Changes

- Initialize or pad the navigation occupancy grid to cover the scenario world bounds transformed into the map frame, with a configurable navigation margin and resolution-aligned edges.
- Keep cells outside SLAM's observed map unknown; do not mark unobserved space free or copy simulator ground truth into the navigation map.
- Preserve SLAM-observed occupancy while updating the scenario-sized grid and ensure Nav2's global costmap consumes that full extent.
- Record the resolved map dimensions, origin, resolution, and margin in the run bundle; retain the existing goal-bounds check as a fallback for invalid or uncovered targets.
- Enforce a configurable cell-count limit and fail with a clear map-size diagnostic before any navigation goal is dispatched if a scenario would exceed it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `episode-execution`: Require the runtime navigation map to cover transformed scenario bounds before goals are dispatched, while preserving unknown cells outside SLAM observations.

## Impact

Likely affected areas include `src/envfuzz/mission.py`, `ros2_ws/src/envfuzz_sim/launch/headless.launch.py`, occupancy-grid handling and Nav2 map-topic wiring, and simulator-backed navigation tests. Scenario loading, compilation, and deterministic validation remain simulator-free. The navigation map remains SLAM-derived; only its declared extent and unknown padding are sized from the scenario.
