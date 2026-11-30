# Design

## Context

The mission driver waits for simulation clock, ground-truth origin, map/transform availability, and Nav2 readiness before dispatching its first goal. If readiness never arrives by the startup deadline, it currently returns `mission_failed` with `classification: behavior`. Single-host and durable campaign schedulers already retry infrastructure-classified attempts, but they correctly avoid retrying behavior-classified outcomes.

## Goals / Non-Goals

**Goals:**

- Classify a failed pre-dispatch readiness phase as infrastructure and identify the prerequisite that did not become ready.
- Reuse the existing bounded retry policies for single-host and durable workers.
- Keep every failed startup attempt inspectable while ensuring campaign behavior analysis uses only the authoritative behavior result.

**Non-Goals:**

- Change the configured simulation-time mission limit, startup deadline, worker count, or per-container resource limits.
- Retry navigation, stuck, or timeout outcomes after a goal has been dispatched.
- Add automatic concurrency tuning or hide attempts that exhaust the retry budget.

## Decisions

1. **Use the first goal dispatch as the behavior boundary.** Before that point, missing simulation, ground-truth/odometry, map, transform, or Nav2 readiness is a setup failure. After dispatch, the existing behavior classification rules remain in force. This avoids retrying real robot outcomes while capturing the failure seen in the campaign.

2. **Return an existing infrastructure result shape with stable startup reason codes.** Set the episode classification to `infrastructure` for pre-dispatch readiness expiry and preserve specific codes such as `navigation_startup_unavailable` and `goal_transform_unavailable`. Reuse the existing `EpisodeResult` status vocabulary instead of adding a new status value and requiring a schema migration.

3. **Write a startup diagnostic snapshot in the failed attempt bundle.** Record whether the clock, ground-truth origin, SLAM map, required transforms, Nav2 action server, and lifecycle state were observed. Keep ROS/Gazebo logs and existing timing/result files. This makes an absent publisher distinguishable from a slow lifecycle transition without changing normal telemetry.

4. **Use the existing retry budget and schedulers.** Single-host and durable workers already retry infrastructure classifications and retain attempt bundles. Correct the classification at the mission boundary and verify each scheduler selects a later behavior result as authoritative. On exhaustion, preserve the final infrastructure outcome and keep the campaign incomplete rather than counting it as robot behavior.

5. **Preserve analysis semantics at the planned-job level.** A retried startup fault does not consume a behavior-episode budget or increment a navigation-failure count. A later authoritative behavior attempt counts once; infrastructure attempts and exhausted jobs remain separately visible in reports and attempt audits.

## Risks / Trade-offs

- [A readiness failure could be misclassified as infrastructure even when the scenario exposes a real simulator incompatibility] → Record stable failure phase and prerequisite diagnostics, and keep classification restricted to failures before the first goal dispatch.
- [Retries can increase campaign wall time when startup faults persist] → Honor the existing retry limit, preserve each attempt, and stop/report infrastructure exhaustion clearly.
- [Older analysis may group results by status alone] → Update campaign aggregation and report filters to use classification and authoritative-attempt metadata, while retaining status and reason for compatibility.

## Migration Plan

No input manifest migration is required. New attempts use the existing result bundle and status vocabulary with infrastructure classification and startup diagnostics. Existing completed behavior results remain reusable. On resume, already recorded behavior outcomes remain authoritative; only eligible infrastructure attempts within the configured retry policy are retried.
