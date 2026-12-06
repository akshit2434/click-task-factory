"""Copy accepted tasks, cards and evidence from a run folder into the repository folders."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from . import config


def card_for(run: Path, tid: str, calib: dict[str, Any] | None) -> dict[str, Any]:
    val = json.loads((run / "tasks" / tid / "validation.json").read_text())
    g = val["gates"]
    sel = json.loads((run / "selection.json").read_text())
    cand = sel["candidates"][tid]
    task = run / "final" / tid
    f2p = json.loads((task / "tests" / "fail_to_pass.json").read_text())
    p2p = json.loads((task / "tests" / "pass_to_pass.json").read_text())
    spec = (task / "instruction.md").read_text()
    shape = g["patch_shape"]["data"]
    mut = g.get("mutation", {}).get("data", {})
    brk = g.get("breakers", {}).get("data", {})
    harb = g.get("harbor_nop_oracle", {}).get("data", {})
    sec = g.get("second_solution", {}).get("data", {})
    judges = g.get("alignment_judges", {}).get("data", {}).get("verdicts", {})
    run_json = json.loads((run / "run.json").read_text())
    cost = round(sum(c["cost_usd"] for c in run_json["calls"]
                     if f":{tid}:" in c["label"] or c["label"].endswith(f":{tid}")), 4)
    return {
        "id": tid, "title": cand["title"], "category": cand["category"], "levers": cand["levers"],
        "base_commit": config.BASE_COMMIT, "issue_refs": cand["issue_refs"],
        "spec_words": len(spec.split()),
        "patch": {"files": shape["files"], "lines_added": shape["lines_added"],
                  "lines_removed": shape["lines_removed"], "has_docs": shape["has_docs"],
                  "has_changelog": shape["has_changelog"]},
        "tests": {"fail_to_pass": len(f2p), "pass_to_pass": len(p2p)},
        "harbor": {"runs": harb.get("k"), "nop_rewards": harb.get("nop_rewards"),
                   "oracle_rewards": harb.get("oracle_rewards"),
                   "lint_clean_except": g["harbor_lint"]["data"].get("ignored_rules"),
                   "lint_findings": len(g["harbor_lint"]["data"].get("findings", []))},
        "name_check": {"violations": g["name_check"]["data"].get("violations", [])},
        "leak_check": {"leaks": g["leak_check"]["data"].get("leaks", [])},
        "mutation": {"killed": mut.get("killed"), "total": mut.get("total"), "score": mut.get("score"),
                     "survivors": [{k: s[k] for k in ("file", "line", "kind", "before", "after", "verdict")}
                                   for s in mut.get("survivors", [])]},
        "breakers": {"caught": brk.get("caught"), "total": brk.get("total"),
                     "cases": brk.get("results", [])},
        "second_solution": {"passed": g.get("second_solution", {}).get("passed"),
                            "reward": sec.get("reward"), "files": sec.get("files"),
                            "lines_added": sec.get("lines_added")},
        "judges": {k: {"overspecification": v["overspecification"],
                       "underspecification": v["underspecification"],
                       "uncovered": v["uncovered_requirements"]} for k, v in judges.items()},
        "repairs": val["repairs"],
        "manual_fixes": [],
        "calibration": calib,
        "cost_usd": cost,
    }


def publish(run: Path, dest_root: Path, calibration: dict[str, Any] | None = None) -> list[str]:
    """Write tasks/, cards/ and evidence/ under dest_root. Returns accepted task ids."""
    summary = json.loads((run / "summary.json").read_text())
    accepted = [t["id"] for t in summary["tasks"] if t["ok"]]
    tasks_dir, cards_dir, ev = dest_root / "tasks", dest_root / "cards", dest_root / "evidence"
    for d in (tasks_dir, cards_dir, ev):
        d.mkdir(parents=True, exist_ok=True)
    for tid in accepted:
        dst = tasks_dir / tid
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(run / "final" / tid, dst, ignore=shutil.ignore_patterns("__pycache__"))
        calib = (calibration or {}).get(tid)
        (cards_dir / f"{tid}.json").write_text(
            json.dumps(card_for(run, tid, calib), indent=1, ensure_ascii=False) + "\n")
    # evidence per task, including tasks that were dropped (their failures are evidence too)
    for t in summary["tasks"]:
        src = run / "tasks" / t["id"]
        if not src.exists():
            continue
        dst = ev / t["id"]
        if dst.exists():
            shutil.rmtree(dst)
        dst.mkdir(parents=True)
        for name in ("validation.json", "repairs.jsonl", "second_solution.patch"):
            if (src / name).exists():
                shutil.copy(src / name, dst / name)
        if (src / "harbor").exists():
            shutil.copytree(src / "harbor", dst / "harbor")
    for name in ("run.json", "summary.json", "selection.json", "ideas.json", "prepare.json"):
        if (run / name).exists():
            shutil.copy(run / name, ev / name)
    for name in ("calibration.json", "canary.json"):
        if (run / name).exists():
            shutil.copy(run / name, ev / name)
    failures = []
    for t in summary["tasks"]:
        if not t["ok"]:
            rp = run / "tasks" / t["id"] / "repairs.jsonl"
            failures.append({**t, "repair_log": [json.loads(x) for x in rp.read_text().splitlines()] if rp.exists() else []})
    (ev / "failures.json").write_text(json.dumps(failures, indent=1, ensure_ascii=False) + "\n")
    return accepted


def tree_hashes(root: Path) -> dict[str, str]:
    import hashlib

    out = {}
    for p in sorted(x for x in root.rglob("*") if x.is_file()):
        out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
    return out
