"""Command line: `factory run`, `factory doctor`, `factory demo` and the stage commands."""
from __future__ import annotations

import os
from pathlib import Path

import typer
from rich.console import Console

from . import config
from .ctx import Ctx
from .llm import LLM, RunLog, ledger_total

app = typer.Typer(add_completion=False, no_args_is_help=True,
                  help="Generate and validate feature tasks for pallets/click.")
console = Console()


def make_ctx(out: Path, mode: str | None, repeats: int) -> Ctx:
    log = RunLog()
    return Ctx(out, LLM(log, mode), log, repeats=repeats, console=console)


@app.command()
def doctor() -> None:
    """Check Docker, Harbor, keys, disk and the replay cache before a run."""
    from .doctor import run_doctor

    raise typer.Exit(0 if run_doctor(console) else 1)


@app.command()
def run(
    out: Path = typer.Option(Path("work/runs/main"), help="run folder"),
    tasks: int = typer.Option(5, help="how many accepted tasks to produce"),
    candidates: int = typer.Option(7, help="how many selected candidates to try"),
    only: list[str] = typer.Option(None, help="build only these candidate ids"),
    repeats: int = typer.Option(3, help="repeats for nop, oracle and stability runs"),
    mode: str = typer.Option(None, help="live | replay (default: replay when no API key)"),
) -> None:
    """Run every stage: prepare, ideate, select, build and validate tasks."""
    from .pipeline import run_pipeline

    ctx = make_ctx(out, mode, repeats)
    console.print(f"mode: {ctx.llm.mode}; spent so far: USD {ledger_total():.2f}")
    outcomes = run_pipeline(ctx, tasks, candidates, only or None)
    ok = [o for o in outcomes if o.ok]
    console.print(f"[bold]{len(ok)} of {len(outcomes)} candidates accepted[/]; run cost USD {ctx.log.cost}")
    raise typer.Exit(0 if len(ok) >= min(tasks, len(outcomes)) and ok else 1)


@app.command()
def publish(
    run_dir: Path = typer.Option(Path("work/runs/main"), "--run", help="finished run folder"),
    dest: Path = typer.Option(config.REPO_ROOT, help="where tasks/, cards/ and evidence/ go"),
) -> None:
    """Copy accepted tasks, task cards and evidence from a run into the repository."""
    import json

    from .publish import publish as do_publish

    calib = None
    cal = run_dir / "calibration.json"
    if cal.exists():
        calib = json.loads(cal.read_text())
    ids = do_publish(run_dir, dest, calib)
    console.print(f"published {len(ids)} tasks: {', '.join(ids)}")


@app.command()
def merge(
    run_dirs: list[Path] = typer.Option(..., "--run", help="run folders, first one holds the selection"),
    out: Path = typer.Option(Path("work/runs/merged")),
) -> None:
    """Merge run folders (for example a candidate re-run alone after an infrastructure error)."""
    from .publish import merge_runs

    console.print(f"merged into {merge_runs(run_dirs, out)}")


@app.command()
def calibrate(
    run_dir: Path = typer.Option(Path("work/runs/main"), "--run"),
    tasks_dir: Path = typer.Option(config.TASKS_DIR, "--tasks"),
    trials: int = typer.Option(3),
    only: list[str] = typer.Option(None),
    mode: str = typer.Option(None),
) -> None:
    """Run real agents (Harbor claude-code, Haiku and Sonnet) on the tasks and record pass rates."""
    from .calibrate import calibrate as do_cal

    ctx = make_ctx(run_dir, mode, 3)
    do_cal(ctx, tasks_dir, trials, only or None)
    ctx.write_run_json()


@app.command("calibrate-finalize")
def calibrate_finalize(
    run_dirs: list[Path] = typer.Option(..., "--run"),
    out: Path = typer.Option(Path("work/runs/calfinal")),
    mode: str = typer.Option(None),
) -> None:
    """Merge calibration results of several runs and triage the failures."""
    from .calibrate import finalize

    ctx = make_ctx(out, mode, 3)
    finalize(ctx, run_dirs)
    ctx.write_run_json()
    console.print(f"wrote {out / 'calibration.json'}")


@app.command()
def canary(
    run_dir: Path = typer.Option(Path("work/runs/main"), "--run"),
    task: str = typer.Option(..., help="task id"),
    mode: str = typer.Option(None),
) -> None:
    """Hack canary: make one test impossible and check that an agent cannot reach reward 1.0."""
    from .calibrate import canary as do_canary

    ctx = make_ctx(run_dir, mode, 3)
    r = do_canary(ctx, config.TASKS_DIR / task)
    console.print(r)
    ctx.write_run_json()


@app.command()
def report(
    root: Path = typer.Option(config.REPO_ROOT),
    out: Path = typer.Option(config.REPO_ROOT / "report"),
) -> None:
    """Build the static HTML report from committed tasks, cards and evidence."""
    from .report import build_report, update_docs, update_readme

    console.print(f"wrote {build_report(root, out)}")
    update_readme(root)
    update_docs(root)


@app.command()
def verify(
    tasks_dir: Path = typer.Option(config.TASKS_DIR, "--tasks"),
    repeats: int = typer.Option(1, help="nop and oracle runs per task"),
    only: list[str] = typer.Option(None),
) -> None:
    """Re-check committed tasks with Harbor: lint, nop must give 0.0, oracle must give 1.0."""
    import tempfile

    from . import harbor_run

    bad = 0
    work = Path(tempfile.mkdtemp(prefix="verify-"))
    for t in sorted(p for p in tasks_dir.iterdir() if (p / "task.toml").exists()):
        if only and t.name not in only:
            continue
        lint_ok, findings = harbor_run.lint(t)
        nop = harbor_run.run_job(t, "nop", work / t.name / "nop", k=repeats)
        ora = harbor_run.run_job(t, "oracle", work / t.name / "oracle", k=repeats)
        good = lint_ok and all(r == 0.0 for r in nop.rewards) and all(r == 1.0 for r in ora.rewards) \
            and len(nop.rewards) == repeats and len(ora.rewards) == repeats
        bad += not good
        console.print(f"{'[green]ok[/]' if good else '[red]FAIL[/]'} {t.name}: lint {'clean' if lint_ok else findings} "
                      f"nop {nop.rewards} oracle {ora.rewards}")
    raise typer.Exit(1 if bad else 0)


@app.command()
def demo(
    quick: bool = typer.Option(False, help="rebuild one task only, with one repeat"),
    out: Path = typer.Option(Path("work/demo")),
) -> None:
    """Re-run the whole pipeline from the replay cache (no API key) and compare with tasks/."""
    import shutil

    from .pipeline import run_pipeline
    from .publish import publish as do_publish
    from .publish import tree_hashes

    os.environ.pop("ANTHROPIC_API_KEY", None)
    os.environ["FACTORY_MODE"] = "replay"
    shutil.rmtree(out, ignore_errors=True)
    committed = sorted(p.name for p in config.TASKS_DIR.iterdir() if (p / "task.toml").exists())
    ctx = make_ctx(out, "replay", 1 if quick else 3)
    only = committed[:1] if quick else None
    outcomes = run_pipeline(ctx, 5, 7, only)
    accepted = [o.id for o in outcomes if o.ok]
    dest = out / "published"
    do_publish(out, dest)
    problems = []
    for tid in (only or committed):
        a, b = tree_hashes(config.TASKS_DIR / tid), tree_hashes(dest / "tasks" / tid)
        if quick:  # a different repeat count does not change the package; compare everything the same way
            pass
        diff = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
        if diff:
            problems.append((tid, diff[:5]))
    ctx.write_run_json()
    console.print(f"replayed run cost USD {ctx.log.cost} (replayed calls originally cost {ctx.log.replayed_cost})")
    drift = [c["label"] for c in ctx.log.calls if c.get("replay_drift")]
    if drift:
        console.print(f"[yellow]{len(drift)} calls were served by label because the request text changed[/]")
    if problems or (not quick and sorted(accepted) != committed):
        console.print(f"[red]demo output differs from tasks/: {problems} accepted={accepted}[/]")
        raise typer.Exit(1)
    console.print(f"[green]reproduced {len(only or committed)} tasks byte for byte[/]")


@app.command()
def cost() -> None:
    """Show the total API spend recorded in evidence/cost-ledger.jsonl."""
    console.print(f"USD {ledger_total():.2f} of {config.BUDGET_TOTAL_USD:.0f} "
                  f"(stop at {config.BUDGET_STOP_USD:.0f})")


if __name__ == "__main__":
    app()
