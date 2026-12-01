"""Local web review GUI for campaign failure analysis."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import shutil
import subprocess
import threading
import uuid
import webbrowser

from pydantic import ValidationError

from .manual_review import (
    ManualReview,
    export_failure_candidates,
    load_manual_reviews,
    upsert_manual_review,
)
from .report import trajectory_svg
from .review_summary import campaign_summary


class ReplayJobs:
    STORE_NAME = "replay-jobs.json"

    def __init__(self, campaign: Path, backend: str, image: str | None = None,
                 video_image: str | None = None):
        self.campaign = campaign.resolve()
        self.backend = backend
        self.image = image
        self.video_image = video_image
        self.store = self.campaign / "manual-reviews" / self.STORE_NAME
        self.jobs: dict[str, dict] = self._load()
        self.processes: dict[str, subprocess.Popen] = {}
        self.container_names: dict[str, str] = {}
        self.lock = threading.Lock()
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="envfuzz-replay")

    def _load(self) -> dict[str, dict]:
        if not self.store.is_file():
            return {}
        try:
            data = json.loads(self.store.read_text(encoding="utf-8"))
            records = data.get("jobs", [])
            jobs = {str(job["id"]): job for job in records if isinstance(job, dict) and job.get("id")}
        except (OSError, ValueError, TypeError, KeyError):
            return {}
        changed = False
        for job in jobs.values():
            if job.get("state") in {"queued", "running"}:
                job["state"] = "interrupted"
                job["error"] = "Review server restarted while replay was active."
                changed = True
        if changed:
            self.jobs = jobs
            self._save()
        return jobs

    def _save(self) -> None:
        self.store.parent.mkdir(parents=True, exist_ok=True)
        temp = self.store.with_suffix(".json.tmp")
        temp.write_text(json.dumps({"schema_version": "1", "jobs": list(self.jobs.values())}, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, self.store)

    def create(self, case: int, attempt: int, bundle: str, repeats: int, video: bool) -> dict:
        job_id = uuid.uuid4().hex[:12]
        job = {
            "id": job_id,
            "case": case,
            "attempt": attempt,
            "bundle": bundle,
            "repeats": repeats,
            "video": video,
            "state": "queued",
            "results": [],
            "error": None,
        }
        with self.lock:
            self.jobs[job_id] = job
            self._save()
        self.executor.submit(self.run, job_id)
        return job.copy()

    def run(self, job_id: str) -> None:
        with self.lock:
            job = self.jobs[job_id]
            if job["state"] == "cancelled":
                return
            job["state"] = "running"
            self._save()

        source = (self.campaign / job["bundle"]).resolve()
        if not _within(self.campaign, source):
            self._finish(job_id, "failed", "Replay source is outside the campaign.")
            return

        for repeat in range(1, job["repeats"] + 1):
            with self.lock:
                if job["state"] == "cancelled":
                    return
            output = (
                self.campaign
                / "manual-reviews"
                / f"case-{job['case']:06d}"
                / f"{job_id}-repeat-{repeat:03d}"
            )
            bundle = output / "bundle"
            try:
                result = self._replay(source, bundle, job["video"], job_id)
            except (OSError, subprocess.SubprocessError) as error:
                with self.lock:
                    if job["state"] == "cancelled":
                        return
                self._finish(job_id, "failed", str(error))
                return
            with self.lock:
                if job["state"] == "cancelled":
                    return
                job["results"].append({
                    "repeat": repeat,
                    "bundle": bundle.relative_to(self.campaign).as_posix(),
                    "status": result,
                })
                self._save()
                if result == "launch_failed":
                    job["error"] = "Replay launch failed and produced no result bundle."
                    job["state"] = "failed"
                    self._save()
                    return
        self._finish(job_id, "completed", None)

    def _replay(self, source: Path, output: Path, video: bool, job_id: str) -> str:
        args = ["replay", str(source), "--output", str(output), "--replay-origin", str(source)]
        if video:
            args.append("--video")

        if self.backend == "docker" or video:
            docker = shutil.which("docker")
            if docker is None:
                raise OSError("Docker is required for isolated video replay.")
            mounted_source = "/workspace/envfuzz/review/" + source.relative_to(self.campaign).as_posix()
            mounted_output = "/workspace/envfuzz/review/manual-reviews"
            relative_output = str(output.relative_to(self.campaign)).removeprefix("manual-reviews/")
            container_output = mounted_output + "/" + relative_output
            container_name = f"envfuzz-replay-{job_id}"
            recorded_image = self._recorded_worker_image(source)
            if video:
                selected_image = self.video_image or self._video_image_for(recorded_image)
            else:
                selected_image = self.image or recorded_image or "envfuzz:jazzy"
            command = [
                docker, "run", "--rm", "--name", container_name,
                "-v", f"{self.campaign}:/workspace/envfuzz/review",
                selected_image,
                *args[:1],
                mounted_source,
                "--output",
                container_output,
                "--replay-origin",
                str(source),
            ]
            if video:
                command.append("--video")
        else:
            executable = shutil.which("envfuzz")
            if executable is None:
                raise OSError("envfuzz executable is unavailable.")
            command = [executable, *args]

        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        with self.lock:
            cancelled = self.jobs[job_id]["state"] == "cancelled"
            self.processes[job_id] = process
            if self.backend == "docker" or video:
                self.container_names[job_id] = container_name
        if cancelled:
            if self.backend == "docker" or video:
                subprocess.run(["docker", "kill", container_name], capture_output=True, timeout=5, check=False)
            process.terminate()
        config = json.loads((source / "run.json").read_text(encoding="utf-8"))
        try:
            stdout, stderr = process.communicate(timeout=float(config.get("watchdog", 300)) + 30)
        except subprocess.TimeoutExpired:
            if self.backend == "docker" or video:
                subprocess.run(["docker", "kill", container_name], capture_output=True, timeout=5, check=False)
            process.kill()
            stdout, stderr = process.communicate()
            raise TimeoutError("Replay exceeded its wall-clock watchdog and was stopped.")
        with self.lock:
            self.processes.pop(job_id, None)
            self.container_names.pop(job_id, None)
        completed = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
        if completed.returncode not in (0, 2):
            raise OSError(completed.stderr.strip() or completed.stdout.strip() or "Replay launch failed.")

        result_path = output / "result.json"
        if not result_path.is_file():
            return "launch_failed"
        result = json.loads(result_path.read_text(encoding="utf-8"))
        return result.get("status", "unknown")

    def _recorded_worker_image(self, source: Path) -> str | None:
        """Return the image used for the original attempt, when its manifest exists."""
        worker = source.parent / "worker.json"
        try:
            image = json.loads(worker.read_text(encoding="utf-8")).get("image")
        except (OSError, ValueError, TypeError):
            return None
        return image if isinstance(image, str) and image else None

    @staticmethod
    def _video_image_for(image: str | None) -> str:
        if image:
            repository, separator, tag = image.rpartition(":")
            if separator and "/" not in tag:
                return f"{repository}:{tag}-video"
            return f"{image}-video"
        return "envfuzz:jazzy-video"

    def cancel(self, job_id: str) -> dict:
        with self.lock:
            job = self.jobs[job_id]
            if job["state"] in {"queued", "running"}:
                job["state"] = "cancelled"
                job["error"] = "Cancelled by reviewer."
                self._save()
            process = self.processes.get(job_id)
            container_name = self.container_names.get(job_id)
        if process is not None:
            if container_name and shutil.which("docker"):
                subprocess.run(["docker", "kill", container_name], capture_output=True, timeout=5, check=False)
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        if container_name and process is None and shutil.which("docker"):
            subprocess.run(["docker", "kill", container_name], capture_output=True, timeout=5, check=False)
        return job.copy()

    def get(self, job_id: str) -> dict:
        with self.lock:
            job = self.jobs[job_id]
            return json.loads(json.dumps(job))

    def all(self, case: int | None = None, attempt: int | None = None) -> list[dict]:
        with self.lock:
            return [
                json.loads(json.dumps(job)) for job in self.jobs.values()
                if (case is None or job.get("case") == case)
                and (attempt is None or job.get("attempt") == attempt)
            ]

    def _finish(self, job_id: str, state: str, error: str | None) -> None:
        with self.lock:
            job = self.jobs[job_id]
            if job["state"] != "cancelled":
                job["state"] = state
                job["error"] = error
                self._save()


def _within(root: Path, target: Path) -> bool:
    try:
        target.relative_to(root)
        return True
    except ValueError:
        return False


def candidate_report(campaign: Path) -> dict:
    campaign = campaign.resolve()
    export_failure_candidates(
        campaign,
        campaign / "review-candidates.json",
        campaign / "review-candidates.csv",
    )
    return json.loads((campaign / "review-candidates.json").read_text(encoding="utf-8"))


def candidate_detail(campaign: Path, case: int, attempt: int) -> dict:
    report = candidate_report(campaign)
    candidate = next(
        (row for row in report["candidates"] if row["case"] == case and row["attempt"] == attempt),
        None,
    )
    if candidate is None:
        raise KeyError("Candidate not found")

    bundle = (campaign / candidate["bundle"]).resolve()
    if not _within(campaign, bundle):
        raise ValueError("Bundle is outside the campaign")

    def read_json(name: str) -> dict | list | None:
        path = bundle / name
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    review = load_manual_reviews(campaign).get(case, {}).get(attempt)
    result = read_json("result.json")
    metrics = read_json("metrics.json")
    scenario = read_json("scenario.json")
    telemetry = []
    telemetry_path = bundle / "telemetry.jsonl"
    if telemetry_path.is_file():
        telemetry = [
            json.loads(line)
            for line in telemetry_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    video_metadata_path = bundle / "video.json"
    video_metadata = json.loads(video_metadata_path.read_text(encoding="utf-8")) if video_metadata_path.is_file() else None
    return {
        "candidate": candidate,
        "review": review.model_dump() if review else None,
        "result": result,
        "metrics": metrics,
        "scenario": scenario,
        "telemetry": telemetry,
        "video": video_metadata,
        "artifacts": {
            "diagnostics": (bundle / "diagnostics.html").is_file(),
            "trajectory": (bundle / "trajectory.svg").is_file(),
            "logs": (bundle / "logs.txt").is_file(),
            "map_alignment": (bundle / "map-alignment.json").is_file(),
            "video": (bundle / "episode.mp4").is_file(),
            "video_metadata": video_metadata_path.is_file(),
        },
    }


def serve_review(
    campaign: Path,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
    backend: str = "local",
    image: str | None = None,
    video_image: str | None = None,
) -> None:
    root = campaign.resolve()
    campaigns = discover_campaigns(root)
    handler = create_handler(
        root, backend=backend, image=image, video_image=video_image,
        campaigns=campaigns,
    )
    server = ThreadingHTTPServer((host, port), handler)
    url = f"http://{host}:{port}/"
    print(f"EnvFuzz review GUI: {url}", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        for jobs in handler.replay_jobs.values():
            jobs.executor.shutdown(wait=False)


def discover_campaigns(root: Path) -> list[Path]:
    """Return a campaign root itself or its immediate indexed child campaigns."""
    root = root.resolve()
    if (root / "results.sqlite3").is_file():
        return [root]
    if not root.is_dir():
        return []
    campaigns = []
    for child in root.iterdir():
        if not child.is_dir():
            continue
        resolved = child.resolve()
        if resolved.parent == root and (resolved / "results.sqlite3").is_file():
            campaigns.append(resolved)
    return sorted(campaigns, key=lambda path: path.name.casefold())


def create_handler(
    campaign: Path,
    jobs: ReplayJobs | None = None,
    *,
    backend: str = "local",
    image: str | None = None,
    video_image: str | None = None,
    campaigns: list[Path] | None = None,
):
    root = campaign.resolve()
    campaign_paths = campaigns if campaigns is not None else discover_campaigns(root)
    # Keep direct handler callers backwards compatible, including fixtures without an index.
    if not campaign_paths and jobs is not None:
        campaign_paths = [jobs.campaign]
    campaign_by_id = {path.name: path.resolve() for path in campaign_paths}
    if jobs is not None:
        replay_jobs = {jobs.campaign.name: jobs}
    else:
        replay_jobs = {}

    def manager(campaign_root: Path) -> ReplayJobs:
        key = campaign_root.name
        if key not in replay_jobs:
            replay_jobs[key] = ReplayJobs(campaign_root, backend, image, video_image)
        return replay_jobs[key]

    class ReviewHandler(BaseHTTPRequestHandler):
        def selected_campaign(self, identifier: str | None) -> Path | None:
            if identifier is None and len(campaign_by_id) == 1:
                return next(iter(campaign_by_id.values()))
            return campaign_by_id.get(identifier or "")

        def log_message(self, format: str, *args) -> None:
            return

        def _json(self, status: int, payload: object) -> None:
            data = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _html(self, status: int, page: str) -> None:
            data = page.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            from urllib.parse import parse_qs, urlparse

            parsed = urlparse(self.path)
            if parsed.path == "/":
                self._html(200, review_page())
            elif parsed.path == "/api/campaigns":
                self._json(200, {"campaigns": [
                    {"id": name, "name": name} for name in campaign_by_id
                ]})
            elif parsed.path == "/api/candidates":
                try:
                    query = parse_qs(parsed.query)
                    selected = self.selected_campaign(query.get("campaign", [None])[0])
                    if selected is None:
                        self._json(400, {"error": "Select a campaign"})
                        return
                    report = candidate_report(selected)
                    candidates = report["candidates"]
                    filters = {
                        "layout": query.get("layout", [None])[0],
                        "strategy": query.get("strategy", [None])[0],
                        "status": query.get("status", [None])[0],
                        "review_status": query.get("review_status", [None])[0],
                        "failure_category": query.get("failure_category", [None])[0],
                        "confidence": query.get("confidence", [None])[0],
                        "reproducibility": query.get("reproducibility", [None])[0],
                    }
                    candidates = [
                        row for row in candidates
                        if all(value is None or row[key] == value for key, value in filters.items())
                    ]
                    self._json(200, {"campaign": selected.name, "candidates": candidates})
                except (OSError, ValueError, KeyError) as error:
                    self._json(500, {"error": str(error)})
            elif parsed.path == "/api/summary":
                try:
                    selected = self.selected_campaign(parse_qs(parsed.query).get("campaign", [None])[0])
                    if selected is None:
                        self._json(400, {"error": "Select a campaign"})
                        return
                    self._json(200, campaign_summary(candidate_report(selected)["candidates"]))
                except (OSError, ValueError, KeyError) as error:
                    self._json(500, {"error": str(error)})
            elif parsed.path.startswith("/api/cases/") and parsed.path.endswith("/plot.svg"):
                pieces = parsed.path.strip("/").split("/")
                try:
                    selected = self.selected_campaign(parse_qs(parsed.query).get("campaign", [None])[0])
                    if selected is None or len(pieces) != 6:
                        self._json(400, {"error": "Select a campaign and case"})
                        return
                    candidate = candidate_detail(selected, int(pieces[2]), int(pieces[4]))["candidate"]
                    data = trajectory_svg((selected / candidate["bundle"]).resolve()).encode("utf-8")
                except (OSError, ValueError, KeyError) as error:
                    self._json(404, {"error": str(error)})
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/svg+xml")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
            elif parsed.path.startswith("/api/cases/"):
                pieces = parsed.path.strip("/").split("/")
                if len(pieces) == 5:
                    try:
                        query = parse_qs(parsed.query)
                        selected = self.selected_campaign(query.get("campaign", [None])[0])
                        if selected is None:
                            self._json(400, {"error": "Select a campaign"})
                            return
                        case = int(pieces[2])
                        attempt = int(pieces[4])
                        self._json(200, candidate_detail(selected, case, attempt))
                    except (ValueError, KeyError) as error:
                        self._json(404, {"error": str(error)})
                else:
                    self._json(404, {"error": "Case not found"})
            elif parsed.path == "/api/jobs":
                query = parse_qs(parsed.query)
                try:
                    selected = self.selected_campaign(query.get("campaign", [None])[0])
                    if selected is None:
                        self._json(400, {"error": "Select a campaign"})
                        return
                    case = int(query["case"][0]) if query.get("case") else None
                    attempt = int(query["attempt"][0]) if query.get("attempt") else None
                    self._json(200, {"jobs": manager(selected).all(case, attempt)})
                except ValueError as error:
                    self._json(400, {"error": str(error)})
            elif parsed.path.startswith("/api/jobs/"):
                job_id = parsed.path.rsplit("/", 1)[-1]
                try:
                    query = parse_qs(parsed.query)
                    selected = self.selected_campaign(query.get("campaign", [None])[0])
                    if selected is None:
                        self._json(400, {"error": "Select a campaign"})
                        return
                    self._json(200, manager(selected).get(job_id))
                except KeyError:
                    self._json(404, {"error": "Job not found"})
            elif parsed.path == "/artifact":
                query = parse_qs(parsed.query)
                selected = self.selected_campaign(query.get("campaign", [None])[0])
                if selected is None:
                    self._json(400, {"error": "Select a campaign"})
                    return
                relative = query.get("path", [None])[0]
                if not relative:
                    self._json(400, {"error": "path is required"})
                    return
                target = (selected / relative).resolve()
                if not _within(selected, target) or not target.is_file():
                    self._json(404, {"error": "Artifact not found"})
                    return
                content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
                data = target.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self._json(404, {"error": "Not found"})

        def do_POST(self) -> None:
            from urllib.parse import urlparse

            parsed = urlparse(self.path)
            length = int(self.headers.get("Content-Length", "0"))
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
            except json.JSONDecodeError:
                self._json(400, {"error": "Invalid JSON"})
                return

            if parsed.path.startswith("/api/cases/") and parsed.path.endswith("/review"):
                pieces = parsed.path.strip("/").split("/")
                if len(pieces) != 6:
                    self._json(400, {"error": "Invalid review path"})
                    return
                try:
                    selected = self.selected_campaign(str(body.get("campaign")) if body.get("campaign") is not None else None)
                    if selected is None:
                        self._json(400, {"error": "Select a campaign"})
                        return
                    case = int(pieces[2])
                    attempt = int(pieces[4])
                    candidate = candidate_detail(selected, case, attempt)["candidate"]
                    review = ManualReview(
                        campaign=selected.name,
                        case=case,
                        attempt=attempt,
                        bundle=candidate["bundle"],
                        observed_status=candidate["status"],
                        observed_classification=candidate["classification"],
                        review_status=body.get("review_status", "reviewing"),
                        failure_category=body.get("failure_category", "unknown"),
                        root_cause_category=body.get("root_cause_category", "unknown"),
                        confidence=body.get("confidence") or None,
                        reproducibility=body.get("reproducibility", "unknown"),
                        evidence_summary=body.get("evidence_summary", ""),
                        presentation_candidate=bool(body.get("presentation_candidate", False)),
                        video=body.get("video") or None,
                    )
                    upsert_manual_review(selected, review)
                    self._json(200, {"review": review.model_dump()})
                except (ValidationError, ValueError, KeyError) as error:
                    self._json(400, {"error": str(error)})
            elif parsed.path == "/api/replays":
                try:
                    selected = self.selected_campaign(str(body.get("campaign")) if body.get("campaign") is not None else None)
                    if selected is None:
                        self._json(400, {"error": "Select a campaign"})
                        return
                    case = int(body["case"])
                    attempt = int(body["attempt"])
                    bundle = str(body["bundle"])
                    repeats = int(body.get("repeats", 1))
                    video = bool(body.get("video", False))
                    if repeats < 1 or repeats > 3:
                        raise ValueError("replays must be between 1 and 3")
                    job = manager(selected).create(case, attempt, bundle, repeats, video)
                    self._json(202, {"job": job})
                except (KeyError, ValueError) as error:
                    self._json(400, {"error": str(error)})
            elif parsed.path.startswith("/api/jobs/") and parsed.path.endswith("/cancel"):
                job_id = parsed.path.split("/")[-2]
                try:
                    selected = self.selected_campaign(str(body.get("campaign")) if body.get("campaign") is not None else None)
                    if selected is None:
                        self._json(400, {"error": "Select a campaign"})
                        return
                    self._json(200, {"job": manager(selected).cancel(job_id)})
                except KeyError:
                    self._json(404, {"error": "Job not found"})
            else:
                self._json(404, {"error": "Not found"})

    ReviewHandler.replay_jobs = replay_jobs
    return ReviewHandler


def review_page() -> str:
    return """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<title>EnvFuzz failure review</title>
<style>
body{font-family:system-ui,sans-serif;margin:0;color:#101828;background:#f8fafc}
header{padding:16px 24px;background:#101828;color:white}
main{display:grid;grid-template-columns:minmax(280px,420px) 1fr;height:calc(100vh - 62px)}
#queue{overflow:auto;padding:16px;border-right:1px solid #d0d5dd}
#detail{overflow:auto;padding:24px;background:white}
select,input,textarea,button{font:inherit;margin:4px 4px 4px 0;padding:8px}
.candidate{border:1px solid #d0d5dd;border-radius:8px;padding:12px;margin:8px 0;background:white;cursor:pointer}
.candidate:hover{border-color:#175cd3}
.candidate.selected{border:2px solid #175cd3}
.status{display:inline-block;padding:2px 8px;border-radius:999px;background:#fef0c7;color:#93370d}
.suspect{display:inline-block;padding:2px 8px;border-radius:999px;background:#fee4e2;color:#b42318;font-size:12px;font-weight:600}
.reason{font-size:12px;color:#475467;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:4px}
#summary{border:1px solid #d0d5dd;border-radius:8px;padding:10px;margin-bottom:10px;background:white;font-size:13px}
#summary:empty{display:none}
.summary-stats{display:flex;flex-wrap:wrap;gap:4px 12px;margin-bottom:4px}
.summary-tables{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:6px}
#summary table{width:100%;border-collapse:collapse;font-size:12px}
#summary th,#summary td{text-align:left;padding:2px 4px;border-bottom:1px solid #eaecf0}
.trajectory-plot{max-width:100%;height:auto;display:block;border:1px solid #d0d5dd;border-radius:8px;margin:12px 0}
details{margin:8px 0}
summary{cursor:pointer;font-weight:600;padding:4px 0}
.inline-status{display:inline-block;margin:4px 0;font-size:13px;color:#067647}
.inline-status.error{color:#b42318}
.cancel-job{padding:2px 8px;margin-left:8px;font-size:12px}
.job{border:1px solid #eaecf0;border-radius:6px;padding:8px;margin:6px 0}
pre{max-height:280px;overflow:auto;background:#f2f4f7;padding:12px}
label{display:block;margin-top:8px}
</style>
<header><strong>EnvFuzz campaign review</strong> <select id="campaign"><option value="">Select a campaign</option></select></header>
<main>
<section id="queue">
<div id="summary"></div>
<div>
<select id="layout"><option value="">All layouts</option><option>apartment</option><option>corridor</option><option>open_room</option></select>
<select id="strategy"><option value="">All strategies</option><option>uniform</option><option>stratified</option><option>coverage</option></select>
<select id="status"><option value="">All outcomes</option><option>completed</option><option>timeout</option><option>mission_failed</option></select>
<select id="sort_by"><option value="case">Sort: case</option><option value="sim_duration">Simulation duration</option></select>
<select id="sort_order"><option value="asc">Ascending</option><option value="desc">Descending</option></select>
<select id="review_status"><option value="">All review states</option><option>unreviewed</option><option>reviewing</option><option>confirmed</option><option>rejected</option></select>
<select id="failure_category"><option value="">All categories</option><option>unknown</option><option>planning</option><option>localization</option><option>perception</option><option>control</option><option>recovery</option><option>infrastructure</option><option>oracle</option><option>scenario</option></select>
<select id="confidence"><option value="">All confidence</option><option>low</option><option>medium</option><option>high</option></select>
<select id="reproducibility"><option value="">Any reproducibility</option><option>unknown</option><option>reproducible</option><option>not_reproducible</option></select>
<select id="suspect_filter"><option value="">All runs</option><option value="only">Suspect only</option><option value="hide">Hide suspect</option></select>
</div>
<div id="candidates">Loading...</div>
</section>
<section id="detail"><h2>Select a candidate</h2></section>
</main>
<script>
const escapeHtml=(s)=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let activeCase=null,activeAttempt=null,activeStatus=null,queueRequest=0,detailRequest=0,summaryRequest=0;
const campaignId=()=>document.getElementById("campaign").value;
const campaignQuery=()=>`campaign=${encodeURIComponent(campaignId())}`;
const FORM_FIELDS=["review_status","failure_category","root_cause_category","confidence","reproducibility","evidence_summary"];
const setStatus=(el,text,isError)=>{
 if(!el)return;
 el.textContent=text||"";
 el.className=isError?"inline-status error":"inline-status";
};
async function loadCampaigns(){
 const select=document.getElementById("campaign");
 try{
  const response=await fetch("/api/campaigns"), data=await response.json();
  const campaigns=Array.isArray(data.campaigns)?data.campaigns:[];
  select.innerHTML='<option value="">Select a campaign</option>'+campaigns.map(c=>`<option value="${escapeHtml(c.id)}">${escapeHtml(c.name)}</option>`).join("");
  if(campaigns.length===1) select.value=campaigns[0].id;
  if(campaigns.length===0) document.getElementById("candidates").textContent="No campaigns found. Choose a directory containing campaign folders with results.sqlite3.";
  else if(campaigns.length>1) document.getElementById("candidates").textContent="Select a campaign to load its review queue.";
  if(select.value){loadSummary();loadCandidates();}
 }catch(error){document.getElementById("candidates").textContent=`Could not load campaigns: ${escapeHtml(error.message||String(error))}`;}
}
async function loadSummary(){
 const request=++summaryRequest, selectedCampaign=campaignId(), el=document.getElementById("summary");
 if(!selectedCampaign){el.innerHTML="";return;}
 try{
  const response=await fetch(`/api/summary?${campaignQuery()}`);
  const s=await response.json().catch(()=>({}));
  if(request!==summaryRequest||selectedCampaign!==campaignId())return;
  if(!response.ok){el.innerHTML=`<small>${escapeHtml(s.error||`Summary unavailable (${response.status})`)}</small>`;return;}
  const total=Number(s.total)||0, suspect=Number(s.suspect)||0, presentation=Number(s.presentation_candidates)||0;
  const rev=s.review&&typeof s.review==="object"?s.review:{};
  const reviewed=(Number(rev.confirmed)||0)+(Number(rev.rejected)||0);
  const statuses=Object.entries(s.by_status||{}).sort(([a],[b])=>a.localeCompare(b)).map(([k,v])=>`${escapeHtml(k)}: ${escapeHtml(v)}`).join(", ");
  const tiers=Object.entries(s.by_tier||{}).filter(([,v])=>Number(v)>0).sort(([a],[b])=>a.localeCompare(b)).map(([k,v])=>`${escapeHtml(k)}: ${escapeHtml(v)}`).join(", ");
  const table=(title,obj)=>{
   const rows=Object.entries(obj||{}).sort(([a],[b])=>a.localeCompare(b));
   if(!rows.length)return "";
   return `<table><thead><tr><th>${escapeHtml(title)}</th><th>Failed / Total</th></tr></thead><tbody>${rows.map(([k,v])=>`<tr><td>${escapeHtml(k)}</td><td>${escapeHtml(v?.failed??0)} / ${escapeHtml(v?.total??0)}</td></tr>`).join("")}</tbody></table>`;
  };
  const layoutTable=table("Layout",s.by_layout), strategyTable=table("Strategy",s.by_strategy);
  el.innerHTML=`<div class="summary-stats"><strong>Total: ${escapeHtml(total)}</strong><span>Reviewed: ${escapeHtml(reviewed)} / ${escapeHtml(total)}</span><span>Suspect: ${escapeHtml(suspect)}</span><span>Presentation: ${escapeHtml(presentation)}</span></div>`
   +`<div><small>Statuses: ${statuses||"none"}</small></div>`
   +(tiers?`<div><small>Tiers: ${tiers}</small></div>`:"")
   +(layoutTable||strategyTable?`<div class="summary-tables">${layoutTable}${strategyTable}</div>`:"");
 }catch(error){
  if(request===summaryRequest&&selectedCampaign===campaignId()) el.innerHTML=`<small>Could not load summary: ${escapeHtml(error.message||String(error))}</small>`;
 }
}
async function loadCandidates(){
 const request=++queueRequest, selectedCampaign=campaignId();
 const element=document.getElementById("candidates");
 if(!selectedCampaign){activeCase=null;activeAttempt=null;activeStatus=null;document.getElementById("detail").innerHTML="<h2>Select a campaign</h2>";element.textContent="Select a campaign to load its review queue.";return;}
 element.innerHTML="Loading...";
 const filters=["layout","strategy","status","review_status","failure_category","confidence","reproducibility"].map(id=>{const v=document.getElementById(id).value;return v?`${id}=${encodeURIComponent(v)}`:""});
 try{
  const response=await fetch("/api/candidates?"+[campaignQuery(),...filters.filter(Boolean)].join("&"));
  if(!response.ok) throw new Error(`Candidate request failed (${response.status})`);
  const data=await response.json();
  if(request!==queueRequest||selectedCampaign!==campaignId()) return;
  const allCandidates=Array.isArray(data.candidates)?data.candidates:[];
  const sort=document.getElementById("sort_by"), previous=sort.value;
  const metricKeys=[...new Set(allCandidates.flatMap(c=>Object.entries(c.metrics||{}).filter(([,v])=>typeof v==="number"&&Number.isFinite(v)).map(([k])=>k)))].sort();
  sort.innerHTML='<option value="case">Sort: case</option><option value="sim_duration">Simulation duration</option>'+metricKeys.map(k=>`<option value="metric:${escapeHtml(k)}">Metric: ${escapeHtml(k)}</option>`).join("");
  if([...sort.options].some(o=>o.value===previous)) sort.value=previous;
  const suspectFilter=document.getElementById("suspect_filter").value;
  let candidates=allCandidates.filter(c=>{
   const suspect=Array.isArray(c.suspect_reasons)&&c.suspect_reasons.length>0;
   return suspectFilter==="only"?suspect:suspectFilter==="hide"?!suspect:true;
  });
  const sortValue=c=>sort.value==="sim_duration"?c.sim_duration:sort.value.startsWith("metric:")?(c.metrics||{})[sort.value.slice(7)]:c.case;
  const direction=document.getElementById("sort_order").value==="desc"?-1:1;
  candidates.sort((a,b)=>{const x=sortValue(a),y=sortValue(b);if(x==null&&y==null)return a.case-b.case;if(x==null)return 1;if(y==null)return -1;return (x-y)*direction||a.case-b.case||a.attempt-b.attempt});
  element.innerHTML=candidates.map(c=>{
   const tiers=Array.isArray(c.tiers_hit)?c.tiers_hit:[];
   const suspect=Array.isArray(c.suspect_reasons)?c.suspect_reasons:[];
   const scoreParts=[];
   if(c.score!=null) scoreParts.push(`Score: ${escapeHtml(c.score)}`);
   if(tiers.length) scoreParts.push(`Tiers: ${tiers.map(escapeHtml).join(", ")}`);
   const selected=c.case===activeCase&&c.attempt===activeAttempt?" selected":"";
   const simText=c.sim_duration==null||!Number.isFinite(Number(c.sim_duration))?"unknown":`${escapeHtml(Number(c.sim_duration).toFixed(2))} s`;
   return `<div class="candidate${selected}" data-case="${escapeHtml(c.case)}" data-attempt="${escapeHtml(c.attempt)}">
   <strong>Case ${escapeHtml(c.case)}, attempt ${escapeHtml(c.attempt)}</strong>${suspect.length?` <span class="suspect" title="${escapeHtml(suspect.join(", "))}">suspect</span>`:""}<br>
   <span class="status">${escapeHtml(c.status)}</span> ${escapeHtml(c.layout)} / ${escapeHtml(c.strategy)}<br>
   <small>Simulation: ${simText}${scoreParts.length?" · "+scoreParts.join(" · "):""}</small>
   ${c.reason?`<div class="reason" title="${escapeHtml(c.reason)}">${escapeHtml(c.reason)}</div>`:""}
   </div>`;
  }).join("")||"No matching candidates";
  document.querySelectorAll(".candidate").forEach(el=>el.onclick=()=>openCandidate(+el.dataset.case,+el.dataset.attempt));
 }catch(error){
  element.innerHTML=`<div>Could not load candidates: ${escapeHtml(error.message||String(error))}</div>`;
 }
}
async function openCandidate(caseId,attempt){
 const request=++detailRequest, selectedCampaign=campaignId();
 document.querySelectorAll(".candidate").forEach(el=>el.classList.toggle("selected",+el.dataset.case===caseId&&+el.dataset.attempt===attempt));
 try{
  const response=await fetch(`/api/cases/${encodeURIComponent(caseId)}/attempts/${encodeURIComponent(attempt)}?${campaignQuery()}`);
  const d=await response.json().catch(()=>({}));
  if(request!==detailRequest||selectedCampaign!==campaignId()) return;
  if(!response.ok||d.error){document.getElementById("detail").textContent=d.error||`Could not load case (${response.status})`;return;}
  const c=d.candidate||{}, r=d.review||{}, artifacts=d.artifacts||{};
  activeCase=caseId;activeAttempt=attempt;activeStatus=c.status??null;
  const suspect=Array.isArray(c.suspect_reasons)?c.suspect_reasons:[];
  const artifact=(name,label)=>artifacts[name]?`<a href="/artifact?${campaignQuery()}&path=${encodeURIComponent((c.bundle||"")+"/"+(name==="diagnostics"?"diagnostics.html":name==="trajectory"?"trajectory.svg":name==="logs"?"logs.txt":"video.json"))}" target="_blank">${escapeHtml(label)}</a>`:"";
  const videoArtifact=artifacts.video?`<p><video controls style="max-width:100%"><source src="/artifact?${campaignQuery()}&path=${encodeURIComponent((c.bundle||"")+"/episode.mp4")}" type="video/mp4"></video></p>`:"";
  const videoStatus=d.video?`<p>Video: ${escapeHtml(d.video.status)}${d.video.reason?" — "+escapeHtml(d.video.reason):""} ${artifact("video_metadata","metadata")}</p>`:`<p>Video: not recorded</p>`;
  document.getElementById("detail").innerHTML=`<h2>Case ${escapeHtml(c.case)}, attempt ${escapeHtml(c.attempt)}</h2>
  <p><span class="status">${escapeHtml(c.status)}</span> ${escapeHtml(c.layout)} / ${escapeHtml(c.strategy)}${suspect.length?` <span class="suspect">suspect</span> <small>${suspect.map(escapeHtml).join(", ")}</small>`:""}</p>
  <img id="trajectory-plot" class="trajectory-plot" alt="Navigation trajectory">
  <p>${artifact("diagnostics","Diagnostics")} ${artifact("trajectory","Trajectory")} ${artifact("logs","Logs")}</p>
  ${videoArtifact}
  ${videoStatus}
  <details><summary>Result</summary><pre>${escapeHtml(JSON.stringify(d.result,null,2))}</pre></details>
  <details><summary>Metrics</summary><pre>${escapeHtml(JSON.stringify(d.metrics,null,2))}</pre></details>
  <details><summary>Scenario</summary><pre>${escapeHtml(JSON.stringify(d.scenario,null,2))}</pre></details>
  <h3>Replay</h3>
  <label>Repeats <input id="repeats" type="number" min="1" max="3" value="1"></label>
  <label><input id="video" type="checkbox"> Request video</label>
  <button id="start-replay-button" data-case="${escapeHtml(c.case)}" data-attempt="${escapeHtml(c.attempt)}" data-bundle="${escapeHtml(c.bundle)}">Replay</button>
  <div id="replay-status" class="inline-status" role="status"></div>
  <div id="jobs"></div>
  <h3>Manual review</h3>
  <form id="review">
  <label>Review status <select id="form_review_status"><option>reviewing</option><option>confirmed</option><option>rejected</option><option>unreviewed</option></select></label>
  <label>Failure category <select id="form_failure_category"><option>unknown</option><option>planning</option><option>localization</option><option>perception</option><option>control</option><option>recovery</option><option>infrastructure</option><option>oracle</option><option>scenario</option></select></label>
  <label>Root cause <select id="form_root_cause_category"><option>unknown</option><option>blocked_route</option><option>localization_drift</option><option>sensor_degradation</option><option>stale_map</option><option>stuck_recovery</option><option>startup_stall</option><option>resource_contention</option><option>incorrect_result_classification</option></select></label>
  <label>Confidence <select id="form_confidence"><option value="">-</option><option>low</option><option>medium</option><option>high</option></select></label>
  <label>Reproducibility <select id="form_reproducibility"><option>unknown</option><option>reproducible</option><option>not_reproducible</option></select></label>
  <label>Evidence summary<textarea id="form_evidence_summary" rows="4"></textarea></label>
  <label><input id="form_presentation_candidate" type="checkbox"> Presentation candidate</label>
  <div><button type="submit">Save review</button> <span id="review-status" class="inline-status" role="status"></span></div>
  </form>`;
  const plot=document.getElementById("trajectory-plot");
  if(plot){
   plot.onerror=()=>{const msg=document.createElement("p");msg.textContent="No trajectory recorded";if(plot.parentNode)plot.parentNode.replaceChild(msg,plot);};
   plot.src=`/api/cases/${encodeURIComponent(c.case)}/attempts/${encodeURIComponent(c.attempt)}/plot.svg?${campaignQuery()}`;
  }
  for(const id of FORM_FIELDS){const el=document.getElementById("form_"+id);el.value=r[id]??el.value;}
  document.getElementById("form_presentation_candidate").checked=!!r.presentation_candidate;
  document.getElementById("review").onsubmit=(event)=>saveReview(event,Number(c.case),Number(c.attempt));
  const replayButton=document.getElementById("start-replay-button");
  replayButton.onclick=()=>startReplay(
    Number(replayButton.dataset.case),
    Number(replayButton.dataset.attempt),
    replayButton.dataset.bundle
  );
  refreshJobs();
 }catch(error){
  if(request===detailRequest&&selectedCampaign===campaignId()) document.getElementById("detail").textContent=error.message||"Could not load case";
 }
}
async function saveReview(event,caseId,attempt){
 event.preventDefault();
 const status=document.getElementById("review-status");
 setStatus(status,"Saving...",false);
 const body={campaign:campaignId()};
 for(const id of FORM_FIELDS) body[id]=document.getElementById("form_"+id).value;
 body.presentation_candidate=document.getElementById("form_presentation_candidate").checked;
 try{
  const response=await fetch(`/api/cases/${encodeURIComponent(caseId)}/attempts/${encodeURIComponent(attempt)}/review`,{method:"POST",headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data=await response.json().catch(()=>({}));
  if(!response.ok||data.error){setStatus(status,data.error||`Could not save review (${response.status})`,true);return;}
  setStatus(status,"Review saved",false);
  loadSummary();
  loadCandidates();
 }catch(error){
  setStatus(status,error.message||"Could not save review",true);
 }
}
async function startReplay(caseId,attempt,bundle){
 const status=document.getElementById("replay-status");
 setStatus(status,"Starting replay...",false);
 const body={campaign:campaignId(),case:caseId,attempt,bundle,repeats:+document.getElementById("repeats").value,video:document.getElementById("video").checked};
 try{
  const response=await fetch("/api/replays",{method:"POST",headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data=await response.json().catch(()=>({}));
  if(!response.ok){
   setStatus(status,data.error||"Replay could not be started",true);
   return;
  }
  const job=data.job||{};
  setStatus(status,`Replay ${job.id||""} ${job.state||"started"}`.trim(),false);
  await refreshJobs();
 }catch(error){
  setStatus(status,error.message||"Replay could not be started",true);
 }
}
async function cancelJob(jobId,button){
 const status=document.getElementById("replay-status");
 if(button) button.disabled=true;
 setStatus(status,`Cancelling replay ${jobId}...`,false);
 try{
  const response=await fetch(`/api/jobs/${encodeURIComponent(jobId)}/cancel`,{method:"POST",headers:{'Content-Type':'application/json'},body:JSON.stringify({campaign:campaignId()})});
  const data=await response.json().catch(()=>({}));
  if(!response.ok){
   setStatus(status,data.error||`Could not cancel replay (${response.status})`,true);
   if(button) button.disabled=false;
   return;
  }
  const job=data.job||{};
  setStatus(status,`Replay ${job.id||jobId} ${job.state||"cancelled"}`,false);
  await refreshJobs();
 }catch(error){
  setStatus(status,error.message||"Could not cancel replay",true);
  if(button) button.disabled=false;
 }
}
async function refreshJobs(){
 const el=document.getElementById("jobs");if(!el)return;
 if(activeCase===null||activeAttempt===null)return;
 const selectedCampaign=campaignId(), caseId=activeCase, attempt=activeAttempt, originalStatus=activeStatus;
 try{
  const response=await fetch(`/api/jobs?${campaignQuery()}&case=${caseId}&attempt=${attempt}`);
  const data=await response.json().catch(()=>({}));
  if(selectedCampaign!==campaignId()||caseId!==activeCase||attempt!==activeAttempt)return;
  if(!response.ok) throw new Error(data.error||`Could not load replay jobs (${response.status})`);
  const jobs=Array.isArray(data.jobs)?data.jobs:[];
  el.innerHTML=jobs.map(j=>{
   const canCancel=j.state==="queued"||j.state==="running";
   const cancelBtn=canCancel?`<button type="button" class="cancel-job" data-job-id="${escapeHtml(j.id)}">Cancel</button>`:"";
   const results=(Array.isArray(j.results)?j.results:[]).map(x=>{
    const match=originalStatus==null?"":(x.status===originalStatus?" (matches original)":` (differs from original: ${escapeHtml(originalStatus)})`);
    return `${escapeHtml(x.repeat)}: ${escapeHtml(x.status)}${match} <a href="/artifact?${campaignQuery()}&path=${encodeURIComponent(x.bundle+"/result.json")}" target="_blank">result</a>${j.video?` <a href="/artifact?${campaignQuery()}&path=${encodeURIComponent(x.bundle+"/video.json")}" target="_blank">video status</a> <a href="/artifact?${campaignQuery()}&path=${encodeURIComponent(x.bundle+"/episode.mp4")}" target="_blank">video</a>`:""}`;
   }).join("<br>");
   return `<div class="job"><b>Replay ${escapeHtml(j.id)}</b>: ${escapeHtml(j.state)}${j.error?" - "+escapeHtml(j.error):""}${cancelBtn}${results?"<br>"+results:""}</div>`;
  }).join("")||"No replay jobs";
  el.querySelectorAll(".cancel-job").forEach(btn=>btn.onclick=()=>cancelJob(btn.dataset.jobId,btn));
 }catch(error){
  el.innerHTML=`<div><b>Could not load replay jobs:</b> ${escapeHtml(error.message||String(error))}</div>`;
 }
}
["layout","strategy","status","review_status","failure_category","confidence","reproducibility","suspect_filter"].forEach(id=>document.getElementById(id).onchange=loadCandidates);
document.getElementById("sort_by").onchange=loadCandidates;
document.getElementById("sort_order").onchange=loadCandidates;
document.getElementById("campaign").onchange=()=>{activeCase=null;activeAttempt=null;activeStatus=null;detailRequest++;document.getElementById("detail").innerHTML="<h2>Select a candidate</h2>";loadSummary();loadCandidates();};
loadCampaigns();setInterval(refreshJobs,2000);
</script>
</html>"""
