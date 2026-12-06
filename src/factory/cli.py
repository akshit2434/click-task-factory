"""Command line: `factory run`, `factory doctor`, `factory demo` and the stage commands."""
from __future__ import annotations

import os
from pathlib import Path

import typer
from rich.console import Console

from . import config
from .ctx import Ctx
from .llm import LLM, RunLog, ledger_total, resolve_mode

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
def cost() -> None:
    """Show the total API spend recorded in evidence/cost-ledger.jsonl."""
    console.print(f"USD {ledger_total():.2f} of {config.BUDGET_TOTAL_USD:.0f} "
                  f"(stop at {config.BUDGET_STOP_USD:.0f})")


if __name__ == "__main__":
    app()
