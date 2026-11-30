# Proposal

## Why

Navigation startup failures currently return `mission_failed` with a behavior classification even when no goal was dispatched and the episode collected no ground-truth samples. Campaign retry logic retries infrastructure-classified attempts only, so transient Gazebo/Nav2 readiness failures are recorded as robot outcomes and are never retried. In the final 900-case campaign, 24 cases reached the startup deadline without ground-truth data; all 24 completed when rerun with one worker, showing that startup faults can distort campaign evidence.

## What Changes

- Classify failures before the first goal dispatch as infrastructure/setup outcomes when required simulation, odometry, map, transform, or Nav2 readiness signals do not become available.
- Preserve an explicit startup failure reason and the readiness signals observed at timeout in the attempt bundle.
- Retry those attempts through the existing bounded infrastructure retry policy; keep post-dispatch behavior outcomes such as stuck termination, navigation failure, and mission timeout as behavior outcomes that are not retried.
- Keep every attempt auditable while exposing only the final authoritative behavior result in campaign outcome counts; report infrastructure attempts and exhausted retries separately.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `episode-execution`: distinguish pre-dispatch readiness failures from behavior outcomes and preserve readiness diagnostics.
- `parallel-campaigns`: retry classified setup failures within the configured budget and preserve all attempts while committing one authoritative result.
- `campaign-analysis`: exclude infrastructure attempts from behavior budgets and report retry/exhaustion counts separately.

## Impact

This affects startup result construction and mission bundles in `src/envfuzz/mission.py`, campaign retry and result aggregation in `src/envfuzz/campaign.py`, result schema and reporting as needed, and simulator-free plus Gazebo-backed tests. It does not change navigation goals or retry genuine post-dispatch robot behavior.
