import json

import envfuzz.fuzzer as fuzzer_module
from envfuzz.fuzzer import candidates, fuzz
from envfuzz.results import EpisodeResult
from envfuzz.scenario import Pose, Scenario, ScenarioObject, Size


def test_seeded_candidates_repeat():
    left = [next(candidates(7)).canonical_json() for _ in range(1)]
    right = [next(candidates(7)).canonical_json() for _ in range(1)]
    assert left == right


def test_budget_counts_executions(tmp_path):
    results, rejected = fuzz(3, 5, lambda scenario: EpisodeResult(status="completed",
        classification="behavior"), tmp_path / "results.jsonl")
    assert len(results) == 3
    assert (tmp_path / "results.jsonl").read_text().count("\n") == 3
    assert rejected >= 0


def test_authored_unreachable_opt_out_is_recorded_on_fuzz_candidates():
    base = Scenario(challenge={"allow_unreachable": True, "require_reachable": True})

    candidate = next(candidates(4, base))

    assert candidate.challenge["allow_unreachable"] is True
    assert candidate.challenge["reachability_filter_bypassed"] is True


def test_fuzzer_logs_stable_preflight_rejection_and_runs_reachable_candidate(tmp_path, monkeypatch):
    blocked = Scenario(
        world={"min_x": -3.0, "max_x": 3.0, "min_y": -0.6, "max_y": 0.6},
        start=Pose(x=-2.0, y=0.0), goals=[Pose(x=2.0, y=0.0)],
        objects=[ScenarioObject(
            id="partition", shape="box", pose=Pose(x=0.0, y=0.0),
            size=Size(x=0.2, y=1.1, z=2.0),
        )],
    )
    reachable = Scenario(seed=5)
    monkeypatch.setattr(fuzzer_module, "candidates", lambda seed, base=None: iter([blocked, reachable]))
    executed = []

    results, rejected = fuzz(
        budget=1, seed=5,
        run=lambda scenario: executed.append(scenario) or EpisodeResult(
            status="completed", classification="behavior",
        ),
        output=tmp_path / "results.jsonl",
    )

    rejections = [json.loads(line) for line in (tmp_path / "results.rejections.jsonl").read_text().splitlines()]
    assert rejected == 1
    assert len(results) == 1 and executed == [reachable]
    assert rejections[0]["seed"] == blocked.seed
    assert rejections[0]["violations"] == [
        "goal 1: no collision-free route from start at 0.40 m clearance",
    ]
