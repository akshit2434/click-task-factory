# Build guide

What the factory must do, the facts it rests on, and the rules for building it. Read this before writing code. Quality rules are in [quality.md](quality.md), difficulty in [difficulty.md](difficulty.md), sources and seeds in [inspiration.md](inspiration.md).

> **Where the build differs from this plan (updated 6 Dec 2026).**
> - Verifier mode: kept Harbor's default "shared" mode. "Separate" mode needs a second environment and artifact collection; it was not adopted. `harbor lint` runs with `--ignore shared-verifier`; every other rule is on and passes. `tests/test.sh` restores the original `tests/` and `pyproject.toml` before grading. See [technical.md](technical.md) section 4.
> - `tests/test.sh` runs existing tests and feature tests in two separate pytest processes, so a warning leaked by a failing feature test cannot fail an existing test.
> - A feature test that passes with and without the patch is kept as a pass-to-pass guard (it checks that old behaviour is unchanged) instead of being dropped.
> - Reference patches and second solutions are written by Claude Code in a one-commit checkout on the host; tests run inside the task image through a wrapper script. Models per stage are in [technical.md](technical.md) section 6.
> - Mutation uses our own AST mutator on added lines (`mutate.py`), not mutmut.
> - The GitHub Actions file is in `ci/` (the push token had no `workflow` scope).

## 1. The job in one paragraph

One command reads pallets/click at a fixed release and produces feature-development tasks in Harbor 0.25 format. Each task: a plain-language spec, a reference patch, hidden tests. Every task must score 0.0 when nothing is changed and 1.0 with the reference patch, and must come with evidence that its tests are fair (accept any correct solution) and strong (reject wrong ones). At least 5 tasks, clearly different in behaviour. Judges re-run it in a standard Docker setup, and an automated, repeatable pipeline beats hand-fixed output.

## 2. Fixed facts (verified 6 Dec 2026)

| Fact | Value |
|---|---|
| Repo | pallets/click (Python, pytest) |
| Base | tag `8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (latest release, 6 Nov 2026) |
| Image | `python:3.12-slim` + apt `git less` (without `less`, 24 pager tests fail); `pip install -e . pytest==8.4.1` |
| Existing suite | 2434 passed, 24 skipped, 1 xfailed, about 5 s |
| Harbor | `pip install "harbor==0.25.*"` (0.25.0); Docker required |
| Timing | cold image build about 23 s; one nop or oracle run about 24 s |

## 3. How Harbor 0.25 really behaves (from its source, proven in a spike)

- Harbor reads only `/logs/verifier/reward.txt` (one bare float) or `reward.json`. It never reads `fail_to_pass.json` or `pass_to_pass.json`. Our `tests/test.sh` must compute the reward: 0.0 if any pass-to-pass test fails, else the share of fail-to-pass tests that pass.
- Default verifier mode is "shared": after the agent finishes, `tests/` is copied to `/tests` in the same container and `/tests/test.sh` runs there. Oracle copies `solution/` to `/solution` and runs `solution/solve.sh`.
- `harbor lint` flags `shared-verifier`. Try `[verifier] environment_mode = "separate"` first; if the tests then cannot see the agent's edits, keep shared and run `harbor lint --ignore shared-verifier`, and say why in the docs.
- Other lint rules to respect: pinned Python dependencies, no installs or downloads in `test.sh`, no tests or solution in the agent image.
- `harbor check` grades a task with an LLM rubric (spec covers tests, tests cover spec, anti-cheating, pinned deps, typos, no tests in image). Needs an API key.
- `harbor view <dir> --jobs` opens a local web viewer of runs and agent trajectories.
- Each trial builds an image of about 360 MB: clean up with `docker rmi`.

## 4. Task package layout

```
tasks/<task-id>/
  instruction.md            the only file the agent sees
  task.toml                 name, description, [metadata] repo, base_commit (40 chars), base_tag, license, category; timeouts
  environment/Dockerfile    template; fetches only the base commit (no later history, tags or branches)
  solution/solve.sh         cd /app && git apply /solution/solution.patch
  solution/solution.patch   git diff against base_commit, src/ and docs only, never tests
  tests/test.sh             copies feature tests in, restores original tests from git, runs pytest, grades
  tests/test_<task>.py      feature tests (unique file name per task)
  tests/fail_to_pass.json   feature test ids
  tests/pass_to_pass.json   existing test ids that pass reliably at base
  tests/harbor_report.py    tiny pytest plugin: {nodeid: outcome} to a JSON file
  tests/grade.py            reads the report and both lists, writes reward.txt
```

`test.sh`, `harbor_report.py`, `grade.py` and the Dockerfile are templates shared by every task. A working version of each is in the spike; reuse it.

Dockerfile pattern (fetch one commit only, so the agent cannot see newer click):

```dockerfile
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git less && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ARG BASE_COMMIT=cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
RUN git init -q . && git remote add origin https://github.com/pallets/click.git \
    && git fetch -q --depth 1 origin $BASE_COMMIT \
    && git checkout -q --detach FETCH_HEAD && git remote remove origin
RUN pip install -q -e . pytest==8.4.1
```

## 5. Pipeline stages

Each stage reads and writes typed JSON in a run folder, so any stage can be re-run alone and results are inspectable.

1. **Prepare.** Build the base image; run the suite 3 times; record which test ids pass every time (the pass-to-pass pool). Index the public API (`dir(click)`, signatures) and the module map.
2. **Ideate.** Ask the model for about 30 candidate features, each tagged with a category from a fixed list, the modules it touches, a one-line user need and, where it exists, the click issue it comes from. Ground ideas in a committed snapshot of click's issues (fetched once, saved as JSON), not live network calls.
3. **Filter and select.**
   - Upstream check: the feature must not exist in click `main` or any newer tag (grep a committed snapshot of main).
   - Drop ideas click maintainers already rejected or sent to add-ons (list in [inspiration.md](inspiration.md)).
   - Diversity: pick the 5 (or N) most different by category, files touched and API area (Jaccard). Record the grid.
4. **Spec.** Write `instruction.md` as a good GitHub issue: the user need, the exact public names and behaviour, examples, edge cases. No code hints, no file paths, no private names.
5. **Reference patch.** A coding agent (Claude Code, headless) implements the feature in the base image from the spec plus repo access. Capture `git diff` of `src/` (and docs and `CHANGES.md`, as a real click change would).
6. **Tests.** A separate model call that sees the spec and the public API, never the patch, writes the feature tests using `CliRunner` and the public API only.
7. **Validate** (every check below is automatic; results go into the task card):
   - Fail-to-pass rule: every feature test fails at base and passes with the patch. Tests that pass at base are dropped.
   - Pass-to-pass: ids that pass 3 of 3 times at base and with the patch.
   - Harbor nop = 0.0 and oracle = 1.0, 3 runs each.
   - `harbor lint` clean.
   - Name check: every click name a test uses appears in the spec or in the base public API.
   - Leak check: no new identifier, file path or code from the patch appears in the spec (except the public names the spec must state).
   - Mutation on changed lines and 3 to 5 "breaker" wrong solutions: feature tests must catch them. Report the score.
   - Second independent solution: an agent builds the feature from the spec alone; it must pass all tests. If it fails, the spec or the tests are wrong.
   - Spec and test alignment judge (and `harbor check` if the key is set).
8. **Repair.** When a check fails, feed the exact failure back to the stage that caused it, at most 3 times. Log every attempt and every manual fix.
9. **Calibrate.** Run real agents through Harbor (3 trials each) and record pass rates; see [difficulty.md](difficulty.md).
10. **Package and report.** Write the task folders, a `run.json` (every model call, tokens, cost, time) and one static HTML report.

## 6. Reliability rules (this is 25% of the score)

- One command from a clean clone: `make demo` or `docker compose run factory ...`. Test it from a fresh clone before every release.
- Pin everything: Harbor, pytest, Python, the Anthropic SDK, the click commit, model ids.
- **Replay mode.** Every model response is cached by a hash of its request and committed. With no API key the pipeline replays the cache and reproduces the same tasks. Judges can re-run end to end without paying.
- Test-id lists come from repeated runs in the same image the verifier uses, never from the host.
- No network at test time. Network only at image build.
- `factory doctor` checks Docker, Harbor version, disk, and keys before any run.
- Keep infra errors apart from task failures in every report.
- GitHub Actions: lint, unit tests, and nop/oracle for the committed tasks on every push.

## 7. Models and budget

- Ideas, specs, judges: Claude Opus 5.5 (`claude-opus-5-5`). Patches and tests: Claude Sonnet 5.5 (`claude-sonnet-5-5`). Cheap checks: Claude Haiku 5.5 (`claude-haiku-5-5`). Check exact ids with the API before pinning.
- Agent runs: Harbor's `claude-code` agent (Sonnet and Haiku), plus `mini-swe-agent` with a cheap model if budget allows. Codex only if its quota allows.
- Key: `ANTHROPIC_API_KEY` from the environment. Never print it, never commit it, never put it in a task image.
- Hard budget: **USD 60 total** for the whole build including agent runs. Track cost per call in `run.json`; stop and report when 80% is spent.

## 8. Conventions a click patch must follow (realism)

Full type hints (`import typing as t`, `collections.abc as cabc`), mypy and pyright clean; no new dependencies; user-facing strings wrapped in `_()` and `.format()`; `:param:` docs and `.. versionadded:: 8.6`; a bullet in `CHANGES.md` under "Version 8.6.0 Unreleased"; docs in `docs/*.md`; tests in pytest with `CliRunner`; avoid ternaries (coverage); Python 3.11+. New options must not change existing output by default.

**Never contact pallets/click** (no issues, PRs or comments). Pallets closes AI-written contributions and blocks authors. Our tasks are user-demanded features for evaluation, not proposed patches.

## 9. Repo and git

- Python 3.12, `uv`, Typer + Rich CLI, Pydantic models, Jinja2 templates.
- Commit after every working step, authored `Akshit Singh <63487810+akshit2434@users.noreply.github.com>`. No AI attribution lines in commits or docs.
- Generated task packages for the submission are committed under `tasks/`; scratch runs go under `work/` (ignored).
