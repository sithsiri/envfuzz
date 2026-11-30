# Spec Delta

## MODIFIED Requirements

### Requirement: Versioned robot and navigation profiles
The simulator SHALL resolve versioned robot definitions and allowlisted navigation configurations. Bundles, challenges and baselines SHALL identify the resolved robot, backend, sensor and timing settings. New default navigation profiles SHALL use 0.40 m global and local costmap inflation radii and a 0.02 m progress-checker movement radius without changing the robot's physical footprint, and SHALL record resolved values for replay.

#### Scenario: Profile changes
- **WHEN** an organizer changes the robot or navigation backend
- **THEN** the evaluator requires a matching baseline and records the resolved settings for replay

#### Scenario: Backend comparison
- **WHEN** the same frozen suite is run with the default SLAM backend, an alternative SLAM backend and map-based localization
- **THEN** the report compares outcomes, infrastructure failures and timing under the same scenario budget using matching baselines

#### Scenario: New default inflation settings
- **WHEN** a new run uses the default navigation profile
- **THEN** both global and local costmaps use a 0.40 m inflation radius, the progress checker uses a 0.02 m movement radius, the physical robot footprint remains unchanged, and the bundle records the resolved values

#### Scenario: Replay frozen navigation settings
- **WHEN** a previously recorded bundle is replayed
- **THEN** replay uses the navigation settings recorded in that bundle, including its original inflation radii and progress-checker movement radius
