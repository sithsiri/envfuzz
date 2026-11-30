# Spec Delta

## MODIFIED Requirements

### Requirement: Scenario validity SHALL be checked before simulation
The system SHALL reject scenarios whose objects overlap walls or one another, exceed world bounds, violate start/goal clearance, or violate configured restricted-zone rules. Generated scenarios SHALL also pass deterministic clearance-aware reachability checks before simulation.

#### Scenario: Physically invalid placement
- **WHEN** an object intersects another object or a wall
- **THEN** the scenario SHALL be rejected with a violation describing the entities and violated constraint

#### Scenario: Valid placement
- **WHEN** all configured geometric and challenge constraints pass
- **THEN** the scenario SHALL be accepted for compilation

#### Scenario: Generated goal overlaps obstacle clearance
- **WHEN** a generated scenario places its start or an ordered goal within the configured robot clearance of a wall or obstacle
- **THEN** preflight SHALL reject it before simulation and identify the waypoint and blocking geometry

#### Scenario: Generated waypoint has no collision-free route
- **WHEN** a generated scenario's start or an ordered goal cannot be reached on the deterministic clearance-aware reference map
- **THEN** preflight SHALL reject it before simulation and identify the first unreachable waypoint

#### Scenario: Intentionally adversarial authored scenario
- **WHEN** a manually authored scenario explicitly opts out of reachability filtering for an adversarial test
- **THEN** the system SHALL preserve it for simulation and record that the reachability check was bypassed
