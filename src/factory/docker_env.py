"""Docker helpers: build the task image, run pytest in it, hold a container for mutation runs."""
from __future__ import annotations

import json
from pathlib import Path

from . import config
from .sh import Result, run, wait_for_disk

MARK_A = "===FACTORY-REPORT-BEGIN==="
MARK_B = "===FACTORY-REPORT-END==="


def docker_ok() -> bool:
    return run(["docker", "info"], timeout=30).ok


def build_image(env_dir: Path, tag: str | None = None) -> Result:
    wait_for_disk()
    return run(["docker", "build", "-q", "-t", tag or config.IMAGE_NAME, str(env_dir)], timeout=900)


def rmi(tag: str) -> None:
    run(["docker", "rmi", "-f", tag], timeout=120)


def parse_report(stdout: str) -> dict[str, str]:
    """Pull the {nodeid: outcome} JSON that the container printed between markers."""
    if MARK_A not in stdout or MARK_B not in stdout:
        return {}
    blob = stdout.split(MARK_A, 1)[1].split(MARK_B, 1)[0].strip()
    try:
        return json.loads(blob)
    except json.JSONDecodeError:
        return {}


def pytest_script(feature_file: str | None, patch: bool, targets: str = "tests") -> str:
    """Shell run inside the container; prints the report between markers.

    Mirrors tests/test.sh: when the feature file runs together with the whole suite, the two
    run in separate pytest processes and their reports are merged.
    """
    parts = ["cd /app"]
    if patch:
        parts.append("git apply /solution/solution.patch || { echo PATCH-FAILED; exit 3; }")
    if feature_file:
        parts.append(f"cp /tests/{feature_file} tests/{feature_file}")
    base = "pytest -c pyproject.toml -p harbor_report -p no:cacheprovider -q --tb=short"
    parts.append("export PYTHONPATH=/tests PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1")
    if feature_file and targets == "tests":
        merge = (
            "python - <<'PY'\nimport json\nd = {}\nfor f in ('/tmp/r1.json', '/tmp/r2.json'):\n"
            "    try:\n        d.update(json.load(open(f)))\n    except (OSError, ValueError):\n"
            "        pass\njson.dump(d, open('/tmp/report.json', 'w'))\nPY"
        )
        parts += [
            f"HARBOR_REPORT=/tmp/r1.json {base} tests --ignore=tests/{feature_file} > /tmp/p1.log 2>&1",
            f"HARBOR_REPORT=/tmp/r2.json {base} tests/{feature_file} > /tmp/p2.log 2>&1",
            merge,
            "tail -c 4000 /tmp/p1.log; tail -c 6000 /tmp/p2.log",
        ]
    else:
        parts += [
            f"HARBOR_REPORT=/tmp/report.json {base} {targets} > /tmp/pytest.log 2>&1",
            "tail -c 9000 /tmp/pytest.log",
        ]
    parts.append(f"echo {MARK_A}; cat /tmp/report.json 2>/dev/null; echo; echo {MARK_B}")
    return "\n".join(parts)


def run_pytest(
    task_dir: Path,
    *,
    patch: Path | None = None,
    feature_file: str | None = None,
    targets: str = "tests",
    image: str | None = None,
    timeout: int = 600,
) -> tuple[dict[str, str], str]:
    """Run pytest in a throwaway container. Returns ({nodeid: outcome}, log tail)."""
    task_dir = task_dir.resolve()
    cmd = ["docker", "run", "--rm", "-v", f"{task_dir / 'tests'}:/tests:ro"]
    if patch is not None:
        cmd += ["-v", f"{patch.resolve().parent}:/solution:ro"]
    cmd += [image or config.IMAGE_NAME, "bash", "-c",
            pytest_script(feature_file, patch is not None, targets)]
    r = run(cmd, timeout=timeout)
    report = parse_report(r.out)
    tail = r.out.split(MARK_A)[0] + (r.err if not report else "")
    return report, tail


class Box:
    """A long-lived container with the patched repo, used for mutants and breakers."""

    def __init__(self, name: str, image: str | None = None):
        self.name = name
        self.image = image or config.IMAGE_NAME

    def start(self) -> None:
        wait_for_disk()
        run(["docker", "rm", "-f", self.name], timeout=60)
        r = run(["docker", "run", "-d", "--name", self.name, self.image, "sleep", "3600"],
                timeout=120)
        if not r.ok:
            raise RuntimeError(r.text)

    def stop(self) -> None:
        run(["docker", "rm", "-f", self.name], timeout=60)

    def sh(self, script: str, timeout: int = 300) -> Result:
        return run(["docker", "exec", self.name, "bash", "-c", script], timeout=timeout)

    def put(self, src: Path, dst: str) -> None:
        r = run(["docker", "cp", str(src), f"{self.name}:{dst}"], timeout=60)
        if not r.ok:
            raise RuntimeError(r.text)

    def read(self, path: str) -> str:
        r = self.sh(f"cat {path}")
        if not r.ok:
            raise RuntimeError(r.text)
        return r.out

    def __enter__(self) -> Box:
        self.start()
        return self

    def __exit__(self, *a: object) -> None:
        self.stop()
