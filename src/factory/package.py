"""Write a Harbor task folder from the pieces the pipeline produced."""
from __future__ import annotations

import json
import stat
from pathlib import Path

from . import config
from .models import Candidate
from .prepare import TEMPLATES, jenv, render_dockerfile


def assemble(
    task_dir: Path, *, cand: Candidate, instruction_md: str, patch: str, feature_file: str,
    test_code: str, f2p: list[str], p2p: list[str],
) -> Path:
    env = jenv()
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "solution").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(parents=True, exist_ok=True)
    (task_dir / "instruction.md").write_text(instruction_md.strip() + "\n")
    (task_dir / "environment" / "Dockerfile").write_text(render_dockerfile())
    (task_dir / "task.toml").write_text(env.get_template("task.toml.j2").render(
        slug=cand.id, description=cand.title, base_commit=config.BASE_COMMIT,
        base_tag=config.BASE_TAG, category=cand.category, levers=cand.levers))
    solve = task_dir / "solution" / "solve.sh"
    solve.write_text((TEMPLATES / "solve.sh").read_text())
    (task_dir / "solution" / "solution.patch").write_text(patch)
    ts = task_dir / "tests"
    (ts / "test.sh").write_text(env.get_template("test.sh.j2").render(feature_file=feature_file))
    (ts / feature_file).write_text(test_code)
    (ts / "harbor_report.py").write_text((TEMPLATES / "harbor_report.py").read_text())
    (ts / "grade.py").write_text((TEMPLATES / "grade.py").read_text())
    (ts / "fail_to_pass.json").write_text(json.dumps(sorted(f2p), indent=1) + "\n")
    (ts / "pass_to_pass.json").write_text(json.dumps(sorted(p2p), indent=1) + "\n")
    for f in (solve, ts / "test.sh"):
        f.chmod(f.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return task_dir
