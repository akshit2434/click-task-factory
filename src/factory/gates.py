"""Validation gates. Each returns a Gate with a pass flag, a short reason and raw data."""
from __future__ import annotations

import shutil
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from . import config, docker_env, harbor_run
from .agent import run_agent
from .checks import click_names_used, leak_check, name_check, patch_files, patch_shape
from .ctx import Ctx
from .docker_env import Box
from .ideate import render, system_prompt
from .models import Adjudication, Breakers, JudgeVerdict, SpecDoc, SurvivorTriage
from .mutate import added_lines, make_mutants


@dataclass
class Gate:
    name: str
    passed: bool
    detail: str = ""
    data: dict[str, Any] = field(default_factory=dict)

    def dump(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class State:
    """Everything known about one task while it is being built."""

    cand: Any
    spec: SpecDoc
    patch: str
    test_code: str
    feature_file: str
    tdir: Path
    f2p: list[str] = field(default_factory=list)
    p2p: list[str] = field(default_factory=list)

    @property
    def patch_path(self) -> Path:
        return self.tdir / "solution" / "solution.patch"


def short_fail_text(tail: str, limit: int = 3500) -> str:
    """Keep the failure sections of a pytest log; drop timings so replay hashes stay stable."""
    import re

    if "= FAILURES =" in tail:
        tail = tail[tail.index("= FAILURES ="):]
    tail = "\n".join(ln for ln in tail.splitlines() if not re.fullmatch(r"[.sxXFE]+\s*(\[\s*\d+%\])?", ln.strip()))
    t = re.sub(r"\bin \d+\.\d+s\b", "", tail)
    t = re.sub(r"0x[0-9a-f]{6,}", "0x", t)
    t = re.sub(r"/tmp/pytest-of-\w+/pytest-\d+/", "/tmp/pytest/", t)
    return t[-limit:]


# ---------------------------------------------------------------- static gates

def gate_patch_shape(st: State) -> Gate:
    shape = patch_shape(st.patch)
    soft = []
    if not shape["has_changelog"]:
        soft.append("no CHANGES.md entry")
    if not shape["has_docs"]:
        soft.append("no docs change")
    return Gate("patch_shape", not shape["problems"], "; ".join(shape["problems"]),
                {**shape, "soft_warnings": soft})


def gate_names(st: State, api_text: str) -> Gate:
    bad = name_check(st.test_code, st.spec.instruction_md, api_text)
    return Gate("name_check", not bad,
                f"names used by tests but neither in the spec nor in the base API: {bad}" if bad else "",
                {"used": sorted(click_names_used(st.test_code)), "violations": bad})


def gate_leak(st: State, api_text: str) -> Gate:
    leaks = leak_check(st.patch, st.spec.instruction_md, st.spec.public_names, api_text)
    return Gate("leak_check", not leaks, "; ".join(leaks[:5]), {"leaks": leaks})


# ---------------------------------------------------------------- test lists

def gate_lists(ctx: Ctx, st: State, stable_ids: list[str], repeats: int) -> Gate:
    """Fail-to-pass rule and stable pass-to-pass list, from repeated runs in the task image."""
    tdir, file = st.tdir, st.feature_file
    target = f"tests/{file}"
    base_runs, patched_runs, tails = [], [], []
    last_tail = ""
    for _ in range(repeats):
        rep, tail = docker_env.run_pytest(tdir, feature_file=file, targets=target)
        base_runs.append(rep)
    for _ in range(repeats):
        rep, tail = docker_env.run_pytest(tdir, patch=st.patch_path, feature_file=file)
        if not rep:
            return Gate("fail_to_pass", False,
                        "no test report with the patch applied (patch does not apply, or the "
                        "test file cannot be collected): " + short_fail_text(tail), {})
        patched_runs.append(rep)
        tails.append(tail)
        last_tail = tail
    feat_ids = sorted({n for r in patched_runs for n in r if n.startswith(target + "::")})
    feat_pass = [n for n in feat_ids if all(r.get(n) == "passed" for r in patched_runs)]
    feat_fail_patched = [n for n in feat_ids if n not in feat_pass]
    passes_at_base = sorted(n for n in feat_pass if any(r.get(n) == "passed" for r in base_runs))
    # A feature test that passes with and without the patch checks that old behaviour is unchanged.
    # It is kept as a pass-to-pass guard when it passed in every run; a mixed result is flaky.
    guards = [n for n in passes_at_base if all(r.get(n) == "passed" for r in base_runs)]
    flaky = [n for n in passes_at_base if n not in guards]
    f2p = [n for n in feat_pass if n not in passes_at_base]
    reg = [n for n in stable_ids if not all(r.get(n) == "passed" for r in patched_runs)]
    data = {"feature_tests": len(feat_ids), "f2p": len(f2p), "unchanged_behaviour_guards": guards, "flaky_at_base": flaky,
            "failed_with_patch": feat_fail_patched, "regressions": reg[:50],
            "regression_count": len(reg), "base_runs": repeats, "patched_runs": repeats}
    if reg:
        bad_run = next((i for i, r in enumerate(patched_runs) if r.get(reg[0]) != "passed"), 0)
        return Gate("fail_to_pass", False,
                    f"the reference patch breaks {len(reg)} existing tests, e.g. {reg[:5]}\n"
                    + short_fail_text(tails[bad_run]), data)
    if feat_fail_patched:
        return Gate("fail_to_pass", False,
                    f"{len(feat_fail_patched)} feature tests fail with the reference patch: "
                    f"{feat_fail_patched[:8]}\n" + short_fail_text(last_tail), data)
    if flaky:
        return Gate("fail_to_pass", False,
                    f"{len(flaky)} feature tests pass in some runs without the patch (flaky): {flaky[:8]}",
                    {**data, "f2p_ids": f2p})
    if len(f2p) < 8:
        return Gate("fail_to_pass", False,
                    f"only {len(f2p)} feature tests fail without the patch and pass with it; need at least 8. "
                    f"{len(guards)} tests passed without the patch too and only guard old behaviour.", data)
    st.f2p, st.p2p = f2p, sorted(set(stable_ids) | set(guards))
    return Gate("fail_to_pass", True,
                f"{len(f2p)} fail-to-pass, {len(st.p2p)} pass-to-pass ({len(guards)} of them new guards)",
                {**data, "f2p_ids": f2p})


# ---------------------------------------------------------------- harbor

def gate_harbor(ctx: Ctx, st: State, repeats: int, tag: str) -> Gate:
    out = ctx.path("raw", st.cand.id, f"harbor-{tag}", ".keep").parent
    nop = harbor_run.run_job(st.tdir, "nop", out / "nop", k=repeats)
    ora = harbor_run.run_job(st.tdir, "oracle", out / "oracle", k=repeats)
    logs = ctx.path("tasks", st.cand.id, "harbor", ".keep").parent
    for agent, job in (("nop", nop), ("oracle", ora)):
        for i, t in enumerate(job.trials):
            body = f"agent: {agent}\ntrial: {i + 1}\nreward: {t.reward}\nverifier: {t.verifier_log.strip()}\n"
            vd = job.job_dir / t.name / "verifier" if job.job_dir else None
            for name in ("pytest-feature.log", "pytest-existing.log"):
                if vd and (vd / name).exists():
                    body += f"\n--- end of {name} ---\n" + (vd / name).read_text(errors="replace")[-1500:]
            (logs / f"{agent}-{i + 1}.log").write_text(body)
    data = {"nop_rewards": nop.rewards, "oracle_rewards": ora.rewards, "k": repeats,
            "nop_errors": [t.error for t in nop.trials if t.error],
            "oracle_errors": [t.error for t in ora.trials if t.error]}
    infra = nop.ok is False or ora.ok is False or any(r is None for r in nop.rewards + ora.rewards)
    ok = (len(nop.rewards) == repeats and len(ora.rewards) == repeats
          and all(r == 0.0 for r in nop.rewards) and all(r == 1.0 for r in ora.rewards))
    detail = ""
    if not ok:
        detail = f"nop {nop.rewards}, oracle {ora.rewards}"
        if infra:
            detail += " (infrastructure error, not a task failure)"
            data["infra_error"] = True
        else:
            bad = [t for t in ora.trials if t.reward != 1.0]
            if bad:
                detail += "\noracle verifier: " + bad[0].verifier_log
    return Gate("harbor_nop_oracle", ok, detail, data)


def gate_lint(st: State) -> Gate:
    ok, findings = harbor_run.lint(st.tdir)
    return Gate("harbor_lint", ok, "; ".join(f"{f.get('rule')}: {f.get('message','')[:100]}" for f in findings),
                {"findings": findings, "ignored_rules": ["shared-verifier"]})


# ---------------------------------------------------------------- mutation and breakers

def _patched_box(st: State, name: str) -> Box:
    box = Box(name)
    box.start()
    box.put(st.patch_path, "/tmp/solution.patch")
    r = box.sh("cd /app && git apply /tmp/solution.patch")
    if not r.ok:
        box.stop()
        raise RuntimeError("cannot apply patch in box: " + r.text)
    box.put(st.tdir / "tests" / st.feature_file, f"/app/tests/{st.feature_file}")
    box.put(st.tdir / "tests" / "harbor_report.py", "/tmp/harbor_report.py")
    return box


def _feature_run(box: Box, feature_file: str) -> int:
    return box.sh(f"cd /app && timeout 120 pytest -x -q -p no:cacheprovider tests/{feature_file} "
                  f"> /tmp/m.log 2>&1", timeout=200).code


def gate_mutation(ctx: Ctx, st: State, limit: int = 60) -> tuple[Gate, list[dict]]:
    """Mutate the lines the patch added; the feature tests should fail on each mutant.

    Which mutants survive can differ a little between two runs of the same inputs (event loops,
    timing). The outcome is stored by a hash of patch and tests and served on later runs, so a
    replay follows the same repair path. Delete the file in replay/gates/ to run it again.
    """
    from .llm import Cache, request_hash

    key = request_hash({"patch": st.patch, "tests": st.test_code, "file": st.feature_file,
                        "limit": limit, "v": 1})
    cache = Cache("gates")
    hit = cache.get(key)
    if hit is not None:
        return Gate("mutation", True, hit["detail"], hit["data"]), hit["results"]
    gate, results = _run_mutation(ctx, st, limit)
    if gate.passed:
        cache.put(key, {"key": key, "label": f"mutation:{st.cand.id}", "detail": gate.detail,
                        "data": gate.data, "results": results})
    return gate, results


def _run_mutation(ctx: Ctx, st: State, limit: int) -> tuple[Gate, list[dict]]:
    added = {p: ls for p, ls in added_lines(st.patch).items() if p.startswith("src/click/")
             and p.endswith(".py")}
    box = _patched_box(st, f"factory-mut-{st.cand.id[:30]}")
    try:
        if _feature_run(box, st.feature_file) != 0:
            return Gate("mutation", False, "feature tests do not pass on the patched box", {}), []
        mutants = []
        for path, lines in added.items():
            original = box.read(f"/app/{path}")
            for m in make_mutants(path, original, lines, limit=10_000, seed=st.cand.id):
                mutants.append((m, original))
        if len(mutants) > limit:  # deterministic sample across all files
            import random

            mutants = sorted(random.Random(st.cand.id).sample(mutants, limit),
                             key=lambda x: (x[0].file, x[0].line, x[0].id))
        results: list[dict] = []
        tmp = Path(tempfile.mkdtemp(prefix="mut-"))
        try:
            for m, original in mutants:
                f = tmp / "mut.py"
                f.write_text(m.source)
                box.put(f, f"/app/{m.file}")
                code = _feature_run(box, st.feature_file)
                results.append({"id": m.id, "file": m.file, "line": m.line, "kind": m.kind,
                                "before": m.before, "after": m.after, "killed": code != 0})
                orig = tmp / "orig.py"
                orig.write_text(original)
                box.put(orig, f"/app/{m.file}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    finally:
        box.stop()
    killed = sum(r["killed"] for r in results)
    total = len(results)
    score = round(killed / total, 3) if total else None
    return Gate("mutation", True, f"{killed}/{total} killed",
                {"killed": killed, "total": total, "score": score,
                 "survivors": [r for r in results if not r["killed"]]}), results


def triage_survivors(ctx: Ctx, st: State, survivors: list[dict], tag: str) -> list[dict]:
    if not survivors:
        return []
    user = render("survivors.md.j2", spec=st.spec.instruction_md, survivors=survivors)
    tri = ctx.llm.complete(label=f"survivors:{st.cand.id}:{tag}", model=config.HAIKU,
                           system=system_prompt(), user=user, schema=SurvivorTriage,
                           effort="low", max_tokens=4000)
    by_idx = {v.index: v for v in tri.items}
    out = []
    for i, s in enumerate(survivors):
        v = by_idx.get(i)
        out.append({**s, "verdict": v.verdict if v else "unknown", "behaviour": v.behaviour if v else ""})
    return out


def gate_breakers(ctx: Ctx, st: State, n: int = 4, tag: str = "a0") -> Gate:
    box = _patched_box(st, f"factory-brk-{st.cand.id[:30]}")
    try:
        files = {p: box.read(f"/app/{p}") for p in patch_files(st.patch)
                 if p.startswith("src/click/") and p.endswith(".py")}
        retry = ""
        valid: list[dict] = []
        for attempt in range(3):
            user = render("breakers.md.j2", n=n, spec=st.spec.instruction_md,
                          requirements=st.spec.requirements, files=files, retry=retry)
            br = ctx.llm.complete(label=f"breakers:{st.cand.id}:{tag}:{attempt}", model=config.STAGE_MODELS["breakers"],
                                  system=system_prompt(), user=user, schema=Breakers, effort="medium",
                                  max_tokens=8000)
            problems = []
            for b in br.breakers:
                text = files.get(b.file)
                if text is None:
                    problems.append(f"{b.name}: file {b.file} is not one of the solution files")
                elif text.count(b.old) != 1:
                    problems.append(f"{b.name}: `old` occurs {text.count(b.old)} times, need exactly 1; "
                                    "copy a longer exact piece of text so that it is unique")
                elif b.old == b.new:
                    problems.append(f"{b.name}: no change")
                elif all((b.file, b.old) != (v["file"], v["old"]) for v in valid):
                    valid.append(b.model_dump())
            if len(valid) >= 3:
                break
            retry = "\n".join(problems) + f"\nYou already have {len(valid)} valid breakers; write more."
        results = []
        tmp = Path(tempfile.mkdtemp(prefix="brk-"))
        try:
            for b in valid:
                orig = files[b["file"]]
                f = tmp / "b.py"
                f.write_text(orig.replace(b["old"], b["new"], 1))
                box.put(f, f"/app/{b['file']}")
                import_ok = box.sh("cd /app && python -c 'import click'").ok
                code = _feature_run(box, st.feature_file)
                results.append({**{k: b[k] for k in ("name", "violates", "description", "file")},
                                "imports": import_ok, "caught": code != 0})
                o = tmp / "o.py"
                o.write_text(orig)
                box.put(o, f"/app/{b['file']}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    finally:
        box.stop()
    caught = [r for r in results if r["caught"] and r["imports"]]
    missed = [r for r in results if not r["caught"]]
    ok = len(results) >= 3 and not missed and len(caught) == len(results)
    detail = ""
    tooling = len(results) < 3
    if tooling:
        detail = f"only {len(results)} valid breakers"
    if missed:
        detail = "wrong versions that the tests do not catch: " + "; ".join(
            f"{m['violates']}: {m['description']}" for m in missed)
    return Gate("breakers", ok, detail, {"results": results, "caught": len(caught), "total": len(results),
                                         "tooling_failure": tooling})


# ---------------------------------------------------------------- second solution

def gate_second_solution(ctx: Ctx, st: State, tag: str = "a0") -> tuple[Gate, str]:
    from .ideate import render as r

    prompt = r("second.md.j2", spec=st.spec.instruction_md)
    if tag != "r0":
        prompt += f"\n(Run id {tag}.)\n"
    res = run_agent(ctx, label=f"second:{st.cand.id}:{tag}", prompt=prompt, name=f"{st.cand.id}-second",
                    model=config.STAGE_MODELS["second_first" if tag == "r0" else "second_retry"])
    shape = patch_shape(res.diff)
    if shape["problems"]:
        return Gate("second_solution", False, "second solution unusable: " + "; ".join(shape["problems"]),
                    {"cost_usd": res.cost_usd, "turns": res.turns}), res.diff
    work = ctx.path("raw", st.cand.id, f"second-{tag}", "task", ".keep").parent
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(st.tdir, work)
    (work / "solution" / "solution.patch").write_text(res.diff)
    job = harbor_run.run_job(work, "oracle", ctx.path("raw", st.cand.id, f"second-{tag}", "out", ".keep").parent, k=1)
    reward = job.rewards[0] if job.rewards else None
    data = {"reward": reward, "cost_usd": res.cost_usd, "turns": res.turns,
            "files": shape["files"], "lines_added": shape["lines_added"]}
    if reward == 1.0:
        return Gate("second_solution", True, "independent solution passes all tests", data), res.diff
    failing = []
    if job.trials:
        rep = job.trials[0].report
        failing = [n for n in st.f2p + st.p2p if rep.get(n) != "passed"]
    data["failing_ids"] = failing[:40]
    detail = f"reward {reward}; failing tests: {failing[:10]}"
    if reward is None:
        detail += " (infrastructure error)"
        data["infra_error"] = True
    return Gate("second_solution", False, detail, data), res.diff


# ---------------------------------------------------------------- judges

def gate_judges(ctx: Ctx, st: State, tag: str = "a0") -> Gate:
    user = render("judge.md.j2", spec=st.spec.instruction_md, requirements=st.spec.requirements,
                  tests=st.test_code)
    verdicts = {}
    for who, model in (("opus", config.STAGE_MODELS["judge_a"]), ("sonnet", config.STAGE_MODELS["judge_b"])):
        v = ctx.llm.complete(label=f"judge-{who}:{st.cand.id}:{tag}", model=model,
                             system=system_prompt(), user=user, schema=JudgeVerdict,
                             effort="medium", max_tokens=6000)
        verdicts[who] = v.model_dump()
    both_over = all(v["overspecification"] >= 3 for v in verdicts.values())
    both_under = all(v["underspecification"] >= 3 for v in verdicts.values())
    uncovered = sorted(set(verdicts["opus"]["uncovered_requirements"])
                       & set(verdicts["sonnet"]["uncovered_requirements"]))
    problems = []
    if both_over:
        problems.append("both judges flag overspecified tests: " + "; ".join(
            sorted(set(verdicts["opus"]["open_tests"]) | set(verdicts["sonnet"]["open_tests"]))[:6]))
    if both_under:
        problems.append("both judges flag an underspecified spec")
    if uncovered:
        problems.append(f"requirements with no test (both judges agree): {uncovered}")
    return Gate("alignment_judges", not problems, "; ".join(problems), {"verdicts": verdicts})


def adjudicate(ctx: Ctx, st: State, failures: str, tag: str) -> Adjudication:
    user = render("adjudicate.md.j2", spec=st.spec.instruction_md, failures=failures,
                  tests=st.test_code, patch=st.patch)
    return ctx.llm.complete(label=f"adjudicate:{st.cand.id}:{tag}", model=config.OPUS,
                            system=system_prompt(), user=user, schema=Adjudication,
                            effort="medium", max_tokens=4000)
