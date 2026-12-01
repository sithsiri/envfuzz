"""Deterministic top-down SVG of a scenario, its recorded trajectories, and oracle events."""

from __future__ import annotations


def render_case_svg(scenario: dict | None, telemetry: list[dict], events: list[dict]) -> str:
    raise NotImplementedError
