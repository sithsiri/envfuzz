# Tasks

## 1. Campaign discovery and server APIs

- [x] 1.1 Update the review CLI to accept either a single campaign or a campaign collection, preserving current options; verify with CLI tests for both path types and invalid collection paths.
- [x] 1.2 Add canonical campaign discovery and selection resolution using `results.sqlite3`; verify only immediate eligible children are exposed and arbitrary paths are rejected.
- [x] 1.3 Route candidate, detail, review, artifact, and replay APIs through the selected campaign and isolate replay managers by campaign; verify API tests cover switching, containment, and per-campaign persistence.

## 2. Campaign selection interface

- [x] 2.1 Add campaign listing and selection controls to the review page, refresh campaign-specific data on change, and show an empty state when no campaigns are available; verify UI behavior with review server tests.
- [x] 2.2 Preserve direct single-campaign presentation and default single-campaign operation; verify existing reviewer tests continue to pass.

## 3. Documentation and integration

- [x] 3.1 Document collection directory structure and `envfuzz review DIRECTORY --serve` usage while retaining the single-campaign example; verify commands and paths match the CLI.
- [x] 3.2 Run the focused review GUI and CLI test suites and validate the change with `openspec validate select-review-campaign --strict`.
