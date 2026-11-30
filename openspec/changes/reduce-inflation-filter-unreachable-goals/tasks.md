# Tasks

## 1. Lower new-run navigation inflation defaults

- [x] 1.1 Set the default local and global costmap inflation radii to 0.40 m without changing the robot footprint, and verify resolved navigation parameters contain both values.
- [x] 1.2 Ensure new run bundles record resolved inflation radii and replay prefers recorded settings, and verify replay of a legacy bundle retains its original values.
- [x] 1.3 Update navigation profile documentation and verify it describes the defaults and bundle replay behavior accurately.

## 2. Enforce generated-scenario reachability preflight

- [x] 2.1 Extend deterministic scenario preflight to reject start or ordered goals inside the 0.40 m effective clearance and return stable waypoint/blocker diagnostics; verify with obstacle-overlap and near-obstacle fixtures.
- [x] 2.2 Apply clearance-aware route reachability to all fuzzer and campaign generated-candidate acceptance paths while preserving explicit authored adversarial opt-out; verify generated candidates with unreachable goals are rejected and opted-out fixtures remain runnable.
- [x] 2.3 Update scenario-generation documentation and verify it explains preflight clearance, rejection reasons, and authored opt-out behavior.

## 3. Integration verification

- [x] 3.1 Run the simulator-free scenario and profile test suites and verify valid reachable candidates still pass while clutter-blocked goals fail before simulation.
- [x] 3.2 Run a representative cluttered simulation and verify new bundles use 0.40 m inflation, preserve the unchanged footprint, and keep replay settings reproducible.

## 4. Extend mission time and stop sustained stalls

- [x] 4.1 Set the default simulation-time mission timeout to 120 seconds across CLI, campaign, and classroom entry points while retaining explicit overrides; verify default resolution and custom timeout behavior.
- [x] 4.2 Configure stuck detection for less than 0.05 m net ground-truth displacement over a rolling 10-second simulation-time window and terminate incomplete missions as `mission_failed` with a recorded stuck event; verify movement resets the window and a sustained stall stops promptly.
- [x] 4.3 Update execution and oracle documentation and verify it distinguishes the simulation-time mission limit from the wall-clock infrastructure watchdog.
- [x] 4.4 Run simulator-free timeout and stuck-detector tests and verify thresholds are deterministic under different wall-clock speeds.
