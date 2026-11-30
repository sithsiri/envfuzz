# Design

## Context

See proposal.md for motivation. The current CLI accepts a campaign path and the HTTP handler closes over that campaign and one replay-job manager. Campaign artifacts and review records are stored under each campaign directory, so switching campaigns must switch every operation's root together.

## Goals / Non-Goals

**Goals:**
- Let the existing review server handle a directory containing multiple campaigns and let the operator choose one in the page.
- Keep single-campaign startup and its current default behavior.
- Keep each selected campaign's review and replay state isolated and preserve path containment checks.

**Non-Goals:**
- Combining candidates from multiple campaigns into one queue.
- Discovering campaigns recursively or managing campaigns from the reviewer.
- Changing campaign result formats or manual-review schemas.

## Decisions

- Distinguish a campaign directory from a collection by the campaign index marker (`results.sqlite3`). A campaign path continues to select only itself; otherwise, treat the supplied directory as a collection and discover its immediate child directories with that marker. This preserves current invocations and makes collection scope explicit.
- Provide a small campaign-list endpoint and a campaign identifier on campaign-dependent API requests. The server resolves identifiers only against the discovered, canonical campaign paths; it never accepts an arbitrary filesystem path from the browser.
- Keep selected campaign state in the browser and pass it with candidate, detail, review, artifact, and replay requests. Create or reuse replay-job managers keyed by canonical campaign path so each campaign retains its own replay job store and output location.
- Return a clear empty state when a collection contains no eligible campaigns. If there is exactly one eligible campaign, it may be selected by default; with multiple campaigns, require an explicit UI selection.

Alternatives considered: changing the CLI to require a new `--campaigns` flag would make the directory mode explicit but add a new invocation path unnecessarily; a directory with `results.sqlite3` already has an unambiguous single-campaign meaning. Taking arbitrary paths in API requests was rejected because it would undermine existing artifact containment guarantees.

## Risks / Trade-offs

- [Campaign discovery rules could miss nested or differently structured results] → Limit discovery to immediate children with the known index marker and document the expected directory structure.
- [A campaign switch could leave stale detail or replay content visible] → Clear selection-specific detail and job state before loading the newly selected campaign.
- [Several replay managers could retain executor threads] → Keep managers scoped to discovered campaigns and shut down their executors when the server stops.

## Migration Plan

No data migration is required. Existing single-campaign command lines continue to work. To use the selector, pass the parent directory containing campaign directories to `envfuzz review DIRECTORY --serve`. Rollback consists of using the previous single-campaign invocation; existing review and replay files remain unchanged.
