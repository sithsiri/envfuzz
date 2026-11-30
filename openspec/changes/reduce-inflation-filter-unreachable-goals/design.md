# Design

## Context

See `proposal.md` for motivation. Existing scenario checks are simulator-free and can perform reference-grid reachability analysis, but ordinary generated candidates do not consistently require that check. Navigation profiles resolve costmap parameters that are copied into runtime bundles.

## Goals / Non-Goals

**Goals:**
- Keep preflight deterministic and independent of ROS, Gazebo, and display services.
- Use one explicit clearance value for generated-map acceptance and the new default inflation configuration.
- Keep old run bundles reproducible with their resolved navigation parameters.
- Give complex missions a consistent 120-second default and stop sustained no-progress episodes promptly using simulation time.

**Non-Goals:**
- Guarantee that every accepted path will succeed under the full Nav2 controller, localization, and simulation dynamics.
- Change the robot's physical footprint or add runtime map repair.
- Filter deliberately authored adversarial scenarios that explicitly opt out.

## Decisions

1. **Use 0.40 m as the default effective preflight clearance and both costmap inflation radii.** Keep the robot footprint at 0.22 m, leaving 0.18 m of planning clearance. The value is a proposal-level starting point informed by case 47: the current 0.22 m physical-radius grid accepts its clutter layout, while a 0.45 m radius rejects it. A 0.40 m radius still accepts that case, so lowering the inflation setting alone does not falsely claim case 47 is solved. The deterministic filter checks collision-free paths against an explicit 0.40 m effective radius (physical footprint plus margin), rather than assuming every Nav2 inflated cost is lethal. Nav2's inflation layer assigns graded costs outside the inscribed obstacle radius; a path can traverse some of those cells depending on planner settings.

   **Alternative considered:** Set the hard preflight radius equal only to the physical 0.22 m footprint. Rejected because current behavior already allows clutter-adjacent goals like case 47 through generation despite repeated stalls.

2. **Apply the filter at generated-candidate acceptance boundaries.** Both fuzzer-generated and campaign-generated scenarios must check start and ordered goals for clearance and route reachability on the deterministic reference map before they enter the runnable queue. Return stable diagnostics naming the waypoint and obstacle or unreachable route. Keep the check in the simulator-free scenario/map layer so it can run in headless environments and be reused consistently.

   **Alternative considered:** Require callers to request reachability through challenge metadata. Rejected for generated scenarios because that leaves default campaign paths able to select unreachable layouts. Explicit opt-out remains available for manually authored adversarial scenarios and must be recorded.

3. **Resolve settings per run and preserve them in bundles.** New default runs resolve both local and global `inflation_radius` to 0.40 m and record those values alongside the existing robot/profile settings. Replay consumes the stored settings from the source bundle, including old 0.70 m values, rather than silently applying new defaults.

   **Alternative considered:** Rewrite old bundles or force current defaults during replay. Rejected because it would change the conditions being reviewed and break reproducibility.

4. **Use 120 simulation seconds as the default mission limit for new runs.** Apply it across CLI, campaign, and classroom entry points; explicit manifest/challenge/CLI timeout values continue to override the default. Keep the wall-clock watchdog as a separate infrastructure safety limit.

   **Alternative considered:** Raise only the classroom limit. Rejected because it would leave other newly created mission configurations with inconsistent defaults.

5. **Stop on a sustained stuck window using ground-truth pose and simulation time.** While a mission is incomplete, compare ground-truth positions over a rolling 10-second window. If net displacement is below the existing 0.05 m threshold, terminate with behavior status `mission_failed`, record the stuck event and its measured displacement/window, and preserve the ordinary cleanup path. This applies the existing oracle's threshold as an episode termination condition; it does not use wall-clock elapsed time.

   **Alternative considered:** Keep stuck detection as a post-run scoring event only. Rejected because the requested behavior is to stop spending the remaining mission budget after sustained immobility.

## Risks / Trade-offs

- [Reduced inflation may let the planner route closer to obstacles] → Keep the physical footprint unchanged and apply the explicit 0.40 m effective clearance to generated layouts; compare representative clutter cases during implementation.
- [The grid approximation may disagree with Nav2 costs or runtime dynamics] → Define preflight as a deterministic geometry/reachability screen, not a guarantee of mission success; retain Nav2 as the runtime authority.
- [Filtering can reduce candidate acceptance or diversity] → Emit stable rejection reasons and ensure generation can continue searching within its existing attempt budget.
- [Existing profile files and bundles may resolve parameters through different paths] → Record resolved values in every new bundle and add replay coverage for legacy recorded values.
- [A robot may pause briefly during a valid maneuver and be mistaken for stuck] → Require a full 10-second simulation-time window with less than 0.05 m net ground-truth displacement, and keep both thresholds explicit in the resolved oracle/runtime configuration.
- [A longer mission limit can increase worst-case compute time] → Retain the independent wall-clock watchdog and allow explicit per-run timeout limits.

## Migration Plan

1. Change the default profile values for new runs and verify bundle serialization records both radii.
2. Wire clearance-aware preflight into all generated candidate acceptance paths; leave explicit manual adversarial opt-out behavior intact.
3. Replay existing bundles using their recorded settings. No migration of historical artifacts is required.
4. Set new-run mission defaults to 120 seconds, retaining explicitly configured timeouts and the separate wall-clock watchdog; apply the stuck termination rule to new runtime behavior.
5. Roll back by restoring the previous default profile, timeout, and stuck behavior and disabling the generated-candidate filter; archived bundle settings remain valid either way.
