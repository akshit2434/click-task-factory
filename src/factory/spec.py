"""Stages 4 to 6: spec (Opus), reference patch (Claude Code), hidden tests (Sonnet)."""
from __future__ import annotations

import re
from pathlib import Path

from . import config
from .agent import AgentResult, run_agent
from .ctx import Ctx
from .ideate import render, system_prompt
from .models import Candidate, SpecDoc, TestDoc
from .sh import run


def base_sources(ctx: Ctx) -> Path:
    """Copy src/click and the head of one test file out of the base image (once per run)."""
    dst = ctx.path("prep", "base-src", ".keep").parent
    if (dst / "click").exists():
        return dst
    r = run(["docker", "create", config.IMAGE_NAME])
    cid = r.out.strip()
    try:
        for src, to in (("/app/src/click", dst / "click"), ("/app/tests/test_basic.py", dst / "test_basic.py")):
            c = run(["docker", "cp", f"{cid}:{src}", str(to)])
            if not c.ok:
                raise RuntimeError(c.text)
    finally:
        run(["docker", "rm", "-f", cid])
    return dst


def test_filename(cid: str) -> str:
    return "test_" + re.sub(r"[^a-z0-9]+", "_", cid.lower()).strip("_") + ".py"


def gen_spec(ctx: Ctx, c: Candidate, feedback: str = "", previous: str = "",
             tag: str = "a0") -> SpecDoc:
    src = base_sources(ctx)
    sources = {}
    for m in dict.fromkeys(x.split("/")[-1] for x in c.modules):
        p = src / "click" / m
        if p.exists():
            sources[m] = p.read_text()
    user = render("spec.md.j2", c=c, sources=sources, feedback=feedback, previous=previous)
    return ctx.llm.complete(
        label=f"spec:{c.id}:{tag}", model=config.OPUS, system=system_prompt(), user=user,
        schema=SpecDoc, effort="medium", max_tokens=12000,
    )


def gen_patch(ctx: Ctx, c: Candidate, spec_md: str, feedback: str = "", tag: str = "a0") -> AgentResult:
    prompt = render("patch.md.j2", spec=spec_md, feedback=feedback)
    hard = c.difficulty >= config.HARD_DIFFICULTY or tag != "a0"
    model = config.STAGE_MODELS["patch_hard_or_repair" if hard else "patch_first"]
    return run_agent(ctx, label=f"patch:{c.id}:{tag}", prompt=prompt, name=f"{c.id}-patch", model=model)


def gen_tests(ctx: Ctx, c: Candidate, spec: SpecDoc, feedback: str = "", previous: str = "",
              tag: str = "a0") -> TestDoc:
    src = base_sources(ctx)
    style = "\n".join((src / "test_basic.py").read_text().splitlines()[:70])
    api = (ctx.path("api_index.md")).read_text()
    user = render(
        "tests.md.j2", spec=spec.instruction_md, requirements=spec.requirements,
        filename=test_filename(c.id), api=api, style=style, feedback=feedback, previous=previous,
    )
    return ctx.llm.complete(
        label=f"tests:{c.id}:{tag}", model=config.STAGE_MODELS["tests"], system=system_prompt(), user=user,
        schema=TestDoc, effort="medium", max_tokens=16000,
    )
