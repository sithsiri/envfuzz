# Design

## Context

See proposal.md for the motivation. The mission driver copies Nav2's installed parameter file only when a run has no supplied `nav2.yaml`; that path already applies EnvFuzz defaults. Supplied parameter files are preserved and frozen bundles replay their saved parameters.

## Goals / Non-Goals

**Goals:**
- Apply a 0.02 m `required_movement_radius` to newly generated default Nav2 parameters.
- Keep the 10-second Nav2 movement allowance and EnvFuzz's independent 0.05 m / 10-second ground-truth stuck detector unchanged.
- Preserve explicit Nav2 configurations and replay reproducibility.

**Non-Goals:**
- Rewrite archived run bundles or change their replay parameters.
- Alter the robot footprint, costmap inflation, or recovery behavior.
- Change mission timeout or stuck-detection policy.

## Decisions

- Override `controller_server.ros__parameters.progress_checker.required_movement_radius` only on the generated-default path. This avoids silently rewriting organizer-supplied Nav2 settings; an explicit value remains authoritative.
- Store the resolved value in the generated bundle's `nav2.yaml`, which is already passed back into replay. Do not separately change the run manifest, which is not the source of truth for replayed Nav2 parameters.
- Keep the movement-time allowance at 10 seconds. Lowering only the distance threshold targets slow incremental progress without broadening the time available before progress is required.
- Preserve archived bundles as-is. Replaying a historical bundle should continue to use its stored threshold; evaluating the new default requires a newly generated bundle or an explicitly updated test fixture.

## Risks / Trade-offs

- [Small odometry changes may count as progress in Nav2] -> Keep EnvFuzz's separate ground-truth stuck detector unchanged; it still fails an episode with less than 0.05 m displacement over 10 simulation seconds.
- [A genuinely stalled goal may spend longer in Nav2 recovery behavior] -> Retain the existing mission timeout and independent stuck detector.

## Migration Plan

No bundle migration is required. New default runs generate the 0.02 m value; existing bundles and custom parameter files retain their stored values. Rollback by restoring the generated-default override to the installed Nav2 value.
