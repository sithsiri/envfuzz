# Proposal

## Why

The interactive reviewer currently binds to one campaign selected in the server command, which makes switching campaigns require stopping and restarting the server. A reviewer should be able to select among existing campaign results from the UI while keeping each review and replay operation tied to the selected campaign.

## What Changes

- Allow the review server to start from a campaign collection directory and discover eligible campaign directories.
- Add a campaign selector to the review interface and load candidates, details, reviews, artifacts, and replay jobs for the selected campaign.
- Preserve direct single-campaign startup for existing `envfuzz review CAMPAIGN --serve` usage.
- Scope all file and replay operations to the selected campaign and reject paths outside it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `failure-analysis-review`: the interactive reviewer supports selecting a campaign from the UI when started with a campaign collection.

## Impact

- `src/envfuzz/cli.py` and `src/envfuzz/review_gui.py` for CLI startup, discovery, campaign switching, and campaign-scoped operations.
- `docs/failure-analysis.md` and CLI documentation for collection startup and compatibility behavior.
- Review UI and server contract tests. No result-bundle or manual-review schema changes are expected.
