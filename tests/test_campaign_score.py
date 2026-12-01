import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from typer.testing import CliRunner

from envfuzz import campaign_score
from envfuzz.campaign import prepare_campaign
from envfuzz.campaign_score import score_campaign
from envfuzz.claims import ClaimStore
from envfuzz.cli import app
from envfuzz.results import EpisodeResult
from envfuzz.workers import WorkerLimits


def _write_trace(path: Path, pose_error: float) -> None:
    rows = [
        {
            "ground_truth": {"sim_time": round(t * 0.1, 2), "x": t * 0.1, "y": 0.0, "yaw": 0.0},
            "estimated": {"sim_time": round(t * 0.1, 2), "x": t * 0.1 + pose_error, "y": 0.0, "yaw": 0.0},
        }
        for t in range(15)
    ]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def _write_bundle(
    bundle: Path, scenario, result: EpisodeResult, *, pose_error: float = 0.02, nav2: str = "nav2: {}\n",
) -> None:
    bundle.mkdir(parents=True, exist_ok=True)
    (bundle / "scenario.json").write_text(scenario.canonical_json(), encoding="utf-8")
    (bundle / "nav2.yaml").write_text(nav2, encoding="utf-8")
    _write_trace(bundle / "telemetry.jsonl", pose_error)
    (bundle / "result.json").write_text(result.model_dump_json(indent=2) + "\n", encoding="utf-8")


def _tiny_campaign(tmp_path: Path, episodes_per_cell: int = 2) -> tuple[Path, list]:
    manifest = tmp_path / "campaign.yaml"
    manifest.write_text(
        f"layouts: [corridor]\nmethods: [uniform]\nseeds: [3]\nepisodes_per_cell: {episodes_per_cell}\n",
        encoding="utf-8",
    )
    output = tmp_path / "campaign"
    _, cases = prepare_campaign(manifest, output)
    return output, cases


def test_score_campaign_scores_and_resumes_from_existing_twins(tmp_path, monkeypatch):
    output, cases = _tiny_campaign(tmp_path, episodes_per_cell=3)
    # Case 1: earlier behavior attempt 1, highest behavior attempt 2 (parallel), infra attempt 3.
    _write_bundle(
        output / "case-000001" / "attempt-000001" / "bundle",
        cases[0].scenario,
        EpisodeResult(status="completed", classification="behavior", sim_duration=10.0),
        pose_error=0.01,
    )
    case1_bundle = output / "case-000001" / "attempt-000002" / "bundle"
    _write_bundle(
        case1_bundle,
        cases[0].scenario,
        EpisodeResult(status="completed", classification="behavior", sim_duration=12.0),
        pose_error=0.5,
    )
    _write_bundle(
        output / "case-000001" / "attempt-000003" / "bundle",
        cases[0].scenario,
        EpisodeResult(status="watchdog", classification="infrastructure"),
    )
    # Case 2: sequential attempt layout with clean error (scored 0). Case 3: no behavior attempt -> skipped.
    _write_bundle(
        output / "case-000002" / "attempt-000001",
        cases[1].scenario,
        EpisodeResult(status="completed", classification="behavior", sim_duration=10.0),
        pose_error=0.02,
    )
    oracle = tmp_path / "oracle.yaml"
    oracle.write_text("version: 1\ntiers:\n  T2: {label: Drift, points: 5}\n", encoding="utf-8")

    calls = []

    def fake_worker(scenario, bundle: Path, timeout, watchdog, limits, *, domain_id=None):
        calls.append((bundle, scenario, domain_id, limits))
        assert scenario.objects == []
        assert scenario.events is None
        assert scenario.actors is None
        assert scenario.floor_drops is None
        assert scenario.floor_patches is None
        assert scenario.surface_friction is None
        assert domain_id in {10, 11}
        twin_result = EpisodeResult(status="completed", classification="behavior", sim_duration=8.0)
        _write_bundle(bundle, scenario, twin_result, pose_error=0.01)
        return twin_result

    monkeypatch.setattr(campaign_score, "run_worker", fake_worker)

    rows = score_campaign(output, WorkerLimits(), workers=2, oracle_file=oracle)
    assert len(calls) == 2
    assert rows == [
        {"case": 1, "status": "completed", "twin_status": "completed",
         "scored": True, "score": 5, "tiers_hit": ["T2"]},
        {"case": 2, "status": "completed", "twin_status": "completed",
         "scored": True, "score": 0, "tiers_hit": []},
    ]
    assert (output / "twins" / "case-000001" / "attempt-000001" / "baseline.json").is_file()
    rescored = EpisodeResult.model_validate_json((case1_bundle / "result.json").read_text(encoding="utf-8"))
    assert rescored.baseline_sha256 is not None
    assert rescored.score == 5
    assert rescored.tiers_hit == ["T2"]

    with closing(sqlite3.connect(output / "results.sqlite3")) as database:
        db_score = database.execute(
            "SELECT score FROM attempts WHERE case_id = 1 AND attempt = 2"
        ).fetchone()[0]
        assert db_score == 5

    # Second invocation reuses existing twin result.json without calling run_worker again.
    rows_again = score_campaign(output, WorkerLimits(), workers=2, oracle_file=oracle)
    assert len(calls) == 2
    assert rows_again == rows


def test_score_campaign_skips_scoring_when_twin_fails_or_mismatches(tmp_path, monkeypatch):
    output, cases = _tiny_campaign(tmp_path, episodes_per_cell=2)
    bundle1 = output / "case-000001" / "attempt-000001"
    _write_bundle(
        bundle1, cases[0].scenario,
        EpisodeResult(status="completed", classification="behavior", sim_duration=10.0),
        pose_error=0.5,
    )
    orig1_bytes = (bundle1 / "result.json").read_bytes()

    bundle2 = output / "case-000002" / "attempt-000001"
    _write_bundle(
        bundle2, cases[1].scenario,
        EpisodeResult(status="completed", classification="behavior", sim_duration=10.0),
        pose_error=0.5, nav2="nav2: {different: true}\n",
    )
    orig2_bytes = (bundle2 / "result.json").read_bytes()

    def fake_worker(scenario, bundle: Path, timeout, watchdog, limits, *, domain_id=None):
        if bundle.parent.parent.name == "case-000001":
            result = EpisodeResult(status="timeout", classification="behavior", sim_duration=120.0)
        else:
            result = EpisodeResult(status="completed", classification="behavior", sim_duration=9.0)
        _write_bundle(bundle, scenario, result, pose_error=0.01)
        return result

    monkeypatch.setattr(campaign_score, "run_worker", fake_worker)

    rows = score_campaign(output, WorkerLimits(), workers=1, oracle_file=None)
    assert rows[0] == {
        "case": 1, "status": "completed", "twin_status": "timeout",
        "scored": False, "score": None, "tiers_hit": [],
    }
    assert rows[1]["case"] == 2
    assert rows[1]["scored"] is False
    assert "do not match" in rows[1]["error"]
    assert (bundle1 / "result.json").read_bytes() == orig1_bytes
    assert (bundle2 / "result.json").read_bytes() == orig2_bytes
    assert not (output / "twins" / "case-000001" / "attempt-000001" / "baseline.json").exists()



def test_score_campaign_reruns_infrastructure_failed_twins(tmp_path, monkeypatch):
    output, cases = _tiny_campaign(tmp_path, episodes_per_cell=1)
    _write_bundle(output / "case-000001" / "attempt-000001", cases[0].scenario,
                  EpisodeResult(status="completed", classification="behavior", sim_duration=10.0))
    stale = output / "twins" / "case-000001" / "attempt-000001" / "bundle"
    _write_bundle(stale, cases[0].scenario, EpisodeResult(status="watchdog", classification="infrastructure"))
    calls = []

    def fake_worker(scenario, bundle: Path, timeout, watchdog, limits, *, domain_id=None):
        calls.append(bundle)
        result = EpisodeResult(status="completed", classification="behavior", sim_duration=9.0)
        _write_bundle(bundle, scenario, result)
        return result

    monkeypatch.setattr(campaign_score, "run_worker", fake_worker)

    rows = score_campaign(output, WorkerLimits(), workers=1, oracle_file=None)
    assert calls == [output / "twins" / "case-000001" / "attempt-000002" / "bundle"]
    assert (stale / "result.json").is_file()
    assert rows[0]["scored"] is True

def test_score_campaign_rejects_durable_ledger(tmp_path, monkeypatch):
    output, cases = _tiny_campaign(tmp_path, episodes_per_cell=1)
    ClaimStore(output).initialize(len(cases))
    monkeypatch.setattr(
        campaign_score, "run_worker",
        lambda *args, **kwargs: pytest.fail("run_worker must not run"),
    )

    with pytest.raises(ValueError, match="durable workers"):
        score_campaign(output, WorkerLimits(), workers=1, oracle_file=None)


def test_cli_campaign_score_prints_rows_and_handles_errors(tmp_path, monkeypatch):
    output, _ = _tiny_campaign(tmp_path, episodes_per_cell=1)
    oracle = tmp_path / "oracle.yaml"
    oracle.write_text("version: 1\n", encoding="utf-8")
    calls = []

    def fake_score(root, limits, workers, oracle_file):
        calls.append((root, limits, workers, oracle_file))
        return [
            {"case": 1, "status": "completed", "twin_status": "completed",
             "scored": True, "score": 0, "tiers_hit": []},
            {"case": 2, "status": "mission_failed", "twin_status": "timeout",
             "scored": False, "score": None, "tiers_hit": []},
            {"case": 3, "status": "timeout", "twin_status": "completed",
             "scored": True, "score": 3, "tiers_hit": ["T1", "T2"]},
        ]

    monkeypatch.setattr("envfuzz.cli.score_campaign", fake_score)
    result = CliRunner().invoke(app, [
        "campaign-score", str(output),
        "--oracle", str(oracle),
        "--workers", "4",
        "--image", "img:test",
        "--worker-cpus", "1.5",
        "--worker-memory", "2g",
    ])

    assert result.exit_code == 0, result.output
    assert calls == [(output, WorkerLimits("img:test", 1.5, "2g"), 4, oracle)]
    assert result.output.splitlines() == [
        "case 1: completed twin=completed score=0 tiers=-",
        "case 2: mission_failed twin=timeout score=- tiers=-",
        "case 3: timeout twin=completed score=3 tiers=T1,T2",
        "2 of 3 cases scored",
    ]

    def failing(*args):
        raise ValueError("This campaign directory is managed by durable workers.")

    monkeypatch.setattr("envfuzz.cli.score_campaign", failing)
    bad = CliRunner().invoke(app, ["campaign-score", str(output)])
    assert bad.exit_code == 2
    assert "durable workers" in " ".join(bad.output.split())


def test_twin_baseline_widens_single_trial_thresholds_by_oracle_margins(tmp_path):
    from envfuzz.oracle_config import OracleConfig

    output, cases = _tiny_campaign(tmp_path, episodes_per_cell=1)
    twin = tmp_path / "twin"
    _write_bundle(twin, cases[0].scenario, EpisodeResult(status="completed", classification="behavior"),
                  pose_error=0.3)
    (twin / "map-metrics.json").write_text(json.dumps({"map_error": 0.6, "coverage": 0.9}), encoding="utf-8")

    default = campaign_score._twin_baseline(cases[0].scenario, twin, 9.0, OracleConfig())
    tight = campaign_score._twin_baseline(
        cases[0].scenario, twin, 9.0, OracleConfig(twin_position_margin_m=0, twin_map_error_margin=0),
    )

    assert default["thresholds"]["position_error_m"] == pytest.approx(0.4)
    assert default["thresholds"]["map_error"] == pytest.approx(0.7)
    assert tight["thresholds"]["position_error_m"] == pytest.approx(0.3)
    assert tight["thresholds"]["map_error"] == pytest.approx(0.6)


@pytest.mark.parametrize(("real_time_factor", "expected_tiers"), [(0.4, ["T1"]), (0.01, [])])
def test_mission_failure_scores_t1_only_when_twin_completed_and_not_suspect(
    tmp_path, monkeypatch, real_time_factor, expected_tiers,
):
    output, cases = _tiny_campaign(tmp_path, episodes_per_cell=1)
    bundle = output / "case-000001" / "attempt-000001"
    _write_bundle(bundle, cases[0].scenario, EpisodeResult(
        status="mission_failed", classification="behavior", sim_duration=10.0,
        real_time_factor=real_time_factor, reason="Nav2 reported action status 6",
    ))
    (bundle / "metrics.json").write_text(json.dumps({"path_length_m": 3.0}), encoding="utf-8")

    def fake_worker(scenario, bundle: Path, timeout, watchdog, limits, *, domain_id=None):
        result = EpisodeResult(status="completed", classification="behavior", sim_duration=9.0)
        _write_bundle(bundle, scenario, result)
        return result

    monkeypatch.setattr(campaign_score, "run_worker", fake_worker)

    rows = score_campaign(output, WorkerLimits(), workers=1, oracle_file=None)
    result = EpisodeResult.model_validate_json((bundle / "result.json").read_text(encoding="utf-8"))
    assert rows[0]["tiers_hit"] == expected_tiers
    assert [event.kind for event in result.events if event.tier == "T1"] == (
        ["mission_failure_vs_twin"] if expected_tiers else []
    )
