# Spec Delta

## ADDED Requirements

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
