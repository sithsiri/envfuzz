# Spec Delta

## MODIFIED Requirements

### Requirement: Durable attempts and recovery
The runner SHALL save every planned job and attempt outcome, retry only infrastructure failures under the configured bounded retry policy, and retain one authoritative final outcome per job without counting infrastructure attempts as behavior outcomes.

#### Scenario: A worker stops mid-episode
- **WHEN** a worker crashes or exceeds its wall-clock deadline
- **THEN** the runner terminates its container, preserves available diagnostics, and requeues the job if a retry remains

#### Scenario: Resume a campaign
- **WHEN** the same saved plan is reopened after interruption
- **THEN** completed behavior results are reused and unfinished jobs remain eligible for execution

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
