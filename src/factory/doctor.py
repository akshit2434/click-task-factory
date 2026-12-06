"""`factory doctor`: check the machine before a run."""
from __future__ import annotations

import os
import shutil
import sys

from rich.console import Console

from . import config, docker_env
from .harbor_run import harbor_bin
from .llm import ledger_total, resolve_mode
from .sh import run


def run_doctor(console: Console) -> bool:
    ok = True

    def line(good: bool, name: str, info: str, required: bool = True) -> None:
        nonlocal ok
        mark = "[green]ok[/]" if good else ("[red]FAIL[/]" if required else "[yellow]warn[/]")
        console.print(f"{mark:>14}  {name}: {info}")
        if required and not good:
            ok = False

    line(sys.version_info >= (3, 12), "python", sys.version.split()[0])
    line(docker_env.docker_ok(), "docker", "daemon reachable" if docker_env.docker_ok() else "docker info failed")
    h = run([harbor_bin(), "--version"])
    line(h.ok and config.HARBOR_VERSION in h.out, "harbor", h.out.strip() or h.err.strip()[:80])
    line(shutil.which("git") is not None, "git", shutil.which("git") or "missing")
    free = shutil.disk_usage(str(config.REPO_ROOT)).free / 1e9
    line(free > 15, "disk", f"{free:.0f} GB free (need about 15 for images)")
    mem = _mem_available_gb()
    line(mem is None or mem > 4, "memory", f"{mem:.1f} GB available" if mem else "unknown", required=False)
    mode = resolve_mode()
    has_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
    line(True, "mode", f"{mode} (ANTHROPIC_API_KEY {'set' if has_key else 'not set'}: "
                       f"{'live calls on cache miss' if has_key else 'replay only, no key needed'})")
    n_llm = len(list((config.REPLAY_DIR / "llm").glob("*.json"))) if (config.REPLAY_DIR / "llm").exists() else 0
    n_agent = len(list((config.REPLAY_DIR / "agent").glob("*.json"))) if (config.REPLAY_DIR / "agent").exists() else 0
    line(mode == "live" or n_llm > 0, "replay cache", f"{n_llm} model responses, {n_agent} agent runs")
    claude = shutil.which("claude")
    line(bool(claude) or mode == "replay", "claude CLI", claude or "not on PATH (only needed in live mode)",
         required=mode == "live")
    line(True, "budget", f"USD {ledger_total():.2f} spent of {config.BUDGET_TOTAL_USD:.0f}")
    console.print("[bold green]ready[/]" if ok else "[bold red]not ready[/]")
    return ok


def _mem_available_gb() -> float | None:
    try:
        for ln in open("/proc/meminfo"):
            if ln.startswith("MemAvailable"):
                return int(ln.split()[1]) / 1e6
    except OSError:
        return None
    return None
