"""Stage 3: filter candidates (rules, upstream check) and pick the most different ones."""
from __future__ import annotations

import gzip
import itertools
import json
import re

from . import config
from .ctx import Ctx
from .ideate import render, system_prompt
from .models import Candidate, Ideas, UpstreamCheck

BANNED_PHRASES = {
    "mutually exclusive": ["mutually exclusive", "mutual exclusion", "conflicts_with", "exclusive options"],
    "option groups": ["option group", "option groups"],
    "aliases": ["command alias", "aliases"],
    "default subcommand": ["default subcommand", "default command"],
    "config files": ["config file", "configuration file", "toml", "yaml", "ini file"],
    "rich help": ["rich help", "rich-formatted"],
    "repl": ["repl", "interactive shell"],
    "progress bar": ["progress bar", "progressbar"],
    "hidden prompt": ["hidden argument", "prompting argument"],
}


def load_main_snapshot() -> dict[str, str]:
    """Split the committed snapshot of click main into {file: text}."""
    raw = gzip.open(config.DATA_DIR / "upstream-main.txt.gz", "rt").read()
    files: dict[str, str] = {}
    for chunk in raw.split("\n##### FILE ")[1:]:
        name, _, body = chunk.partition("\n")
        files[name.strip()] = body
    return files


def symbol_hits(symbols: list[str], files: dict[str, str]) -> dict[str, list[str]]:
    """Which candidate symbols already occur (whole word) in click main source."""
    hits: dict[str, list[str]] = {}
    for sym in symbols:
        word = re.escape(sym.split(".")[-1].split("(")[0].strip())
        if len(word) < 4:
            continue
        pat = re.compile(rf"\b{word}\b")
        found = [f for f, t in files.items() if f.startswith("src/") and pat.search(t)]
        if found:
            hits[sym] = found
    return hits


def banned_reason(c: Candidate) -> str | None:
    text = f"{c.title} {c.behaviour} {c.user_need}".lower()
    for topic, needles in BANNED_PHRASES.items():
        if any(re.search(rf"\b{re.escape(n)}\b", text) for n in needles):
            return f"on the rejected list: {topic}"
    return None


def score(c: Candidate) -> float:
    return c.demand + c.realism + c.testability + min(c.difficulty, 4)


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def distance(a: Candidate, b: Candidate) -> float:
    """0 = the same task, 1 = nothing in common. Weights are our choice (docs/technical.md)."""
    return round(
        0.35 * (a.category != b.category)
        + 0.30 * (1 - jaccard(set(a.modules), set(b.modules)))
        + 0.15 * (a.api_area != b.api_area)
        + 0.20 * (1 - jaccard(set(a.levers), set(b.levers))),
        3,
    )


def pick_diverse(pool: list[Candidate], n: int) -> list[Candidate]:
    pool = sorted(pool, key=lambda c: (-score(c), c.id))
    if not pool:
        return []
    chosen = [pool[0]]
    top = max(score(c) for c in pool)
    while len(chosen) < n:
        rest = [c for c in pool if c not in chosen]
        if not rest:
            break
        fresh = [c for c in rest if c.category not in {x.category for x in chosen}] or rest
        best = max(
            fresh,
            key=lambda c: (0.4 * score(c) / top + 0.6 * min(distance(c, x) for x in chosen), c.id),
        )
        chosen.append(best)
    return chosen


def upstream_check(ctx: Ctx, c: Candidate, files: dict[str, str]) -> UpstreamCheck:
    mods = [f"src/click/{m.split('/')[-1]}" for m in c.modules]
    chunks = []
    for m in dict.fromkeys(mods):
        if m in files:
            chunks.append(f"##### {m}\n{files[m]}")
    changes = files.get("CHANGES.md", "")[:6000]
    user = (
        f"Feature candidate for click:\n{c.title}\n{c.behaviour}\nNew public names: "
        f"{', '.join(c.new_symbols)}\n\nBelow is the source of click's main branch (16 Nov 2026) for the "
        f"files it would touch, and the top of its change log. Does click main already provide this "
        f"behaviour (fully or in part)? Answer exists=yes only if the behaviour as described is "
        f"there; partial if a close part is; no otherwise. If yes or partial, copy one line of the "
        f"source that implements it into evidence_quote.\n\n{changes}\n\n" + "\n\n".join(chunks)
    )
    return ctx.llm.complete(
        label=f"upstream:{c.id}", model=config.HAIKU, system=system_prompt(), user=user,
        schema=UpstreamCheck, effort="low", max_tokens=1500,
    )


def select(ctx: Ctx, ideas: Ideas, n: int = 7) -> dict:
    with ctx.stage("select"):
        files = load_main_snapshot()
        dropped: list[dict] = []
        seen: set[str] = set()
        pool: list[Candidate] = []
        for c in ideas.candidates:
            if c.id in seen:
                dropped.append({"id": c.id, "reason": "duplicate id"})
                continue
            seen.add(c.id)
            r = banned_reason(c)
            if r:
                dropped.append({"id": c.id, "reason": r})
            elif c.testability < 3:
                dropped.append({"id": c.id, "reason": "hard to test without a terminal"})
            else:
                pool.append(c)
        # Cheap upstream check on the best part of the pool, then diversity on what is left.
        shortlist = sorted(pool, key=lambda c: (-score(c), c.id))[: max(n * 2, 14)]
        for c in pool:
            if c not in shortlist:
                dropped.append({"id": c.id, "reason": "below shortlist"})
        checks: dict[str, dict] = {}
        survivors: list[Candidate] = []
        for c in shortlist:
            hits = symbol_hits(c.new_symbols, files)
            chk = upstream_check(ctx, c, files)
            quote_ok = bool(chk.evidence_quote.strip()) and any(
                chk.evidence_quote.strip() in t for t in files.values())
            checks[c.id] = {"symbol_hits": hits, "haiku": chk.model_dump(), "quote_verified": quote_ok}
            if chk.exists in ("yes", "partial") and quote_ok:
                dropped.append({"id": c.id, "reason": f"already in click main ({chk.exists}): "
                                + chk.evidence_quote[:80]})
            else:
                survivors.append(c)
        chosen = pick_diverse(survivors, n)
        for c in survivors:
            if c not in chosen:
                dropped.append({"id": c.id, "reason": "less different than chosen ones"})
        ids = [c.id for c in chosen]
        grid = {
            "ids": ids,
            "matrix": [[distance(a, b) for b in chosen] for a in chosen],
            "category": {c.id: c.category for c in chosen},
            "modules": {c.id: c.modules for c in chosen},
            "levers": {c.id: c.levers for c in chosen},
            "min_pair_distance": min(
                (distance(a, b) for a, b in itertools.combinations(chosen, 2)), default=None),
        }
        out = {
            "chosen": ids, "candidates": {c.id: c.model_dump() for c in chosen},
            "dropped": dropped, "grid": grid, "upstream_checks": checks,
            "funnel": {"ideas": len(ideas.candidates), "after_rules": len(pool),
                       "shortlist": len(shortlist), "after_upstream": len(survivors),
                       "chosen": len(chosen)},
        }
        ctx.save("selection.json", out)
        ctx.say(f"funnel {out['funnel']}")
        return out
