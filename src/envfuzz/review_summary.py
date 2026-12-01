"""Campaign-level aggregates for the review GUI overview panel."""

from __future__ import annotations


def _bump_group(groups: dict[str, dict[str, int]], key: str, failed: bool) -> None:
    entry = groups.setdefault(key, {"total": 0, "failed": 0})
    entry["total"] += 1
    if failed:
        entry["failed"] += 1


def campaign_summary(candidates: list[dict]) -> dict:
    by_status: dict[str, int] = {}
    by_layout: dict[str, dict[str, int]] = {}
    by_strategy: dict[str, dict[str, int]] = {}
    by_tier: dict[str, int] = {}
    review: dict[str, int] = {}
    suspect = 0
    presentation_candidates = 0

    for row in candidates:
        status = row.get("status") or "unknown"
        failed = status != "completed"
        by_status[status] = by_status.get(status, 0) + 1
        _bump_group(by_layout, row.get("layout") or "unknown", failed)
        _bump_group(by_strategy, row.get("strategy") or "unknown", failed)
        for tier in set(row.get("tiers_hit") or ()):
            by_tier[tier] = by_tier.get(tier, 0) + 1
        if row.get("suspect_reasons"):
            suspect += 1
        review_status = row.get("review_status") or "unreviewed"
        review[review_status] = review.get(review_status, 0) + 1
        if row.get("presentation_candidate"):
            presentation_candidates += 1

    return {
        "total": len(candidates),
        "by_status": dict(sorted(by_status.items())),
        "by_layout": dict(sorted(by_layout.items())),
        "by_strategy": dict(sorted(by_strategy.items())),
        "by_tier": dict(sorted(by_tier.items())),
        "suspect": suspect,
        "review": dict(sorted(review.items())),
        "presentation_candidates": presentation_candidates,
    }
