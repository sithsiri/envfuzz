# Design

## Context

Replay marker behavior is part of the existing episode video evidence contract. See [proposal.md](proposal.md) for the motivation and [specs/episode-video-evidence/spec.md](specs/episode-video-evidence/spec.md) for the updated observable behavior.

## Goals / Non-Goals

**Goals:**
- Preserve clear start and goal identification in review video.
- Keep markers visually on the ground plane and outside collision and robot sensor behavior.

**Non-Goals:**
- Change marker colors, replay metadata, or scenario/navigation contracts.
- Add marker entities to the robot's simulated environment as physical objects.

## Decisions

- Render markers as flat circular visual geometry placed at the floor surface. This directly avoids the elevated geometry that blocks the robot in replays; retaining the current raised shapes would continue to obscure the view.
- Keep markers review-only: omit collision geometry and configure visibility so robot rendering sensors do not observe them while the Gazebo GUI does. This preserves video context without introducing physical or sensor interaction.
- Keep distinct marker colors for start and goals so their roles remain clear when both use the same circular geometry.

## Risks / Trade-offs

- [Floor surface or lighting may reduce marker contrast] → Use a small visual offset sufficient to avoid z-fighting while keeping the markers visually flush with the floor, and preserve high-contrast colors.
- [Visibility settings may differ between GUI and robot sensors] → Confirm the generated replay view shows markers while sensor rendering excludes them.
