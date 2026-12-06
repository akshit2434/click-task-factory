"""Stages 5 to 8 for one task: build it, validate it, repair it (at most 3 times), report."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from . import gates as G
from .ctx import Ctx
from .models import Candidate
from .package import assemble
from .spec import gen_patch, gen_spec, gen_tests, test_filename


@dataclass
class Outcome:
    id: str
    ok: bool
    gates: dict[str, Any] = field(default_factory=dict)
    repairs: list[dict[str, Any]] = field(default_factory=list)
    failure: str = ""
    cost_usd: float = 0.0
    state: G.State | None = None


def task_cost(ctx: Ctx, tid: str) -> float:
    return round(sum(c["cost_usd"] for c in ctx.log.calls
                     if not c.get("replayed") and (f":{tid}:" in c["label"] or c["label"].endswith(f":{tid}"))), 4)


def build_task(ctx: Ctx, cand: Candidate, stable_ids: list[str], api_text: str,
               max_repairs: int = 3) -> Outcome:
    tid = cand.id
    feature_file = test_filename(tid)
    out = Outcome(tid, False)
    tdir = ctx.task_dir(tid) / "task"
    ctx.say(f"[bold]task {tid}[/]")

    # --- first versions
    spec = gen_spec(ctx, cand)
    patch_res = gen_patch(ctx, cand, spec.instruction_md)
    tests = gen_tests(ctx, cand, spec)
    st = G.State(cand, spec, patch_res.diff, tests.code, feature_file, tdir)
    out.state = st

    def write() -> None:
        assemble(tdir, cand=cand, instruction_md=st.spec.instruction_md, patch=st.patch,
                 feature_file=feature_file, test_code=st.test_code, f2p=st.f2p, p2p=st.p2p)

    def log_repair(gate: G.Gate, blame: str, action: str, note: str = "") -> None:
        rec = {"n": len(out.repairs) + 1, "gate": gate.name, "failure": gate.detail[:700],
               "blame": blame, "action": action, "note": note}
        out.repairs.append(rec)
        ctx.say(f"  repair {rec['n']}: {gate.name} -> {action} ({blame})")
        ctx.path("tasks", tid, "repairs.jsonl").open("a").write(json.dumps(rec) + "\n")

    def regen_tests(feedback: str) -> None:
        n = len(out.repairs)
        t = gen_tests(ctx, cand, st.spec, feedback=feedback, previous=st.test_code, tag=f"r{n}")
        st.test_code = t.code

    def regen_patch(feedback: str) -> None:
        n = len(out.repairs)
        st.patch = gen_patch(ctx, cand, st.spec.instruction_md, feedback=feedback, tag=f"r{n}").diff

    def regen_spec(feedback: str, redo_all: bool = False) -> None:
        n = len(out.repairs)
        st.spec = gen_spec(ctx, cand, feedback=feedback, previous=st.spec.instruction_md, tag=f"r{n}")
        if redo_all:
            regen_patch("")
            st.test_code = gen_tests(ctx, cand, st.spec, tag=f"r{n}b").code

    mutation_repaired = False
    harbor_retries = 0
    infra_note = 0
    while True:
        st.f2p, st.p2p = [], []
        write()
        results: dict[str, G.Gate] = {}
        failed: G.Gate | None = None

        def check(gate: G.Gate) -> bool:
            nonlocal failed
            results[gate.name] = gate  # noqa: B023
            ctx.say(f"  {'ok  ' if gate.passed else 'FAIL'} {gate.name} {gate.detail[:120]}")
            if not gate.passed:
                failed = gate
            return gate.passed

        steps = [
            lambda: G.gate_patch_shape(st),
            lambda: G.gate_names(st, api_text),
            lambda: G.gate_leak(st, api_text),
            lambda: G.gate_lists(ctx, st, stable_ids, ctx.repeats),
        ]
        for s in steps:
            if not check(s()):
                break
        if failed is None:
            write()
            lint = G.gate_lint(st)
            if not check(lint):
                out.failure = "harbor lint: " + lint.detail
                break
        if failed is None:
            hg = G.gate_harbor(ctx, st, ctx.repeats, tag=f"r{len(out.repairs)}")
            if not hg.passed and hg.data.get("infra_error") and harbor_retries < 2:
                harbor_retries += 1
                ctx.say("  harbor infrastructure error; retrying (not counted as a repair)")
                hg = G.gate_harbor(ctx, st, ctx.repeats, tag=f"r{len(out.repairs)}x{harbor_retries}")
            check(hg)
        if failed is None:
            mg, _ = G.gate_mutation(ctx, st)
            tri = G.triage_survivors(ctx, st, mg.data.get("survivors", []), f"r{len(out.repairs)}")
            mg.data["survivors"] = tri
            mg.data["stated_gaps"] = [t["behaviour"] for t in tri if t["verdict"] == "stated"]
            results["mutation"] = mg
            ctx.say(f"  info mutation {mg.detail}; survivors stated/equiv/unstated: "
                    f"{sum(t['verdict']=='stated' for t in tri)}/{sum(t['verdict']=='equivalent' for t in tri)}"
                    f"/{sum(t['verdict']=='unstated' for t in tri)}")
            gaps = mg.data["stated_gaps"]
            if gaps and not mutation_repaired and len(out.repairs) < max_repairs:
                mutation_repaired = True
                failed = G.Gate("mutation_gaps", False, "behaviours the spec states but no test checks: "
                                + " | ".join(sorted(gaps)), {})
                results["mutation_gaps"] = failed
        if failed is None:
            check(G.gate_breakers(ctx, st, tag=f"r{len(out.repairs)}"))
        if failed is None:
            sg, second_diff = G.gate_second_solution(ctx, st, tag=f"r{len(out.repairs)}")
            sg.data["patch_lines"] = len(second_diff.splitlines())
            ctx.path("tasks", tid, "second_solution.patch").write_text(second_diff)
            if not sg.passed and sg.data.get("infra_error") and infra_note < 1:
                infra_note += 1
                sg, second_diff = G.gate_second_solution(ctx, st, tag=f"r{len(out.repairs)}x")
            check(sg)
        if failed is None:
            check(G.gate_judges(ctx, st, tag=f"r{len(out.repairs)}"))

        out.gates = {k: v.dump() for k, v in results.items()}
        ctx.save(f"tasks/{tid}/validation.json", {"gates": out.gates, "repairs": out.repairs})
        if failed is None:
            out.ok = True
            break
        if len(out.repairs) >= max_repairs:
            out.failure = f"{failed.name}: {failed.detail[:300]}"
            break
        route(ctx, st, failed, out, log_repair, regen_tests, regen_patch, regen_spec)
        if not out.repairs or out.failure:
            break
    out.cost_usd = task_cost(ctx, tid)
    return out


def route(ctx, st, failed, out, log_repair, regen_tests, regen_patch, regen_spec) -> None:
    """Send the failure back to the stage that caused it."""
    name, detail = failed.name, failed.detail
    n = len(out.repairs)
    if name == "patch_shape":
        log_repair(failed, "patch", "rewrite patch")
        regen_patch(detail)
    elif name == "name_check":
        log_repair(failed, "test", "rewrite tests")
        regen_tests("Your tests use click names that the request does not state and that are not in the "
                    "public API listing: " + ", ".join(failed.data["violations"])
                    + ". Remove them or use only names from the request.")
    elif name == "leak_check":
        log_repair(failed, "spec", "reword spec")
        regen_spec("The text must not contain these things from the implementation: " + detail
                   + ". State the end state in public terms instead.")
    elif name == "fail_to_pass":
        d = failed.data
        if d.get("passed_at_base_dropped") and not d.get("failed_with_patch") and not d.get("regression_count"):
            log_repair(failed, "test", "rewrite tests")
            regen_tests("These tests already pass on click 8.5.1 without the feature, so they do not test "
                        "it: " + ", ".join(d["passed_at_base_dropped"][:10])
                        + ". Rewrite them so that they check new behaviour, or remove them.")
        elif d.get("f2p", 99) < 8 and not d.get("failed_with_patch") and not d.get("regression_count"):
            log_repair(failed, "test", "rewrite tests")
            regen_tests(detail + ". Write more focused tests for the requirements.")
        elif not d:
            log_repair(failed, "patch", "rewrite patch")
            regen_patch(detail)
        else:
            adj = G.adjudicate(ctx, st, detail, f"r{n}")
            log_repair(failed, adj.blame, {"test": "rewrite tests", "patch": "rewrite patch",
                                           "spec": "revise spec, patch and tests"}[adj.blame], adj.reasoning[:400])
            if adj.blame == "test":
                regen_tests(f"Failing output with the correct solution:\n{detail}\nReview: {adj.fix}")
            elif adj.blame == "patch":
                regen_patch(f"A hidden test fails.\n{detail}\nWhat is missing: {adj.fix}")
            else:
                regen_spec(f"The text left a point open. {adj.fix}", redo_all=True)
    elif name == "harbor_nop_oracle":
        # the lists gate passed but Harbor disagrees: treat as a test list problem
        log_repair(failed, "test", "rewrite tests", "harbor result differs from direct run")
        regen_tests(detail)
    elif name == "breakers" and failed.data.get("tooling_failure"):
        out.failure = "breakers: could not write 3 valid wrong versions (tooling failure, not a test problem)"
    elif name in ("mutation_gaps", "breakers"):
        log_repair(failed, "test", "rewrite tests")
        regen_tests("The tests are too weak: " + detail + ". Add focused tests for these behaviours.")
    elif name == "second_solution":
        adj = G.adjudicate(ctx, st, "A second, independent solution written from the request alone "
                           f"fails these tests: {failed.data.get('failing_ids')}.\n{detail}", f"r{n}")
        log_repair(failed, adj.blame, {"test": "rewrite tests", "patch": "ask for another independent solution",
                                       "spec": "revise spec, patch and tests"}[adj.blame], adj.reasoning[:400])
        if adj.blame == "patch":
            # the independent solution is at fault, the task is fine: ask for another sample
            out.repairs[-1]["action"] = "ask for another independent solution"
        elif adj.blame == "test":
            regen_tests(f"A correct independent solution fails these tests. {adj.fix}")
        else:
            regen_spec(f"The text left a point open. {adj.fix}", redo_all=True)
    elif name == "alignment_judges":
        log_repair(failed, "test", "rewrite tests")
        regen_tests("Reviewers found: " + detail + ". Remove or loosen tests that rely on unstated behaviour "
                    "and add tests for uncovered requirements.")
    else:
        out.failure = f"{name}: {detail[:300]}"
