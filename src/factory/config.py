"""Fixed settings: the base commit, model ids, prices, paths and budget."""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
BASE_TAG = "8.5.1"
UPSTREAM = "https://github.com/pallets/click.git"
PYTEST_VERSION = "8.4.1"
HARBOR_VERSION = "0.25.0"

# One model per kind of work (see docs/technical.md).
OPUS = "claude-opus-5-5"
SONNET = "claude-sonnet-5-5"
HAIKU = "claude-haiku-5-5"

# USD per million tokens: input, output, cache read, cache write (5 minute).
# Source: Anthropic price list, checked 6 Dec 2026.
PRICES: dict[str, tuple[float, float, float, float]] = {
    OPUS: (4.00, 20.00, 0.20, 5.00),
    SONNET: (2.00, 10.00, 0.20, 2.50),
    HAIKU: (0.10, 0.50, 0.01, 0.125),
}

BUDGET_TOTAL_USD = 60.0
BUDGET_STOP_USD = 50.0

DATA_DIR = REPO_ROOT / "data"
REPLAY_DIR = Path(os.environ.get("FACTORY_REPLAY_DIR", REPO_ROOT / "replay"))
LEDGER_PATH = REPO_ROOT / "evidence" / "cost-ledger.jsonl"
TASKS_DIR = REPO_ROOT / "tasks"
CARDS_DIR = REPO_ROOT / "cards"
EVIDENCE_DIR = REPO_ROOT / "evidence"
WORK_DIR = REPO_ROOT / "work"

IMAGE_NAME = f"factory-click:{BASE_COMMIT[:12]}"

CATEGORIES = [
    "parsing",
    "completion",
    "help-formatting",
    "parameter-types",
    "error-output",
    "context-and-state",
    "decorators",
    "terminal-io",
    "env-and-config",
    "introspection",
    "testing-utils",
]


def cost_usd(model: str, inp: int, out: int, cache_read: int = 0, cache_write: int = 0) -> float:
    p_in, p_out, p_cr, p_cw = PRICES[model]
    return (inp * p_in + out * p_out + cache_read * p_cr + cache_write * p_cw) / 1_000_000


# Which model does which stage, and why (also in docs/technical.md).
# Opus 5.5 where a wrong answer costs a whole task; Sonnet 5.5 for routine calls and first
# attempts; Haiku 5.5 for cheap checks.
STAGE_MODELS = {
    "ideate": OPUS, "spec": OPUS, "tests": OPUS, "breakers": OPUS, "judge_a": OPUS,
    "adjudicate": OPUS, "judge_b": SONNET, "patch_first": SONNET, "patch_hard_or_repair": OPUS,
    "second_first": SONNET, "second_retry": OPUS, "triage": SONNET, "survivors": HAIKU,
    "upstream_check": HAIKU,
}
HARD_DIFFICULTY = 4  # candidates rated this hard or harder get Opus for the reference patch
