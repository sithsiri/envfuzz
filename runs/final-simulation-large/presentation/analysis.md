# Final simulation campaign: presentation analysis

Source: `final-simulation-large/results.csv` (1,800 campaign cases).

## Main findings

- 1,789/1,800 episodes completed (99.39%; 95% Wilson CI 98.91–99.66%).
- Status counts: completed=1789, mission_failed=11. Classification counts: behavior=1800.
- 11 cases ended as mission failures. The recorded failure reason(s): 11× Robot made less than 0.05 m of ground-truth progress over 10.0 simulation seconds.
- Completion by room: Apartment 594/600 (99.00%); Corridor 595/600 (99.17%); Open room 600/600 (100.00%).
- Completion by sampler: Uniform 598/600 (99.67%); Stratified 597/600 (99.50%); Coverage 594/600 (99.00%).
- All campaign rows are unscored because no baseline/oracle was attached; these figures describe mission completion and runtime behavior, not oracle-based safety scores.
- Completion-time measure: `mission_wall_duration_s` (mission runtime, excluding simulator startup/teardown); 11 failed episodes are excluded because they have no completion time.
- Across completed episodes, an OLS model adjusting for straight-line route length, room layout, and sampler estimates 0.316 seconds longer per added clutter object (95% model-based interval 0.258 to 0.374; n=1789). This is an association in the seed-42 sample, not a causal effect.

## Clutter-free control check

The separate pilot has 1 row(s) and challenge clutter_count distribution {'2': 1}; it is not a zero-clutter control.
The main campaign contains only 2-, 4-, and 6-object clutter strata. It therefore cannot isolate a zero-clutter room/environment effect. Treat the clutter-stratified chart as descriptive, not causal; a matched zero-clutter control is needed for that comparison.
A historical empty-room control is available: 5 zero-object runs with a 4 m route, mean mission time 9.032 s. For the ratio chart, only the campaign's 4 m route group is used. However, the historical control used AMCL while the large campaign used SLAM Toolbox, and its room geometry is not matched to each benchmark layout; treat ratios as provisional reference comparisons.
Within the 4 m campaign subset (n=607), the adjusted clutter slope is 0.288 s/object (95% model-based interval 0.196 to 0.380). The mean time ratios for 2, 4, and 6 clutter objects are 1.047×, 1.141×, 1.169×.

## Scope and caveats

- The campaign uses seed 42 and 200 cases for each of 3 layouts × 3 sampling methods. The Wilson intervals describe episode-level proportions and do not account for dependence induced by a shared seed.
- The reported 11 failures are behavior-classified mission failures, not launch/infrastructure errors.
- The extra pilot is not pooled with campaign rates because it has only one observation and is not a clean-room case.

## Figures

- `completion-by-room-method.png`: completion proportions by layout and sampler with 95% Wilson intervals; labels are completed / total.
- `completion-by-clutter-count.png`: completion proportions across generated clutter counts.
- `behavior-metrics-by-room.png`: position RMSE and episode wall time distributions among completed cases.
- `completion-time-scatter.png`: individual mission times by clutter count, colored by route-distance group.
- `completion-time-ratio-by-clutter.png`: 4 m mission times divided by the mean empty-room control time; this is a reference ratio, not a matched causal estimate.
- Matching PDF files are vector exports for slide editing. `summary.csv` contains the underlying grouped statistics.
