"""The whole pipeline for one run folder."""
from __future__ import annotations

import json
import shutil

from .build import Outcome, build_task
from .ctx import Ctx
from .ideate import ideate
from .models import Candidate
from .prepare import prepare
from .select import select

INFRA_ERRORS = {"APIConnectionError", "APITimeoutError", "InternalServerError", "RateLimitError",
                "OverloadedError", "ConnectionError", "TimeoutError"}


def run_pipeline(ctx: Ctx, n_tasks: int = 5, n_candidates: int = 7, only: list[str] | None = None,
                 ideas_n: int = 30) -> list[Outcome]:
    if not ctx.has("prepare.json"):
        prepare(ctx)
    prep = ctx.load("prepare.json")
    stable = json.loads(ctx.path("stable_pass_ids.json").read_text())
    api_text = ctx.path("api_index.md").read_text()
    ideas = ideate(ctx, ideas_n)
    sel = select(ctx, ideas, n_candidates)
    chosen = [Candidate.model_validate(sel["candidates"][i]) for i in sel["chosen"]]
    if only:
        chosen = [c for c in chosen if c.id in only]
    outcomes: list[Outcome] = []
    accepted = 0
    with ctx.stage("build"):
        for cand in chosen:
            if accepted >= n_tasks:
                break
            out = None
            for attempt in range(3):
                try:
                    out = build_task(ctx, cand, stable, api_text)
                    break
                except Exception as e:  # one failed candidate must not stop the run
                    name = type(e).__name__
                    if name in ("BudgetExceeded", "ReplayMiss"):
                        raise
                    if name in INFRA_ERRORS and attempt < 2:
                        ctx.say(f"  infrastructure error ({name}); retrying the candidate, "
                                "not counted as a task failure")
                        ctx.infra_errors.append({"candidate": cand.id, "error": f"{name}: {str(e)[:200]}"})
                        continue
                    out = Outcome(cand.id, False, failure=f"{name}: {e}")
                    break
            assert out is not None
            outcomes.append(out)
            ctx.say(f"[{'green' if out.ok else 'red'}]{cand.id}: {'accepted' if out.ok else 'dropped'}[/] "
                    f"{out.failure} (repairs {len(out.repairs)}, ${out.cost_usd})")
            if out.ok:
                accepted += 1
                final = ctx.path("final", cand.id, ".keep").parent
                shutil.rmtree(final)
                shutil.copytree(ctx.task_dir(cand.id) / "task", final)
            _write_summary(ctx, sel, outcomes, prep)
    return outcomes


def _write_summary(ctx: Ctx, sel: dict, outcomes: list[Outcome], prep: dict) -> None:
    ctx.save("summary.json", {
        "funnel": sel["funnel"],
        "tasks": [{"id": o.id, "ok": o.ok, "failure": o.failure, "repairs": len(o.repairs),
                   "cost_usd": o.cost_usd} for o in outcomes],
        "base_commit": prep["base_commit"],
    })
    ctx.write_run_json()
