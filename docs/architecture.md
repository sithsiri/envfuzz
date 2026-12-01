# Architecture

EnvFuzz separates deterministic scenario contracts and result analysis from the
optional ROS 2/Gazebo runtime. This keeps validation, compilation, scoring, and
campaign bookkeeping testable without a simulator while allowing live episodes
to exercise the full navigation stack.

## Simplified overview

```mermaid
flowchart LR
    Inputs["Scenario & campaign<br/>world, goals, settings"] --> Engine["EnvFuzz<br/>validate, build, run"]
    Engine --> Runtime["ROS 2 + Gazebo<br/>Nav2 simulates the robot"]
    Runtime --> Evidence["Evidence & review<br/>scores, bundles, plots, GUI"]
```

**Talk track:** Define a scenario or campaign; EnvFuzz validates it, builds the
world, and runs an episode in ROS 2 and Gazebo. It scores the outcome against
configured oracles and, for campaign scoring, clean twins, then saves replayable
results for review.

Presentation export: [simplified architecture diagram (PNG)](figures/architecture-overview.png).

```mermaid
flowchart LR
    subgraph Inputs["Inputs and entry points"]
        YAML["Scenario YAML"]
        Config["Nav2 / oracle / profile config"]
        CLI["envfuzz CLI"]
        CampaignYAML["Campaign YAML"]
        ReviewUI["Campaign review GUI"]
    end

    subgraph Core["Simulator-free Python contracts"]
        Scenario["Scenario model<br/>load + validate"]
        Compile["Deterministic SDF compiler<br/>canonical JSON + hash"]
        Generate["Fuzzer / campaign sampler<br/>seeded candidates and plans"]
        Runner["Episode runner<br/>simulation timeout + wall watchdog"]
        Contract["Result contracts<br/>EpisodeResult + schemas"]
        Oracle["Oracle + scoring<br/>baseline calibration and detectors"]
        Triage["Failure triage<br/>suspect simulator stalls"]
        TwinScore["Campaign scorer<br/>clean twins + per-case baselines"]
        Evidence["Reports / analysis / presentation evidence<br/>metrics, plots, corpus"]
        Review["Campaign review<br/>summary, triage, artifact review"]
    end

    subgraph Runtime["Optional ROS 2 + Gazebo runtime"]
        Launch["envfuzz_sim headless launch"]
        Gazebo["Gazebo Harmonic<br/>compiled world + TurtleBot"]
        Bridge["ros_gz_bridge"]
        Nav["Nav2<br/>planner, controller, recovery"]
        Mapping["SLAM Toolbox / AMCL / RTAB-Map"]
        MapAdapter["Scenario-sized map adapter<br/>unknown padding for online SLAM"]
        Mission["ROS mission node<br/>goals, map bounds, telemetry, stuck timer"]
        Timeline["Timeline plugin<br/>scheduled environment edits"]
    end

    subgraph Artifacts["Durable artifacts"]
        Bundle["Episode bundle<br/>scenario.json, world.sdf, result.json"]
        Trace["Telemetry and diagnostics<br/>telemetry, maps, logs, metrics"]
        Campaign["Campaign directory<br/>plan, results.csv, case attempts"]
        Baseline["Baseline bundle"]
        TwinBundle["Clean-twin bundles<br/>attempts + per-case baselines"]
    end

    YAML --> CLI
    CampaignYAML --> CLI
    Config --> CLI
    ReviewUI --> Review
    CLI --> Scenario
    CLI --> Generate
    CLI --> TwinScore
    Scenario --> Compile
    Generate --> Scenario
    Generate --> Runner
    Compile --> Runner
    Runner --> Contract
    Runner --> Launch
    Config --> Launch
    Launch --> Gazebo
    Launch --> Bridge
    Launch --> Nav
    Launch --> Mapping
    Mapping --> MapAdapter
    MapAdapter --> Nav
    MapAdapter --> Mission
    Launch --> Mission
    Compile --> Gazebo
    Timeline --> Gazebo
    Gazebo <--> Bridge
    Bridge <--> Nav
    Bridge <--> Mapping
    Mission <--> Nav
    Mission --> Trace
    Gazebo --> Trace
    Mission --> Contract
    Contract --> Bundle
    Trace --> Bundle
    Bundle --> Oracle
    Baseline --> Oracle
    Oracle --> Contract
    Contract --> Evidence
    Bundle --> Evidence
    Generate --> Campaign
    Bundle --> Campaign
    Campaign --> TwinScore
    Bundle --> TwinScore
    TwinScore --> Runner
    Contract --> TwinBundle
    TwinBundle --> TwinScore
    TwinScore -->|rescores| Bundle
    TwinScore -->|updates campaign index| Campaign
    Bundle --> Triage
    Triage --> TwinScore
    Campaign --> Review
    Bundle --> Review
    Triage --> Review
    CLI -. replay original inputs .-> Runner
    Review -. request replay .-> Runner

    classDef deterministic fill:#e8f3ff,stroke:#2463a6,color:#102a43
    classDef runtime fill:#fff3df,stroke:#b36b00,color:#4a2b00
    classDef artifact fill:#eaf7ea,stroke:#398439,color:#173b17
    class Scenario,Compile,Generate,Runner,Contract,Oracle,Triage,TwinScore,Evidence,Review deterministic
    class Launch,Gazebo,Bridge,Nav,Mapping,MapAdapter,Mission,Timeline runtime
    class Bundle,Trace,Campaign,Baseline,TwinBundle artifact
```

Presentation export: [architecture diagram (PNG)](figures/architecture.png).

## Main paths

- **Single episode:** `CLI` loads a scenario, `Scenario` validates it, and
  `Compile` produces the deterministic `world.sdf`. `Runner` either writes a
  simulator-free smoke bundle or starts the Gazebo path. The ROS mission node
  sends goals through Nav2, records simulation-time ground truth and estimates,
  and writes telemetry. The result bundle is then scored and rendered.
- **Fuzzing and campaigns:** `Generate` creates seeded valid scenarios or a
  frozen campaign plan. Each case uses the same episode path, while campaign
  indexing and attempt/worker bookkeeping preserve resumability and
  reproducibility. `campaign-score` selects behavior attempts, runs a clean
  obstacle-free twin for each case when needed, calibrates a per-case baseline,
  and rescales the original result. Suspect simulator stalls are not attributed
  to the environment; twin attempts and baselines remain in the campaign's
  durable artifacts.
- **Replay and review:** a saved bundle supplies the original scenario and
  runtime settings. Replay uses the same runner, and `Evidence` compares
  signatures, telemetry, maps, logs, and oracle events before a case is treated
  as reproducible evidence. The campaign review GUI summarizes campaign
  outcomes, surfaces suspect-run triage, and links case artifacts and replay
  evidence for manual review.

The episode deadline is based on **simulation time**. Wall-clock time is used
only by the runner/watchdog to detect startup or infrastructure stalls.

Optional oracle detector plugins registered under `envfuzz.detectors` run during
baseline scoring when enabled in `oracle.yaml`. Adding
`extensions: [near_collision]` enables the static-obstacle clearance detector,
which flags ground-truth clearance drops below the baseline threshold
`near_collision_m` (default `0.05` m) as tier `T4` events.

For online SLAM backends, the mission node keeps SLAM's raw `/map` and publishes
a navigation map on `/envfuzz/navigation_map`. It sizes that map to the
scenario-world bounds transformed through the same startup alignment used for
goals, adds the configured navigation margin, and rounds outward to the SLAM
grid's resolution and orientation. New cells remain unknown (`-1`); they do
not contain simulated ground truth. If the expanded map exceeds the configured
cell budget, the run reports a navigation-map size failure before dispatching
a goal. AMCL continues to use its supplied localization map unchanged.
The default margin is the global inflation radius plus the robot radius plus
one map cell; `ENVFUZZ_NAVIGATION_MAP_MARGIN_M` sets the complete margin when
overridden. The default maximum is one million cells and can be changed with
`ENVFUZZ_NAVIGATION_MAP_MAX_CELLS`.
Map coverage scoring continues to use the raw SLAM observations, so unknown
padding does not count as explored space.

Before each Nav2 dispatch, the ROS mission converts the authored
scenario-world goal into the `map` frame using the startup map-to-robot
alignment, then checks it against the same active navigation grid consumed by
the global costmap. The grid origin is the lower-left corner of cell `(0, 0)`,
rotated by the origin yaw. Its covered area includes the lower edges and
excludes the upper edges at `origin + (width, height) * resolution`. The check
reports map coverage only; Nav2 can still fail to plan to an in-bounds goal.
