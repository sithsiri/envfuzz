# parallel-campaigns Specification

## Purpose

Run larger experiments with isolated workers, durable progress, and traceable results.

## Requirements

### Requirement: Resource-bounded episode workers
The runner SHALL execute up to the configured number of independent episodes in separate containers with CPU and memory limits and isolated ROS and Gazebo communication.

#### Scenario: Four workers share one host
- **WHEN** a campaign starts with a worker limit of four and more than four pending jobs
- **THEN** at most four jobs run concurrently and each uses a distinct ROS domain and Gazebo partition without host networking.

### Requirement: Durable attempts and recovery
The runner SHALL save every planned job and attempt outcome, retry only infrastructure failures under the configured bounded retry policy, and retain one authoritative final outcome per job without counting infrastructure attempts as behavior outcomes.

#### Scenario: A worker stops mid-episode
- **WHEN** a worker crashes or exceeds its wall-clock deadline
- **THEN** the runner terminates its container, preserves available diagnostics, and requeues the job if a retry remains.

#### Scenario: Resume a campaign
- **WHEN** the same saved plan is reopened after interruption
- **THEN** completed behavior results are reused and unfinished jobs remain eligible for execution.

#### Scenario: Startup prerequisite is unavailable before goal dispatch
- **WHEN** an attempt reaches its startup deadline before dispatching a navigation goal and is classified as infrastructure
- **THEN** the runner records the attempt and retries the same planned job if a retry remains
- **AND** the failed startup attempt is not counted as a robot behavior outcome

#### Scenario: Infrastructure retry budget is exhausted
- **WHEN** every allowed attempt for a planned job ends with an infrastructure failure
- **THEN** the campaign reports that job as infrastructure-incomplete and preserves the outcomes and diagnostics for all attempts
- **AND** it does not present the exhausted infrastructure failure as a robot behavior failure

#### Scenario: Behavior outcome follows a successful startup
- **WHEN** an attempt dispatches a navigation goal and ends with a stuck, navigation-failure, or simulation-timeout behavior outcome
- **THEN** that behavior outcome is authoritative and is not retried as infrastructure

#### Scenario: Two attempts report the same job
- **WHEN** a recovered attempt and an earlier attempt both report a result
- **THEN** the evaluator commits at most one authoritative result and preserves attempt provenance for audit

### Requirement: Indexed campaign results
The project SHALL index run bundles by score, tier, scenario hash, and strategy and export a static HTML campaign report.

#### Scenario: Inspect an existing run
- **WHEN** a user filters a campaign by tier and strategy
- **THEN** matching attempts link to their bundles and the report includes aggregate outcomes and separate infrastructure counts.

### Requirement: Durable multi-host evaluation
Approved workers on multiple hosts SHALL claim versioned campaign jobs under a bounded lease and execute the existing resource-limited episode workflow. Attempts SHALL preserve the current bundle format and evaluation provenance.

#### Scenario: Worker disappears after claiming a job
- **WHEN** its lease expires before an authoritative result is committed
- **THEN** an eligible worker can retry within the configured budget and the attempt remains visible in diagnostics

#### Scenario: Two attempts report the same job
- **WHEN** a recovered attempt and an earlier attempt both report a result
- **THEN** the evaluator commits at most one authoritative result and preserves attempt provenance for audit
