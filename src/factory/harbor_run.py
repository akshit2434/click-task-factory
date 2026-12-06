"""Thin wrapper over the Harbor CLI: run a job, read rewards, lint a task."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .sh import run, wait_for_disk


def harbor_bin() -> str:
    cand = Path(sys.executable).parent / "harbor"
    return str(cand) if cand.exists() else "harbor"


@dataclass
class Trial:
    name: str
    reward: float | None  # None = no reward written (infra error)
    error: str = ""
    verifier_log: str = ""
    report: dict[str, str] = field(default_factory=dict)


@dataclass
class Job:
    ok: bool
    trials: list[Trial]
    job_dir: Path | None
    stdout_tail: str = ""

    @property
    def rewards(self) -> list[float | None]:
        return [t.reward for t in self.trials]


def read_job(job_dir: Path) -> list[Trial]:
    trials: list[Trial] = []
    for t in sorted(p for p in job_dir.iterdir() if p.is_dir()):
        rf = t / "verifier" / "reward.txt"
        reward: float | None = None
        if rf.exists():
            try:
                reward = float(rf.read_text().strip())
            except ValueError:
                reward = None
        err = ""
        rj = t / "result.json"
        if rj.exists():
            info = json.loads(rj.read_text()).get("exception_info")
            if info:
                err = str(info)[:500]
        log = ""
        so = t / "verifier" / "test-stdout.txt"
        if so.exists():
            log = so.read_text()[-500:]
        report: dict[str, str] = {}
        for name in ("report.json", "report-existing.json", "report-feature.json"):
            rp = t / "verifier" / name
            if rp.exists():
                report.update(json.loads(rp.read_text()))
        trials.append(Trial(t.name, reward, err, log, report))
    return trials


def run_job(task_dir: Path, agent: str, out_dir: Path, k: int = 1, model: str | None = None,
            env: dict[str, str] | None = None, timeout: int = 3600, extra: list[str] | None = None,
            n: int = 1) -> Job:
    wait_for_disk()
    out_dir.mkdir(parents=True, exist_ok=True)
    before = {p.name for p in out_dir.iterdir()}
    cmd = [harbor_bin(), "run", "-p", str(task_dir.resolve()), "-a", agent, "-k", str(k), "-n", str(n),
           "-o", str(out_dir.resolve()), "-y", "-q"]
    if model:
        cmd += ["-m", model]
    cmd += extra or []
    full_env = dict(os.environ)
    full_env.update(env or {})
    r = run(cmd, env=full_env, timeout=timeout)
    new = sorted(p for p in out_dir.iterdir() if p.name not in before and p.is_dir())
    for job_dir in new:  # only this job's own trials: other jobs may run at the same time
        cleanup_trial_artifacts([t.name for t in job_dir.iterdir() if t.is_dir()])
    if not new:
        return Job(False, [], None, r.text[-1500:])
    return Job(r.ok or True, read_job(new[-1]), new[-1], r.text[-800:])


def lint(task_dir: Path, ignore: tuple[str, ...] = ("shared-verifier",)) -> tuple[bool, list[dict]]:
    cmd = [harbor_bin(), "lint", str(task_dir), "--json"]
    for i in ignore:
        cmd += ["--ignore", i]
    r = run(cmd)
    try:
        findings = json.loads(r.out) if r.out.strip() else []
    except json.JSONDecodeError:
        findings = [{"rule": "lint-output-unreadable", "message": r.text[-300:]}]
    return r.ok and not findings, findings


def cleanup_trial_artifacts(trial_names: list[str]) -> None:
    """Remove the images and containers Harbor built for these trials (and only these)."""
    for trial in trial_names:
        ids = run(["docker", "ps", "-aq", "--filter", f"name={trial}__"]).out.split()
        if ids:
            run(["docker", "rm", "-f", *ids], timeout=120)
    imgs = run(["docker", "images", "--format", "{{.Repository}}:{{.Tag}}"]).out.split()
    mine = [i for i in imgs if any(i.startswith(f"{t}__") for t in trial_names)]
    if mine:
        run(["docker", "rmi", "-f", *mine], timeout=120)
