"""Score campaign runs against per-case obstacle-free baseline twins."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from pathlib import Path
from queue import SimpleQueue
import shutil
import sqlite3

from .campaign import load_plan, reject_durable_ledger
from .campaign_index import INDEX_TIMEOUT_S, index_error, refresh_index
from .oracle import save_baseline
from .oracle_config import load_oracle
from .results import EpisodeResult
from .scenario import Scenario
from .scoring import apply_baseline, baseline_from_trials
from .workers import WorkerLimits, run_worker

_TWIN_CLEAR = {
    "objects": [],
    "events": None,
    "actors": None,
    "floor_drops": None,
    "floor_patches": None,
    "surface_friction": None,
}


def _select_behavior_attempts(root: Path) -> dict[int, tuple[str, Path]]:
    try:
        with closing(sqlite3.connect(root / "results.sqlite3", timeout=INDEX_TIMEOUT_S)) as database:
            rows = database.execute(
                "SELECT case_id, status, bundle FROM attempts "
                "WHERE classification = 'behavior' "
                "ORDER BY case_id, attempt DESC"
            ).fetchall()
    except sqlite3.Error as error:
        raise index_error(root, error) from error
    selected: dict[int, tuple[str, Path]] = {}
    for case_id, status, bundle_rel in rows:
        if case_id not in selected:
            selected[case_id] = (status, root / bundle_rel)
    return selected


def score_campaign(root: Path, limits: WorkerLimits, workers: int, oracle_file: Path | None) -> list[dict]:
    """Run missing clean twins and rescore each campaign case against its twin baseline."""
    root = root.resolve()
    reject_durable_ledger(root)
    manifest, cases = load_plan(root)
    oracle = load_oracle(oracle_file)
    refresh_index(root)
    selected = _select_behavior_attempts(root)

    twins = {
        case_id: (
            cases[case_id - 1].scenario.model_copy(update=_TWIN_CLEAR),
            root / "twins" / f"case-{case_id:06d}" / "bundle",
        )
        for case_id in sorted(selected)
    }
    twin_results: dict[int, EpisodeResult] = {}
    missing: list[tuple[int, Scenario, Path]] = []
    for case_id, (twin_scenario, twin_bundle) in twins.items():
        twin_result_path = twin_bundle / "result.json"
        if twin_result_path.is_file():
            twin = EpisodeResult.model_validate_json(twin_result_path.read_text(encoding="utf-8"))
            if twin.classification != "infrastructure":
                twin_results[case_id] = twin
                continue
        # Interrupted or infrastructure-failed twins are rerun from a clean directory.
        shutil.rmtree(twin_bundle.parent, ignore_errors=True)
        missing.append((case_id, twin_scenario, twin_bundle))

    if missing:
        (root / "twins").mkdir(exist_ok=True)
        available: SimpleQueue[int] = SimpleQueue()
        for domain_id in range(10, 10 + workers):
            available.put(domain_id)

        def run_twin(twin_scenario: Scenario, twin_bundle: Path) -> EpisodeResult:
            domain_id = available.get()
            try:
                return run_worker(
                    twin_scenario, twin_bundle, manifest.timeout, manifest.watchdog,
                    limits, domain_id=domain_id,
                )
            finally:
                available.put(domain_id)

        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(run_twin, twin_scenario, twin_bundle): case_id
                for case_id, twin_scenario, twin_bundle in missing
            }
            for future in as_completed(futures):
                case_id = futures[future]
                twin_results[case_id] = future.result()

    rows: list[dict] = []
    for case_id in sorted(selected):
        orig_status, case_bundle = selected[case_id]
        twin_scenario, twin_bundle = twins[case_id]
        twin = twin_results[case_id]
        if twin.status != "completed":
            rows.append({
                "case": case_id,
                "status": orig_status,
                "twin_status": twin.status,
                "scored": False,
                "score": None,
                "tiers_hit": [],
            })
            continue
        try:
            baseline = baseline_from_trials(twin_scenario, [twin_bundle], [twin.sim_duration])
            save_baseline(baseline, twin_bundle.parent / "baseline.json")
            result_path = case_bundle / "result.json"
            result = EpisodeResult.model_validate_json(result_path.read_text(encoding="utf-8"))
            apply_baseline(result, cases[case_id - 1].scenario, case_bundle, baseline, oracle)
        except ValueError as error:
            rows.append({
                "case": case_id,
                "status": orig_status,
                "twin_status": twin.status,
                "scored": False,
                "score": None,
                "tiers_hit": [],
                "error": str(error),
            })
            continue
        pending = result_path.with_name("result.json.tmp")
        pending.write_text(result.model_dump_json(indent=2) + "\n", encoding="utf-8")
        pending.replace(result_path)
        rows.append({
            "case": case_id,
            "status": result.status,
            "twin_status": "completed",
            "scored": True,
            "score": result.score,
            "tiers_hit": result.tiers_hit,
        })

    refresh_index(root)
    return rows
