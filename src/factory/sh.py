"""Small subprocess helpers. Secrets are never logged."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass


@dataclass
class Result:
    code: int
    out: str
    err: str

    @property
    def ok(self) -> bool:
        return self.code == 0

    @property
    def text(self) -> str:
        return self.out + self.err


def run(
    args: list[str],
    *,
    cwd: str | None = None,
    env: dict[str, str] | None = None,
    timeout: float | None = None,
    input: str | None = None,
) -> Result:
    try:
        p = subprocess.run(
            args,
            cwd=cwd,
            env=env,
            input=input,
            capture_output=True,
            text=True,
            timeout=timeout,
            errors="replace",
        )
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return Result(124, out, f"timeout after {timeout}s")
    return Result(p.returncode, p.stdout, p.stderr)


def wait_for_disk(min_free_gb: float = 3.0, path: str = "/", max_wait_s: int = 3600) -> float:
    """Docker keeps its data on the root disk. Pause while it is nearly full."""
    import shutil
    import time

    waited = 0
    while True:
        free = shutil.disk_usage(path).free / 1e9
        if free >= min_free_gb or waited >= max_wait_s:
            return free
        time.sleep(60)
        waited += 60
