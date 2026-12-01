from envfuzz.review_summary import campaign_summary


def test_campaign_summary_empty():
    assert campaign_summary([]) == {
        "total": 0,
        "by_status": {},
        "by_layout": {},
        "by_strategy": {},
        "by_tier": {},
        "suspect": 0,
        "review": {},
        "presentation_candidates": 0,
    }


def test_campaign_summary_mixed_rows():
    rows = [
        {
            "status": "timeout",
            "layout": "corridor",
            "strategy": "uniform",
            "tiers_hit": ["T2", "T1", "T2"],
            "suspect_reasons": ["slow_simulation"],
            "review_status": "confirmed",
            "presentation_candidate": True,
        },
        {
            "status": "completed",
            "layout": "apartment",
            "strategy": "coverage",
            "tiers_hit": ["T1"],
            "suspect_reasons": [],
            "review_status": "unreviewed",
            "presentation_candidate": False,
        },
        {
            "status": "mission_failed",
            "layout": "apartment",
            "strategy": "uniform",
            "tiers_hit": [],
            "suspect_reasons": ["early_exit", "no_movement"],
            "review_status": "reviewing",
            "presentation_candidate": False,
        },
    ]

    summary = campaign_summary(rows)

    assert summary == {
        "total": 3,
        "by_status": {"completed": 1, "mission_failed": 1, "timeout": 1},
        "by_layout": {
            "apartment": {"total": 2, "failed": 1},
            "corridor": {"total": 1, "failed": 1},
        },
        "by_strategy": {
            "coverage": {"total": 1, "failed": 0},
            "uniform": {"total": 2, "failed": 2},
        },
        "by_tier": {"T1": 2, "T2": 1},
        "suspect": 2,
        "review": {"confirmed": 1, "reviewing": 1, "unreviewed": 1},
        "presentation_candidates": 1,
    }
    assert list(summary["by_status"]) == ["completed", "mission_failed", "timeout"]
    assert list(summary["by_layout"]) == ["apartment", "corridor"]
    assert list(summary["by_strategy"]) == ["coverage", "uniform"]
    assert list(summary["review"]) == ["confirmed", "reviewing", "unreviewed"]


def test_campaign_summary_tolerates_missing_optional_keys():
    summary = campaign_summary([{}, {"status": "completed"}])
    assert summary == {
        "total": 2,
        "by_status": {"completed": 1, "unknown": 1},
        "by_layout": {"unknown": {"total": 2, "failed": 1}},
        "by_strategy": {"unknown": {"total": 2, "failed": 1}},
        "by_tier": {},
        "suspect": 0,
        "review": {"unreviewed": 2},
        "presentation_candidates": 0,
    }
