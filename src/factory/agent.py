"""Run Claude Code headless on a fresh checkout of the base commit and capture its diff.

The agent works in a git checkout that holds one commit (the base commit), so newer click code
is not visible. It runs the tests through a wrapper that starts the same Docker image the task
uses, so results match the verifier. Its answer is cached by a hash of the prompt (replay).
"""
from __future__ import annotations

import os
import shutil
import stat
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import config
from .ctx import Ctx
from .llm import Cache, ReplayMiss, check_budget, ledger_add, request_hash
from .sh import run

DIFF_PATHS = ["src", "docs", "CHANGES.md"]
WRAPPER = """#!/bin/bash
# Run pytest inside the task image with this checkout mounted. Usage: ./.factory-pytest.sh tests/x.py -q
DIR="$(cd "$(dirname "$0")" && pwd)"
exec docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \\
  -v "$DIR":/app -w /app {image} pytest -p no:cacheprovider "$@"
"""


@dataclass
class AgentResult:
    diff: str
    text: str
    cost_usd: float
    turns: int
    seconds: float
    replayed: bool


def ensure_base(ctx: Ctx) -> Path:
    """One checkout of the base commit, fetched the same way the Dockerfile does."""
    base = config.WORK_DIR / "click-base"
    if (base / ".git").exists():
        return base
    base.mkdir(parents=True, exist_ok=True)
    for cmd in (
        ["git", "init", "-q", "."],
        ["git", "remote", "add", "origin", config.UPSTREAM],
        ["git", "fetch", "-q", "--depth", "1", "origin", config.BASE_COMMIT],
        ["git", "checkout", "-q", "--detach", "FETCH_HEAD"],
        ["git", "remote", "remove", "origin"],
    ):
        r = run(cmd, cwd=str(base))
        if not r.ok:
            raise RuntimeError(f"{cmd}: {r.text}")
    return base


def make_worktree(ctx: Ctx, name: str) -> Path:
    base = ensure_base(ctx)
    wt = config.WORK_DIR / "wt" / name
    if wt.exists():
        shutil.rmtree(wt)
    wt.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(base, wt, symlinks=True)
    script = wt / ".factory-pytest.sh"
    script.write_text(WRAPPER.format(image=config.IMAGE_NAME))
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return wt


def capture_diff(wt: Path) -> str:
    run(["git", "add", "-A", "--"] + DIFF_PATHS, cwd=str(wt))
    return run(["git", "diff", "--cached", "--no-color"], cwd=str(wt)).out


def run_agent(
    ctx: Ctx, *, label: str, prompt: str, name: str, model: str = config.SONNET,
    max_turns: int = 80, budget_usd: float = 4.0, timeout: int = 2400,
) -> AgentResult:
    cache = Cache("agent")
    key = request_hash({"model": model, "prompt": prompt, "base": config.BASE_COMMIT,
                        "max_turns": max_turns, "wrapper": WRAPPER})
    hit = cache.get(key)
    drift = False
    mode = ctx.llm.mode
    if hit is None and mode == "replay":
        hit = cache.by_label(label)
        drift = hit is not None
        if hit is None:
            raise ReplayMiss(f"no cached agent run for '{label}' (hash {key})")
    if hit is not None:
        ctx.log.add({"kind": "agent", "label": label, "model": model, "replayed": True,
                     "replay_drift": drift, "cost_usd": hit["cost_usd"], "usage": hit["usage"],
                     "seconds": hit["seconds"], "key": key, "turns": hit["turns"]})
        return AgentResult(hit["diff"], hit["text"], hit["cost_usd"], hit["turns"],
                           hit["seconds"], True)

    check_budget()
    wt = make_worktree(ctx, name)
    t0 = time.time()
    args = [
        "claude", "--bare", "-p", prompt, "--model", model, "--output-format", "json",
        "--max-turns", str(max_turns), "--permission-mode", "bypassPermissions",
        "--allowedTools", "Bash Edit Write Read Glob Grep", "--no-session-persistence",
        "--max-budget-usd", str(budget_usd),
    ]
    r = run(args, cwd=str(wt), env=dict(os.environ), timeout=timeout)
    secs = round(time.time() - t0, 1)
    import json

    try:
        data: dict[str, Any] = json.loads(r.out)
    except json.JSONDecodeError:
        data = {"result": r.text[-2000:], "total_cost_usd": 0.0, "num_turns": 0}
    usage_by_model = data.get("modelUsage", {})
    cost = round(sum(v.get("costUSD", 0.0) for v in usage_by_model.values())
                 or data.get("total_cost_usd", 0.0), 5)
    usage = {"models": usage_by_model, "num_turns": data.get("num_turns", 0),
             "stop": data.get("terminal_reason") or data.get("subtype")}
    diff = capture_diff(wt)
    rec = {"key": key, "label": label, "model": model, "prompt": prompt, "diff": diff,
           "text": data.get("result", ""), "usage": usage, "cost_usd": cost, "seconds": secs,
           "turns": data.get("num_turns", 0), "is_error": data.get("is_error", False)}
    cache.put(key, rec)
    ledger_add({"label": label, "model": model, "cost_usd": cost, "kind": "agent", "usage": usage})
    ctx.log.add({"kind": "agent", "label": label, "model": model, "replayed": False,
                 "replay_drift": False, "cost_usd": cost, "usage": usage, "seconds": secs,
                 "key": key, "turns": rec["turns"]})
    shutil.rmtree(wt, ignore_errors=True)
    return AgentResult(diff, rec["text"], cost, rec["turns"], secs, False)
