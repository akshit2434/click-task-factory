# click task factory

An automated pipeline that reads [pallets/click](https://github.com/pallets/click) at a fixed release and generates realistic feature-development tasks for evaluating AI coding agents. Every task is a [Harbor](https://github.com/harbor-framework/harbor) 0.25 package, checked so that an untouched repo scores 0.0 and the reference solution scores 1.0, with evidence that its tests accept a correct solution and reject wrong ones.

Built for the Innodata AI Hackathon 2026, Track 1: Coding Task Factory. Demo video: https://drive.google.com/file/d/1NHRgwzqqX-xvWwg1M3j-f9f_bzUYm9Fe/view. Base commit: click 8.5.1, `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`.

## Quick start (3 steps, no API key)

You need Docker (running), git and [uv](https://docs.astral.sh/uv/). About 15 GB of free disk (Docker images and logs).

```bash
git clone https://github.com/akshit2434/click-task-factory && cd click-task-factory
make doctor      # checks Docker, Harbor 0.25.0, disk, the replay cache
make verify      # Harbor: lint, nop must give 0.0, oracle must give 1.0, on the 5 committed tasks (about 8 minutes)
```

To re-run the whole pipeline from the committed replay cache and check that it reproduces the committed tasks byte for byte (no key, no cost, about 1 to 1.5 hours; `make demo-quick` rebuilds one task in about 5 minutes):

```bash
make demo
```

To run the real thing with the Anthropic API, set `ANTHROPIC_API_KEY` and run `uv run factory run --out work/runs/main`. Cache hits are free; only new requests are paid and logged in `evidence/cost-ledger.jsonl`. `uv run factory --help` lists every command.

The Harbor commands from the organisers' guide work on any task folder:

```bash
uv run harbor run -p tasks/no-color-force-color-env -a nop    -k 1 -o out/nop    --no-delete -y   # reward 0.0
uv run harbor run -p tasks/no-color-force-color-env -a oracle -k 1 -o out/oracle --no-delete -y   # reward 1.0
```

## Results

Numbers are from `cards/*.json`, `evidence/run.json` and `evidence/calibration.json`. The HTML report in `report/index.html` shows the same data with per-task pages (spec, patch, tests, logs) and a failures page.

<!-- results:start -->
| Task | Category | nop / oracle (3 runs each) | F2P / P2P | Patch | Mutation | Breakers | 2nd solution | Agent pass@1 (3 trials) |
|---|---|---|---|---|---|---|---|---|
| async-command-callbacks | decorators | 0.0 / 1.0 | 28 / 2436 | 4 files, +142 | 23/23 | 4/4 | passes | haiku-5-5 1.0, sonnet-5-5 0.333 |
| choice-callable-choices | parameter-types | 0.0 / 1.0 | 35 / 2436 | 4 files, +111 | 18/19 | 4/4 | passes | haiku-5-5 1.0, sonnet-5-5 1.0 |
| context-normalized-args | introspection | 0.0 / 1.0 | 39 / 2435 | 3 files, +130 | 42/42 | 4/4 | passes | haiku-5-5 1.0, sonnet-5-5 1.0 |
| envvar-in-errors | env-and-config | 0.0 / 1.0 | 26 / 2437 | 4 files, +111 | 35/36 | 4/4 | passes | haiku-5-5 1.0, sonnet-5-5 0.667 |
| no-color-force-color-env | terminal-io | 0.0 / 1.0 | 21 / 2455 | 3 files, +27 | 5/6 | 3/3 | passes | haiku-5-5 1.0, sonnet-5-5 1.0 |

Reward is fractional: the share of fail-to-pass tests that pass, or 0.0 if any pass-to-pass test fails. nop gives 0.0 and oracle gives 1.0 for every task, three runs each.

All API spend for this repository, including development runs, re-runs and calibration, is USD 22.48 (`evidence/cost-ledger.jsonl`, one line per paid call). Per-task cost on the cards counts every call made for that task, including calls replayed from the cache at their original price.
<!-- results:end -->

## How it works

```
prepare -> ideate -> select -> [ spec -> reference patch -> tests -> validate <-> repair ] -> calibrate -> package, report
```

| Stage | File | Model or tool | What it does |
|---|---|---|---|
| prepare | `src/factory/prepare.py` | Docker | Builds the base image, runs the suite 3 times, keeps stable passing ids, indexes the public API |
| ideate | `ideate.py`, `prompts/ideate.md.j2` | Opus 5.5 | 30 candidates, grounded in `data/issues-snapshot.json` and `data/seeds.json` |
| select | `select.py` | Haiku 5.5 | Rules, upstream check against `data/upstream-main.txt.gz`, diversity grid |
| spec | `spec.py` | Opus 5.5 | `instruction.md` and atomic requirements |
| reference patch | `agent.py` | Claude Code (Sonnet 5.5, Opus 5.5 for hard or repaired) | Implements the feature in a one-commit checkout; tests run in the task image |
| tests | `spec.py` | Opus 5.5 | Hidden tests from the spec and public API only |
| validate | `gates.py`, `mutate.py`, `checks.py`, `harbor_run.py` | Docker, Harbor, Opus/Sonnet/Haiku | Fail-to-pass, stable pass-to-pass, nop and oracle x3, lint, name and leak checks, mutation, breakers, second solution, two judges |
| repair | `build.py` | Opus 5.5 adjudicator | Routes each failure to the stage that caused it, at most 3 times |
| calibrate | `calibrate.py` | Harbor `claude-code` (Haiku 5.5, Sonnet 5.5) | 3 trials per agent and task; failure triage |
| report | `report.py`, `publish.py` | Jinja2 | `tasks/`, `cards/`, `evidence/`, `report/` |

Every model response and every Claude Code run is cached by a hash of its request under `replay/`. With no API key the cache is the only source, so judges can re-run everything for free. Details, design decisions, assumptions and the model choice for each stage are in [docs/technical.md](docs/technical.md).

## Repository layout

```
tasks/<id>/        Harbor task packages (instruction.md, task.toml, environment/, solution/, tests/)
cards/<id>.json    task card: every gate result, repairs, cost, agent pass rates
evidence/          run.json (every call, tokens, cost), selection grid, validation logs, failures, cost ledger
replay/            cached model responses (llm/), Claude Code runs (agent/), agent calibration (calibration/)
report/            static HTML report (open report/index.html)
data/              issue snapshot, seed list, snapshot of click main for the upstream check
src/factory/       the pipeline; tests/ holds its unit tests
docs/              build guide, quality rules, technical explanation
ci/                GitHub Actions workflow (see below)
```

## Models and tools used

Claude Opus 5.5, Sonnet 5.5 and Haiku 5.5 (Anthropic API); Claude Code 2.1 (headless); Harbor 0.25.0; Docker; Python 3.12, uv, Typer, Rich, Pydantic, Jinja2, pytest 8.4.1, ruff. No agent framework. See [docs/technical.md](docs/technical.md) section 6 for which model does which stage and why.

## Continuous integration

`ci/github-actions-ci.yml` runs lint and unit tests, then Harbor lint, nop and oracle on the committed tasks. It lives in `ci/` because the token used to push this repository has no `workflow` scope; copy it to `.github/workflows/ci.yml` to enable it.

## What is weak

<!-- weak:start -->
- **Calibration ran on the packages from just before the last `test.sh` hardening.** Agent runs: 10 of 10 task and agent pairs (Haiku 5.5 and Sonnet 5.5 through Harbor `claude-code`, 3 trials each). Only `tests/test.sh` (and for one task the feature test file) differ from the final packages; instruction, reference patch and grading rule are the same. All calibration agent logs were scanned afterwards: no run touched the tests, the grader or pytest configuration. A third agent, the hack canary (implemented in `factory canary`, not run) and adaptive difficulty are future work.
- **Difficulty is modest for current agents.** Haiku 5.5 solved all 15 trials; Sonnet 5.5 solved 13 of 15, with two partial scores (async-command-callbacks 1 of 3, envvar-in-errors 2 of 3), both on edge cases the request states and both judged fair after reading the logs (see Anomalies checked). Only async-command-callbacks separates the two agents clearly. We report this as it is and did not tune tasks to a target pass rate.
- **Shared verifier.** Grading runs in the agent's container. `test.sh` restores tests and config and disables pytest plugin autoload, but an agent running as root could still change the interpreter itself (for example a `.pth` file). See `docs/technical.md` section 4.
- **`no-color-force-color-env` is small** (27 added lines in three files). It is easy for strong agents; 12 of its 21 fail-to-pass ids are two tests run over several variable values.
- **Mutation scores are raw.** Some mutants change nothing observable and are not removed. Which mutants survive can differ between runs, so the outcome of each mutation run is stored in `replay/gates/` and replayed.
- **The second solution is not fully independent of the reference.** Both are written by Claude Code (Sonnet 5.5 by default, Opus 5.5 for hard or repaired patches); they share no prompt text and the second never sees tests, but the model family is the same.
- **Review by people is limited.** One person read every spec and test file; there was no outside human review of the tests beyond the two model judges.
- **Yield.** 30 ideas gave 7 selected candidates; 6 were built, 5 accepted, 1 dropped after the repair limit (`completion-ctx-params-typed-values`), 1 not built because the target was reached. See the failures page of the report.
- **`make demo` re-runs Docker, Harbor nop and oracle, test lists, breakers and the second-solution check for real, but replays model answers, Claude Code runs and mutation outcomes from `replay/`.** `make demo-quick` was checked from a fresh clone with no API key. The full `make demo` takes over an hour and was not run end to end on the final commit; its code path is the same as demo-quick for every task.
- **Calibration and the canary need an API key and network** (Harbor installs Claude Code inside each container); only cached results replay.
- **GitHub Actions** workflow is in `ci/` and has not run on GitHub (the push token lacks the `workflow` scope).
<!-- weak:end -->
