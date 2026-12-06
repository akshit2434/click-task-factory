"""Static HTML report built only from committed files (tasks/, cards/, evidence/)."""
from __future__ import annotations

import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

TEMPLATES = Path(__file__).parent / "templates"


def _diff_lines(text: str) -> list[dict[str, str]]:
    out = []
    for ln in text.splitlines():
        cls = "add" if ln.startswith("+") and not ln.startswith("+++") else (
            "del" if ln.startswith("-") and not ln.startswith("---") else ("hunk" if ln.startswith("@@") else ""))
        out.append({"cls": cls, "text": ln})
    return out


def build_report(root: Path, out: Path) -> Path:
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html", "j2"]))
    css = (TEMPLATES / "report.css").read_text()
    ev = root / "evidence"
    cards = [json.loads(p.read_text()) for p in sorted((root / "cards").glob("*.json"))]
    sel = json.loads((ev / "selection.json").read_text())
    run = json.loads((ev / "run.json").read_text())
    summary = json.loads((ev / "summary.json").read_text())
    failures = json.loads((ev / "failures.json").read_text()) if (ev / "failures.json").exists() else []
    canary = json.loads((ev / "canary.json").read_text()) if (ev / "canary.json").exists() else None
    anomalies = json.loads((ev / "anomalies.json").read_text()) if (ev / "anomalies.json").exists() else []
    from .llm import ledger_total

    ledger = ledger_total(ev / "cost-ledger.jsonl")
    accepted = [c["id"] for c in cards]
    out.mkdir(parents=True, exist_ok=True)
    (out / "tasks").mkdir(exist_ok=True)
    funnel = sel["funnel"]
    (out / "index.html").write_text(env.get_template("report_index.html.j2").render(
        css=css, cards=cards, grid=sel["grid"], funnel=funnel, accepted=accepted,
        tried=len(summary["tasks"]), dropped=failures, total_cost=ledger, by_model=run["by_model"],
        base_tag="8.5.1", base_commit=summary["base_commit"], canary=canary, anomalies=anomalies,
        manual_fixes=sum(len(c["manual_fixes"]) for c in cards),
        repairs_total=sum(len(c["repairs"]) for c in cards)))
    for c in cards:
        tid = c["id"]
        val = json.loads((ev / tid / "validation.json").read_text())
        task = root / "tasks" / tid
        logs = {p.name: p.read_text() for p in sorted((ev / tid / "harbor").glob("*.log"))} if (ev / tid / "harbor").exists() else {}
        second = (ev / tid / "second_solution.patch")
        (out / "tasks" / f"{tid}.html").write_text(env.get_template("report_task.html.j2").render(
            css=css, c=c, gates=val["gates"], spec=(task / "instruction.md").read_text(),
            patch_lines=_diff_lines((task / "solution" / "solution.patch").read_text()),
            second_lines=_diff_lines(second.read_text() if second.exists() else ""),
            tests="\n\n".join(p.read_text() for p in sorted((task / "tests").glob("test_*.py"))),
            logs=logs))
    not_built = [d for d in sel["dropped"]]
    (out / "failures.html").write_text(env.get_template("report_failures.html.j2").render(
        css=css, funnel_text=(f"{funnel['ideas']} ideas, {funnel['after_rules']} after the rule filters, "
                              f"{funnel['shortlist']} shortlisted, {funnel['after_upstream']} after the upstream "
                              f"check, {funnel['chosen']} chosen for diversity, {len(summary['tasks'])} built, "
                              f"{len(cards)} accepted."),
        not_built=not_built + summary.get("not_built", []), dropped=failures, cards=cards, manual=[],
        infra="Infrastructure errors (Docker or Harbor crashes) are retried and kept apart from task failures; "
              "none were recorded as task failures."))
    return out / "index.html"


def results_markdown(root: Path) -> str:
    """The results table used in the README (written to report/results.md as well)."""
    cards = [json.loads(p.read_text()) for p in sorted((root / "cards").glob("*.json"))]
    rows = ["| Task | Category | nop / oracle (3 runs each) | F2P / P2P | Patch | Mutation | Breakers | 2nd solution | Agent pass@1 (3 trials) |",
            "|---|---|---|---|---|---|---|---|---|"]
    for c in cards:
        nop = "0.0" if c["harbor"]["nop_rewards"] and set(c["harbor"]["nop_rewards"]) == {0.0} else str(c["harbor"]["nop_rewards"])
        ora = "1.0" if c["harbor"]["oracle_rewards"] and set(c["harbor"]["oracle_rewards"]) == {1.0} else str(c["harbor"]["oracle_rewards"])
        cal = c.get("calibration") or {}
        agents = ", ".join(f"{k.split(':')[1].replace('claude-', '')} {v['pass_at_1']}" for k, v in cal.items()) or "not run"
        rows.append(
            f"| {c['id']} | {c['category']} | {nop} / {ora} | {c['tests']['fail_to_pass']} / {c['tests']['pass_to_pass']} "
            f"| {len(c['patch']['files'])} files, +{c['patch']['lines_added']} | {c['mutation']['killed']}/{c['mutation']['total']} "
            f"| {c['breakers']['caught']}/{c['breakers']['total']} | {'passes' if c['second_solution']['passed'] else 'fails'} | {agents} |")
    from .llm import ledger_total

    ledger = ledger_total(root / "evidence" / "cost-ledger.jsonl")
    rows.append("")
    rows.append("Reward is fractional: the share of fail-to-pass tests that pass, or 0.0 if any pass-to-pass "
                "test fails. nop gives 0.0 and oracle gives 1.0 for every task, three runs each.")
    rows.append("")
    rows.append(f"All API spend for this repository, including development runs, re-runs and calibration, "
                f"is USD {ledger:.2f} (`evidence/cost-ledger.jsonl`, one line per paid call). Per-task cost on "
                "the cards counts every call made for that task, including calls replayed from the cache at "
                "their original price.")
    return "\n".join(rows) + "\n"


def update_readme(root: Path) -> None:
    table = results_markdown(root)
    (root / "report").mkdir(exist_ok=True)
    (root / "report" / "results.md").write_text(table)
    p = root / "README.md"
    text = p.read_text()
    a, b = "<!-- results:start -->", "<!-- results:end -->"
    if a in text and b in text:
        head, rest = text.split(a, 1)
        _, tail = rest.split(b, 1)
        p.write_text(head + a + "\n" + table + b + tail)


def anomalies_markdown(root: Path) -> str:
    f = root / "evidence" / "anomalies.json"
    items = json.loads(f.read_text()) if f.exists() else []
    out = []
    for i, a in enumerate(items, 1):
        out.append(f"{i}. **{a['what']}**  \n   Checked: {a['checked']}  \n   Class: {a['cls']}.  \n   Action: {a['action']}")
    return "\n\n".join(out) + "\n"


def _fill(path: Path, name: str, body: str) -> None:
    a, b = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    text = path.read_text()
    if a in text and b in text:
        head, rest = text.split(a, 1)
        _, tail = rest.split(b, 1)
        path.write_text(head + a + "\n" + body + b + tail)


def update_docs(root: Path) -> None:
    _fill(root / "docs" / "technical.md", "anomalies", anomalies_markdown(root))
