# Proposal

## Why

Cases 40 and 47 repeatedly approach goals near clutter, then fail to make progress even though the goal appears reachable in the scene. The current Nav2 costmaps inflate obstacles by 0.70 m, while scenario reachability checks use only the robot's 0.22 m radius and are not required for every generated candidate, allowing goals that the configured planner and controller cannot practically reach.

## What Changes

- Reduce the default global and local costmap inflation radii from 0.70 m to 0.40 m while keeping the robot footprint radius at 0.22 m.
- Make generated fuzz and campaign scenarios pass a deterministic, simulator-free reachability check with the same 0.40 m obstacle clearance before they are used.
- Reject scenarios whose start or ordered goals overlap clutter clearance or have no collision-free route; report the failing waypoint and reason.
- Preserve explicit opt-out for intentionally adversarial, manually authored failure scenarios, and preserve recorded navigation settings when replaying existing bundles.
- Set the default simulation-time mission timeout to 120 seconds for new runs, including classroom challenges, while preserving explicit per-run timeout overrides and recorded replay settings.
- Stop an episode as a behavior failure if the robot's ground-truth position moves less than 0.05 m over a rolling 10 seconds of simulation time while the mission remains incomplete, and record the stuck event and interval.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `scenario-management`: Require preflight clearance and route reachability for generated scenarios so unreachable clutter layouts are filtered before simulation.
- `simulation-profiles`: Lower default local and global costmap inflation to 0.40 m while retaining the robot's physical footprint and recording the resolved settings for replay.
- `episode-execution`: Use a 120-second default mission timeout and terminate episodes when a sustained no-progress condition is detected.
- `oracle-scoring`: Set the default stuck detector window to 10 simulation seconds and retain the existing 0.05 m displacement threshold.

## Impact

Likely affected areas include `src/envfuzz/scenario.py`, `src/envfuzz/maps.py`, scenario and campaign generation in `src/envfuzz/benchmark.py` and `src/envfuzz/fuzzer.py`, mission timeout defaults in `src/envfuzz/cli.py` and `src/envfuzz/classroom.py`, stuck termination in `src/envfuzz/mission.py`, and navigation parameter creation. Existing result bundles and their recorded navigation parameters remain unchanged; the new defaults apply to new runs.
