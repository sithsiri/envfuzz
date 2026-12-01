"""Heuristics that flag behavior results which look like simulator stalls."""

from __future__ import annotations


def suspect_reasons(result: dict | None, metrics: dict) -> list[str]:
    return []
