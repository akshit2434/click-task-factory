"""Run context: where files go, which model client to use, and helpers to save stage output."""
from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from rich.console import Console

from .llm import LLM, RunLog


@dataclass
class Ctx:
    run_dir: Path
    llm: LLM
    log: RunLog
    repeats: int = 3
    console: Console = field(default_factory=Console)
    stage_times: dict[str, float] = field(default_factory=dict)
    infra_errors: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.run_dir = self.run_dir.resolve()
        self.run_dir.mkdir(parents=True, exist_ok=True)

    def path(self, *parts: str) -> Path:
        p = self.run_dir.joinpath(*parts)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def task_dir(self, tid: str) -> Path:
        p = self.run_dir / "tasks" / tid
        p.mkdir(parents=True, exist_ok=True)
        return p

    def save(self, name: str, obj: Any) -> Path:
        p = self.path(name)
        if hasattr(obj, "model_dump"):
            obj = obj.model_dump()
        p.write_text(json.dumps(obj, indent=1, ensure_ascii=False, sort_keys=True))
        return p

    def load(self, name: str) -> Any:
        return json.loads(self.path(name).read_text())

    def has(self, name: str) -> bool:
        return (self.run_dir / name).exists()

    def say(self, msg: str) -> None:
        self.console.print(msg)

    def stage(self, name: str) -> _Timer:
        return _Timer(self, name)

    def wipe(self, rel: str) -> None:
        shutil.rmtree(self.run_dir / rel, ignore_errors=True)

    def write_run_json(self, extra: dict[str, Any] | None = None) -> None:
        from .llm import ledger_total

        by_model: dict[str, dict[str, float]] = {}
        for c in self.log.calls:
            m = by_model.setdefault(c["model"], {"calls": 0, "cost_usd": 0.0})
            m["calls"] += 1
            if not c.get("replayed"):
                m["cost_usd"] = round(m["cost_usd"] + c["cost_usd"], 4)
        doc = {
            "calls": self.log.calls,
            "cost_usd_this_run": self.log.cost,
            "cost_usd_replayed_calls_original": self.log.replayed_cost,
            "ledger_total_usd": ledger_total(),
            "by_model": by_model,
            "stage_seconds": self.stage_times,
            "infrastructure_errors": self.infra_errors,
        }
        doc.update(extra or {})
        self.path("run.json").write_text(json.dumps(doc, indent=1, sort_keys=True))


class _Timer:
    def __init__(self, ctx: Ctx, name: str):
        self.ctx, self.name = ctx, name

    def __enter__(self) -> _Timer:
        self.t0 = time.time()
        self.ctx.say(f"[bold cyan]stage[/] {self.name}")
        return self

    def __exit__(self, *a: object) -> None:
        dt = round(time.time() - self.t0, 1)
        self.ctx.stage_times[self.name] = round(self.ctx.stage_times.get(self.name, 0) + dt, 1)
        self.ctx.write_run_json()
