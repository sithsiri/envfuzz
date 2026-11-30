# Spec Delta

## MODIFIED Requirements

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
