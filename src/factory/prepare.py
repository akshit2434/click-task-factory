"""Stage 1: build the base image, find the stable test pool, index the public API."""
from __future__ import annotations

import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from . import config, docker_env
from .ctx import Ctx
from .sh import run

TEMPLATES = Path(__file__).parent / "templates"


def jenv() -> Environment:
    return Environment(loader=FileSystemLoader(TEMPLATES), undefined=StrictUndefined,
                       keep_trailing_newline=True)


def render_dockerfile() -> str:
    return jenv().get_template("Dockerfile.j2").render(
        base_commit=config.BASE_COMMIT, pytest_version=config.PYTEST_VERSION)


API_SCRIPT = r'''
import click, inspect, json
from click import testing, shell_completion, formatting, exceptions, types, globals as cg

def sig(o):
    try:
        return str(inspect.signature(o))
    except (TypeError, ValueError):
        return ""

def first(o):
    d = inspect.getdoc(o) or ""
    return d.strip().split("\n")[0][:140]

def describe(o):
    rec = {"kind": "class" if inspect.isclass(o) else ("function" if callable(o) else "value"),
           "signature": sig(o.__init__ if inspect.isclass(o) else o) if callable(o) else "",
           "doc": first(o)}
    if inspect.isclass(o):
        rec["bases"] = [b.__name__ for b in o.__mro__[1:] if b is not object]
        rec["members"] = {}
        for n, m in inspect.getmembers(o):
            if n.startswith("_"):
                continue
            if callable(m):
                rec["members"][n] = sig(m)
            elif not inspect.isclass(m):
                rec["members"][n] = "attribute"
    return rec

out = {"click": {}, "extra": {}}
for n in sorted(dir(click)):
    if n.startswith("_") or inspect.ismodule(getattr(click, n)):
        continue
    out["click"][n] = describe(getattr(click, n))
for mod in (testing, shell_completion, formatting, exceptions, types):
    for n in sorted(dir(mod)):
        o = getattr(mod, n)
        if n.startswith("_") or inspect.ismodule(o):
            continue
        if getattr(o, "__module__", "") == mod.__name__ and (inspect.isclass(o) or callable(o)):
            out["extra"][mod.__name__ + "." + n] = describe(o)
print(json.dumps(out))
'''


DETAILED = {"Command", "Group", "Context", "Option", "Argument", "Parameter", "ParamType",
            "Choice", "CliRunner", "Result", "CompletionItem", "HelpFormatter", "ClickException"}


def render_api_markdown(api: dict) -> str:
    lines = ["# Public API of click 8.5.1 (names, signatures, one-line docs)", ""]
    for section, title in (("click", "## Names in `click`"), ("extra", "## Other public modules")):
        lines += [title, ""]
        for name, rec in api[section].items():
            head = f"- `{name}{rec['signature'] if rec['kind'] != 'value' else ''}`"
            if rec["kind"] == "class" and rec.get("bases"):
                head += f" (class, bases: {', '.join(rec['bases'])})"
            lines.append(head + (f": {rec['doc']}" if rec["doc"] else ""))
            if rec["kind"] == "class":
                detailed = name.split(".")[-1] in DETAILED
                members = [
                    (f"{k}{v}" if detailed and v != "attribute" else (k + "()" if v != "attribute" else k))
                    for k, v in rec["members"].items()
                ]
                if members:
                    lines.append("  - members: " + "; ".join(members))
        lines.append("")
    return "\n".join(lines)


def prepare(ctx: Ctx) -> dict:
    with ctx.stage("prepare"):
        env_dir = ctx.path("prep", "environment", "Dockerfile").parent
        (env_dir / "Dockerfile").write_text(render_dockerfile())
        ctx.say("building base image (about a minute the first time)")
        r = docker_env.build_image(env_dir)
        if not r.ok:
            raise RuntimeError("docker build failed:\n" + r.text[-2000:])
        tests_dir = ctx.path("prep", "tests", "harbor_report.py").parent
        (tests_dir / "harbor_report.py").write_text((TEMPLATES / "harbor_report.py").read_text())

        # Is the commit really what we say it is?
        head = run(["docker", "run", "--rm", config.IMAGE_NAME, "git", "rev-parse", "HEAD"])
        if head.out.strip() != config.BASE_COMMIT:
            raise RuntimeError(f"image is at {head.out.strip()}, expected {config.BASE_COMMIT}")

        runs: list[dict[str, str]] = []
        for i in range(ctx.repeats):
            ctx.say(f"suite run {i + 1}/{ctx.repeats} at base")
            report, tail = docker_env.run_pytest(ctx.path("prep"))
            if not report:
                raise RuntimeError("suite run produced no report:\n" + tail[-2000:])
            runs.append(report)
        all_ids = sorted(set().union(*[set(r) for r in runs]))
        stable = sorted(n for n in all_ids if all(r.get(n) == "passed" for r in runs))
        unstable = sorted(
            n for n in all_ids if len({r.get(n) for r in runs}) > 1  # different result across runs
        )
        not_passing = sorted(n for n in all_ids if n not in stable and n not in unstable)
        counts = {k: sum(1 for v in runs[0].values() if v == k) for k in ("passed", "failed", "skipped")}

        api_raw = run(["docker", "run", "--rm", config.IMAGE_NAME, "python", "-c", API_SCRIPT])
        if not api_raw.ok:
            raise RuntimeError("api index failed:\n" + api_raw.text[-1500:])
        api = json.loads(api_raw.out)
        ctx.path("api_index.md").write_text(render_api_markdown(api))
        ctx.save("api_index.json", api)

        modules = run(["docker", "run", "--rm", config.IMAGE_NAME, "bash", "-c",
                       "cd src/click && wc -l *.py"]).out
        info = {
            "base_commit": config.BASE_COMMIT, "base_tag": config.BASE_TAG,
            "image": config.IMAGE_NAME, "suite_runs": ctx.repeats, "counts_first_run": counts,
            "stable_pass_ids": len(stable), "unstable_ids": unstable,
            "not_passing_ids_skipped_or_xfail": len(not_passing),
            "module_line_counts": modules.strip().splitlines(),
        }
        ctx.save("prepare.json", info)
        ctx.path("stable_pass_ids.json").write_text(json.dumps(stable))
        ctx.say(f"stable passing tests: {len(stable)} (unstable: {len(unstable)})")
        return info
