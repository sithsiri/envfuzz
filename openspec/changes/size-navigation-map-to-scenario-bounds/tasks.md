# Tasks

## 1. Compute bounded scenario map geometry

- [x] 1.1 Add simulator-free helpers to transform the scenario world rectangle into map-frame extents, apply the configured navigation margin, and align the resulting grid to its resolution; verify translated, rotated, and exact-cell-boundary cases.
- [x] 1.2 Add deterministic OccupancyGrid re-embedding that preserves observed values and fills padding with unknown cells, plus a configurable one-million-cell default ceiling; verify source-map updates, preservation of occupied/free/unknown values, and clear over-budget errors.
- [x] 1.3 Document the map-frame extent and unknown-cell semantics and verify the documented geometry matches the helper behavior.

## 2. Adapt the online SLAM map for navigation

- [x] 2.1 Add an online map adapter that combines the latest SLAM map with the scenario-sized envelope and republishes a navigation map; verify incoming map origin/size changes are represented without dropping observed cells.
- [x] 2.2 Wire the default SLAM Toolbox run so Nav2's global static layer and mission bounds check consume the same expanded map while the raw SLAM map remains available; verify topic and QoS behavior during startup and map updates.
- [x] 2.3 Record raw and resolved map extents, origin, resolution, margin, and cell count in the run bundle; verify the bundle metadata matches the published navigation map.

## 3. Verify navigation behavior and backend compatibility

- [x] 3.1 Add simulator-backed case 378 coverage and verify its goal lies within the expanded map before dispatch, the global costmap uses that extent, and unobserved padding remains unknown.
- [x] 3.2 Verify goals outside configured scenario bounds still produce the existing map-bounds failure, over-budget worlds fail before any goal is dispatched, and AMCL localization maps retain their original dimensions.
- [x] 3.3 Update navigation documentation and run the simulator-free map tests plus targeted Gazebo integration checks; verify map coverage scoring continues to use raw SLAM observations rather than padded unknown cells.
