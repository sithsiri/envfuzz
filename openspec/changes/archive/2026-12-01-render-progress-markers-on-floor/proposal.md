# Proposal

## Why

The elevated green and blue markers used in replay videos obstruct the robot in the rendered view. Rendering them as flat floor circles keeps the start and goal easy to identify without blocking the robot or affecting its simulated behavior.

## What Changes

- Change replay start and goal markers from elevated geometry to flat circles rendered at floor level.
- Keep the markers visible in the Gazebo review view while excluding them from robot sensing and collision behavior.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `episode-video-evidence`: Replay start and goal markers are floor-level, non-interfering graphics rather than elevated markers.

## Impact

Replay world generation and Gazebo marker rendering; no scenario format or navigation API changes.
