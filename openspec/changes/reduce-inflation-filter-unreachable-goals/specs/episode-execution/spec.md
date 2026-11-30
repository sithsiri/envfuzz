# Spec Delta

## MODIFIED Requirements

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
