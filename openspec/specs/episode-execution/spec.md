# episode-execution Specification

## Purpose

Defines the lifecycle and durable outputs for running one validated scenario as an isolated, observable robot episode.

## Requirements

### Requirement: An episode SHALL have bounded and explicit termination
The runner SHALL terminate on mission completion, a default 120-second simulation-time mission limit, a configurable stuck condition, or a configurable wall-clock watchdog, and SHALL document distinct exit statuses for robot outcomes and infrastructure failures.

#### Scenario: Mission completion
- **WHEN** the robot reaches the configured goal
- **THEN** the runner SHALL stop the episode and record successful mission completion

#### Scenario: Default simulation-time timeout
- **WHEN** a new mission is run without an explicit timeout override and remains incomplete for 120 simulation seconds
- **THEN** the runner SHALL terminate it as a behavior timeout

#### Scenario: Explicit timeout override
- **WHEN** a mission has an explicit simulation-time timeout
- **THEN** the runner SHALL use that configured value instead of the 120-second default

#### Scenario: Sustained stuck behavior
- **WHEN** the mission is incomplete and ground-truth displacement remains below 0.05 m over a rolling 10-second simulation-time window
- **THEN** the runner SHALL stop the episode as `mission_failed` and record the stuck event, interval, and measured displacement

#### Scenario: Watchdog timeout
- **WHEN** the wall-clock watchdog expires before normal termination
- **THEN** the runner SHALL terminate the episode, classify it as an infrastructure or timeout condition as configured, and record the reason

### Requirement: Episode cleanup SHALL be reliable
The runner SHALL tear down every child process and leave no episode-owned process running after normal exit, crash, or Ctrl-C.

#### Scenario: Interrupted run
- **WHEN** the user interrupts an active episode
- **THEN** all child processes SHALL be terminated and the output SHALL identify the interruption

### Requirement: Each episode SHALL produce a versioned result bundle
The runner SHALL write the input scenario, compiled world, structured result, runtime versions, logs, timings, achieved real-time factor, and optional rosbag output to the requested run directory.

#### Scenario: Completed bundle
- **WHEN** an episode ends
- **THEN** the bundle SHALL contain the required files and a result schema version, regardless of whether the robot found a scored event

#### Scenario: Simulator crash
- **WHEN** the simulator or launch fails
- **THEN** the result SHALL classify the failure separately from a robot behavior outcome and preserve available diagnostics

### Requirement: Pre-dispatch readiness failures are infrastructure outcomes
The runner SHALL classify a readiness failure before the first navigation goal is dispatched as infrastructure, not robot behavior, and SHALL preserve a stable reason code and diagnostics for the unavailable prerequisite.

#### Scenario: Navigation startup deadline expires before dispatch
- **WHEN** simulation time advances but required odometry, map transform, or Nav2 action readiness is unavailable until the startup deadline
- **THEN** the result is classified as infrastructure and records the unavailable prerequisite
- **AND** no navigation goal is dispatched

#### Scenario: Startup failure diagnostics are retained
- **WHEN** an episode ends because a startup prerequisite is unavailable
- **THEN** its attempt bundle records the observed readiness state and available odometry, map, transform, and lifecycle evidence

#### Scenario: Navigation failure follows goal dispatch
- **WHEN** the first goal has been dispatched and Nav2 reports a failure or the mission reaches its simulation-time timeout
- **THEN** the result remains a robot behavior outcome

### Requirement: Navigation goals are checked against the active map before dispatch
The episode runner SHALL ensure the active navigation map covers the scenario's transformed world bounds, including a configured navigation margin, before dispatching goals. It SHALL preserve unknown space outside SLAM observations and SHALL verify each requested goal against the current map bounds. An out-of-bounds goal SHALL not be dispatched or silently moved to a different coordinate.

#### Scenario: Map covers scenario bounds
- **WHEN** an episode begins with declared scenario world bounds
- **THEN** the navigation map extent covers those bounds in the map frame plus the configured margin, with edges aligned to map resolution
- **AND** cells outside SLAM observations remain unknown

#### Scenario: Goal lies inside the active map
- **WHEN** the current navigation map and goal transform are available and the requested goal is inside the map bounds
- **THEN** the runner dispatches the requested goal unchanged

#### Scenario: Goal lies outside the active map
- **WHEN** the current navigation map is available and the requested goal is outside its bounds
- **THEN** the runner does not dispatch the goal
- **AND** the result records the requested goal, map bounds, and a stable map-bounds failure reason

#### Scenario: Ordered mission reaches a later goal
- **WHEN** the runner is about to dispatch each goal in an ordered mission
- **THEN** it checks that goal against the current map bounds before dispatch
- **AND** a map that changed after a previous goal does not permit an unchecked dispatch

#### Scenario: Map bounds or goal transform are unavailable
- **WHEN** the runner cannot obtain usable map bounds or transform the goal into the map frame before the existing navigation startup deadline
- **THEN** it does not dispatch the goal
- **AND** the result records which prerequisite was unavailable

#### Scenario: Scenario-sized map exceeds resource limit
- **WHEN** the resolved map extent at its configured resolution exceeds the maximum cell count
- **THEN** no navigation goal is dispatched and the result records a stable map-size failure with the requested dimensions and cell count
