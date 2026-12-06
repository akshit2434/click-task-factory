"""Stage 2: ask for candidate features, grounded in the committed issue snapshot and seeds."""
from __future__ import annotations

import json
from pathlib import Path

from . import config
from .ctx import Ctx
from .models import Ideas
from .prepare import jenv

PROMPTS = Path(__file__).parent / "prompts"


def prompts_env():
    from jinja2 import Environment, FileSystemLoader, StrictUndefined

    return Environment(loader=FileSystemLoader(PROMPTS), undefined=StrictUndefined,
                       keep_trailing_newline=True, trim_blocks=False)


def system_prompt() -> str:
    return (PROMPTS / "system_common.md").read_text()


def render(name: str, **kw) -> str:
    return prompts_env().get_template(name).render(**kw)


def ideate(ctx: Ctx, n: int = 30) -> Ideas:
    with ctx.stage("ideate"):
        seeds = json.loads((config.DATA_DIR / "seeds.json").read_text())
        snap = json.loads((config.DATA_DIR / "issues-snapshot.json").read_text())
        prep = ctx.load("prepare.json")
        api = ctx.load("api_index.json")
        issues = [i for i in snap["issues"] if i["plus_one"] >= 1 or i["comments"] >= 2][:70]
        user = render(
            "ideate.md.j2", n=n, categories=config.CATEGORIES, seeds=seeds["seeds"],
            rejected=seeds["rejected_or_addon"], upstream=seeds["already_upstream"],
            in_flight=seeds["in_flight"], modules="\n".join(prep["module_line_counts"]),
            issues=issues, api_names=", ".join(api["click"].keys()),
        )
        ideas = ctx.llm.complete(
            label="ideate", model=config.OPUS, system=system_prompt(), user=user,
            schema=Ideas, effort="medium", max_tokens=24000,
        )
        ctx.save("ideas.json", ideas)
        ctx.say(f"{len(ideas.candidates)} candidates")
        return ideas
