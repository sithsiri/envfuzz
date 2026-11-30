# Proposal

## Why

Nav2's default progress checker requires 0.5 m of movement within 10 seconds, which can treat slow traversal through narrow gaps as a navigation failure. Reducing the default movement radius to 0.02 m should tolerate incremental progress while preserving EnvFuzz's separate ground-truth stuck detection.

## What Changes

- Set `required_movement_radius` to 0.02 m in generated default Nav2 parameters.
- Keep the progress checker's movement-time allowance and EnvFuzz's stuck-detection settings unchanged.
- Preserve explicitly supplied Nav2 parameters and frozen replay bundle settings.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `simulation-profiles`: specify the default Nav2 progress-checker movement radius and retain replay of frozen navigation settings.

## Impact

- `src/envfuzz/mission.py`: generated default Nav2 parameter handling.
- `tests/test_mission.py`: coverage for the generated default and preserved custom parameters.
- Existing run bundles remain unchanged; their saved `nav2.yaml` continues to determine replay behavior.
