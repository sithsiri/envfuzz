# scenario-management Specification

## Purpose

Defines the portable scenario contract and deterministic preprocessing needed to turn environment modifications into safe, reproducible simulation inputs.

## Requirements

### Requirement: Scenarios SHALL be versioned and validated
The system SHALL load YAML scenarios containing a version, seed, object placements, and challenge metadata, and SHALL reject malformed or unsupported scenarios with specific validation errors.

#### Scenario: Valid scenario round trip
- **WHEN** a valid scenario is loaded and serialized canonically
- **THEN** the serialized representation SHALL be stable and reload to an equivalent scenario with a reproducible hash

#### Scenario: Invalid scenario
- **WHEN** a scenario has an unknown version, missing required field, or invalid geometry
- **THEN** validation SHALL fail without producing a runnable world and SHALL identify the offending field or rule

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

### Requirement: Scenario compilation SHALL be deterministic
The system SHALL compile a base world and a valid scenario into a concrete SDF world using only the supported static-placement features of Phase 1.

#### Scenario: Repeated compilation
- **WHEN** the same base world, scenario, and seed are compiled more than once
- **THEN** each generated SDF SHALL be byte-identical

#### Scenario: Unsupported runtime event
- **WHEN** a scenario requests a dynamic event not supported by Phase 1
- **THEN** compilation SHALL reject it explicitly rather than silently ignoring it
