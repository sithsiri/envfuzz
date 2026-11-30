# Tasks

## 1. Generated Default Parameters

- [x] 1.1 Set the generated default Nav2 progress checker's `required_movement_radius` to 0.02 m without changing its movement-time allowance; update the mission test to verify the generated `nav2.yaml` contains the new radius and unchanged allowance.
- [x] 1.2 Verify explicitly supplied Nav2 parameters are not rewritten and frozen replay uses the saved `nav2.yaml`; run the focused mission and replay tests.
