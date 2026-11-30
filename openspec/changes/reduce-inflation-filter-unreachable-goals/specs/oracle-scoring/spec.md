# Spec Delta

## MODIFIED Requirements

### Requirement: The oracle SHALL detect Phase 1 deviation tiers
The oracle SHALL record ground-truth pose, SLAM pose, and mission status and SHALL detect stuck behavior using a default 0.05 m displacement threshold over a 10-second simulation-time window, baseline-relative SLAM pose error, and restricted-area entry as separate events.

#### Scenario: Stuck detector
- **WHEN** ground-truth displacement remains below the configured epsilon for the configured simulation-time window while the mission is incomplete and the baseline completed
- **THEN** the oracle SHALL emit a T1 event

#### Scenario: Default stuck detector settings
- **WHEN** the default oracle configuration is used without stuck-detector overrides
- **THEN** the displacement threshold SHALL be 0.05 m and the simulation-time window SHALL be 10 seconds

#### Scenario: Pose error detector
- **WHEN** aligned SLAM-to-world pose error exceeds its baseline-derived threshold for the configured duration
- **THEN** the oracle SHALL emit a T2 event with timing and measured error

#### Scenario: Restricted-area detector
- **WHEN** the ground-truth robot footprint enters a configured restricted polygon
- **THEN** the oracle SHALL emit a T4 event with the zone identity and event interval
