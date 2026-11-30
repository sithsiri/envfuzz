# Tasks

## 1. Startup classification and diagnostics

- [x] 1.1 Classify readiness expiry before the first goal dispatch as infrastructure while preserving stable startup reason codes; test that no goal is sent and post-dispatch stuck/navigation/timeout outcomes remain behavior-classified.
- [x] 1.2 Record the startup phase and observed clock, odometry, map, transform, action-server, and lifecycle readiness in the failed attempt bundle; test diagnostics for missing-map and missing-transform paths.
- [x] 1.3 Update troubleshooting documentation to distinguish startup infrastructure failures from behavior failures and explain the readiness evidence; verify the documented result fields match the bundle.

## 2. Bounded retry and authoritative outcomes

- [x] 2.1 Verify single-host campaign retries a pre-dispatch infrastructure attempt only within its configured retry budget, retains every attempt bundle, and uses a later behavior result as authoritative; add tests for retry success and exhausted infrastructure attempts.
- [x] 2.2 Verify durable workers retry the same pre-dispatch infrastructure failure under the existing attempt budget and retain append-only attempt diagnostics; test exhaustion leaves the job infrastructure-incomplete.
- [x] 2.3 Verify genuine post-dispatch behavior outcomes are not retried by single-host or durable campaign workers; cover stuck, navigation failure, and simulation-time timeout classifications.

## 3. Analysis and integration

- [x] 3.1 Update campaign aggregation and analysis to count one authoritative behavior outcome per planned job and report startup infrastructure attempts and exhaustion separately; add tests for a successful retry and an exhausted job.
- [x] 3.2 Run simulator-free retry, result-contract, and analysis tests plus a targeted one-worker Gazebo replay of a previously affected startup scenario; verify startup faults no longer appear as behavior failures and behavior results are unchanged.
