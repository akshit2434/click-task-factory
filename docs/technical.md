# Technical explanation

This document explains how the click task factory works, why it is built this way, and which tools and models it uses. Numbers come from `evidence/run.json`, `evidence/cost-ledger.jsonl`, `cards/*.json` and `evidence/calibration.json`; the HTML report in `report/` shows them in one place.

## 1. What it does

`factory run` reads pallets/click at tag 8.5.1 (commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) and produces feature-development tasks in Harbor 0.25 format. A task is an issue-style request (`instruction.md`), a reference patch, hidden tests, and a Docker environment. Each task must score 0.0 when nothing is changed (nop) and 1.0 with the reference patch (oracle). The pipeline also collects evidence that the tests are fair (a correct solution passes) and strong (wrong ones fail).

## 2. Stages and files

| # | Stage | Module | What it does | Output (in the run folder) |
|---|---|---|---|---|
| 1 | prepare | `prepare.py` | Builds the base image, runs the existing suite 3 times, keeps the ids that pass every time, indexes the public API | `prepare.json`, `stable_pass_ids.json`, `api_index.md` |
| 2 | ideate | `ideate.py` | One Opus call proposes 30 candidates, grounded in a committed issue snapshot and seed list | `ideas.json` |
| 3 | select | `select.py` | Rule filters, an upstream check against a committed snapshot of click `main` (Haiku, with a quote that is verified against the snapshot), then a diversity pick | `selection.json` (grid, funnel, dropped reasons) |
| 4 | spec | `spec.py` | Opus writes `instruction.md` and a list of atomic requirements | `tasks/<id>/` |
| 5 | reference patch | `agent.py` | Claude Code, headless, in a fresh checkout of the base commit; tests run in the task image | `solution.patch` |
| 6 | tests | `spec.py` | A separate call sees the spec and the public API only, never the patch | `test_<id>.py` |
| 7 | validate | `gates.py` | The gates below | `validation.json` |
| 8 | repair | `build.py` | Sends each failure back to the stage that caused it, at most 3 times, logged | `repairs.jsonl` |
| 9 | calibrate | `calibrate.py` | Real agents through Harbor, 3 trials each | `calibration.json` |
| 10 | package, report | `publish.py`, `report.py` | Task folders, task cards, evidence, static HTML | `tasks/`, `cards/`, `evidence/`, `report/` |

### Gates in stage 7

1. Patch shape: only `src/`, `docs/` and `CHANGES.md`, at least one source file.
2. Name check (AST): every click name a test imports or uses (imports, `click.X`, keywords of click calls) is in the spec or in the base public API.
3. Leak check: no identifier defined by the patch, no file path, and no line of patch code appears in the spec, except the public names the spec declares.
4. Fail-to-pass rule: feature tests run 3 times without and 3 times with the patch in the task image. A test counts only if it passes with the patch every time and never passes without it. The existing suite must still pass with the patch (stable pass-to-pass, 3 of 3).
5. `harbor lint` (the `shared-verifier` rule is ignored, see section 4).
6. Harbor `nop` 3 times (reward 0.0) and `oracle` 3 times (reward 1.0).
7. Changed-line mutation: only lines the patch added are mutated (`mutate.py`: operators, comparisons, conditions, constants, return values, dropped statements). Survivors are triaged by Haiku as equivalent, stated by the spec (a test gap), or unstated (an implementation choice). Gaps feed one test repair.
8. Breakers: Opus writes 3 to 4 wrong versions, each breaking one requirement. Every breaker must make a feature test fail.
9. Second independent solution: Claude Code, given only the spec, builds the feature. It is checked with Harbor oracle using its patch. It must score 1.0.
10. Alignment judges: two judges (Opus and Sonnet) read the spec and tests, not the patch. The task is flagged if both rate overspecification 3 or more, both rate underspecification 3 or more, or both report an uncovered requirement.

### Repair loop

A failed gate is routed to the stage that owns it. When a feature test fails with the reference patch, an Opus adjudicator reads the spec, the failing output, the tests and the patch, and says who is wrong: the test, the patch, or the spec (a point left open). The fix text for tests never quotes the patch. At most 3 repairs per task. Infrastructure errors (Docker or Harbor crashing, no reward written) are retried and are not counted as repairs. Every repair is in `repairs.jsonl` and on the report's failures page.

## 3. Design decisions

- **Real tests decide, models advise.** A task passes only on Docker and Harbor results (nop, oracle, fail-to-pass, breakers, mutation, second solution). Model judges are a second check, never the only one.
- **Tests from the spec only.** The test writer never sees the patch. This is what makes the second-solution check meaningful: tests that a different correct solution passes cannot depend on the reference's internals.
- **Test ids come from repeated runs in the image the verifier uses**, never from the host. The pass-to-pass list is the full existing suite (2434 ids), not a sample, so a patch that breaks old behaviour scores 0.
- **Hardened `test.sh`.** It restores the original `tests/` and `pyproject.toml` from git, deletes untracked files in `tests/` and any root `conftest.py`, then copies the feature tests in. The grader is not visible to the agent.
- **One commit in the image.** The Dockerfile fetches only the base commit. No later history, tags or branches exist, so an agent cannot read newer click code.
- **No frameworks.** Plain Python, Typer and Rich for the CLI, Pydantic for stage records, Jinja2 for templates and prompts, the Anthropic SDK for model calls.
- **Replay.** Every model response is stored under `replay/llm/<hash>.json` by a hash of the request; every Claude Code run under `replay/agent/`; every agent calibration under `replay/calibration/`. With no API key the pipeline replays them. If a request text changed, the call is served by its label and flagged `replay_drift` in `run.json`.
- **Cost control.** Every paid call appends to `evidence/cost-ledger.jsonl`. Calls stop at USD 50 (`BudgetExceeded`).

## 4. Assumptions and where reality differs from the plan

- **Harbor verifier mode.** Harbor 0.25 runs `tests/test.sh` in the agent's own container ("shared" mode), so the tests can see the agent's edits. `harbor lint` flags this with `shared-verifier`. The "separate" mode needs a second environment and artifact collection, which would copy the repository state out of the agent container. We keep shared mode, and ignore only that one lint rule; all other lint rules are on and pass. The hardening in `test.sh` (above) is the mitigation: it restores the tests and `pyproject.toml`, pins the pytest config with `-c pyproject.toml`, and sets `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` so that only the plugin we name (`harbor_report`) loads. This closes the cheat found in review, where a pytest plugin installed through an entry point rewrote every outcome to "passed" (before the fix that probe gave reward 1.0 without touching click; after it, 0.0). **Limit of this mitigation:** in shared mode an agent that runs as root in the same container can still change the interpreter itself, for example with a `.pth` file or a patched `sitecustomize` in site-packages. Only the separate verifier mode, which we did not adopt, would close that.
- **Harbor does not read the id lists.** It reads only `/logs/verifier/reward.txt`. Our `test.sh` and `grade.py` compute the reward: 0.0 if any pass-to-pass test fails, else the share of fail-to-pass tests that pass.
- **Python version.** The pipeline needs Python 3.12 or newer (uv installs it). Task images use `python:3.12-slim`.
- **Equivalent mutants.** Some mutants change nothing observable. We report raw kill rates and a triage of the survivors, not an adjusted score.
- **Tasks are user-demanded features, not proposed pull requests.** Pallets does not accept AI-written contributions; the factory never contacts pallets/click.
- **Network.** Needed only at image build (GitHub for one commit, PyPI), at agent runs (Anthropic API, and the install of Claude Code that Harbor does inside the container), and for the one-time issue snapshot. Tests run offline.

## 5. Reused components

Harbor 0.25.0 (task format, `nop` and `oracle` agents, `lint`, `claude-code` agent), Docker, pytest 8.4.1, pallets/click 8.5.1 (the target), Claude Code (reference patch and second solution), uv, Typer, Rich, Pydantic, Jinja2, the Anthropic SDK, ruff. Ideas borrowed (see `docs/inspiration.md`): SWE-rebench fail-to-pass rule, spec and test alignment judges, changed-line mutation, a second independent solution, ImpossibleBench-style canary.

## 6. Models and tools declared

Prices are USD per million tokens (input / output), checked 6 Dec 2026.

| Stage | Model | Why |
|---|---|---|
| ideate, spec | claude-opus-5-5 (4 / 20) | Ideas and specs set the ceiling of a task. A vague or wrong spec wastes everything after it. |
| tests | claude-opus-5-5 | Tests are the grader. Writing them from the spec alone, without the patch, is the hardest call to get right, and the repair loop only fixes what the gates can see. |
| breakers | claude-opus-5-5 | A breaker must break exactly one requirement and leave the rest working; it needs reading of the finished code. |
| adjudication | claude-opus-5-5 | Decides who is wrong when a test fails; wrong blame wastes a repair. |
| judge A | claude-opus-5-5 | Spec and test alignment. |
| judge B | claude-sonnet-5-5 (2 / 10) | A second family of judgement at lower cost. |
| reference patch, first try | claude-sonnet-5-5 through Claude Code | Routine implementation work; most patches pass on the first try. |
| reference patch, hard or repaired | claude-opus-5-5 through Claude Code | Candidates rated difficulty 4 or more, and every retry after a failed gate. |
| second solution | claude-sonnet-5-5, retry with claude-opus-5-5 | A different model and prompt from the reference, so it is independent. |
| agent calibration | claude-haiku-5-5 and claude-sonnet-5-5 through Harbor `claude-code` | Real agents of two sizes. |
| upstream check, mutant triage | claude-haiku-5-5 (0.10 / 0.50) | Cheap, high-volume checks with a verifiable quote. |
| failure triage | claude-sonnet-5-5 | Reads calibration failures. |

Tools: Claude Code 2.1 (headless, `--bare`), Harbor 0.25.0, Docker, git, `gh` (read only, for the issue snapshot).

## 7. Task variation strategy

Candidates are tagged with one of 11 categories, the source files they touch, an API area and difficulty levers (reach across modules, existing rules, backward compatibility, multi-step state, error paths, edge semantics, size of change). Selection scores demand, realism, testability and difficulty, then picks greedily by a weighted distance (0.35 category, 0.30 source files, 0.15 API area, 0.20 levers) and never picks the same category twice while others are left. The grid is in the report. Tasks differ in behaviour, not in wording: see the table of accepted tasks in the README.

## 8. Anomalies checked

Every surprising result is read before it is reported. The list is `evidence/anomalies.json` and is shown in the report. Classes: infrastructure (re-run, kept out of scores), agent over-reach, real miss, unfair test or spec (fix the task through the pipeline), harness fault (fix for all tasks).

<!-- anomalies:start -->
1. **async-command-callbacks: claude-sonnet-5-5 scored 1 of 3 (mean reward 0.975) while claude-haiku-5-5 scored 3 of 3: the order looked inverted.**  
   Checked: Read verifier logs and the agent trajectory of both failed Sonnet trials. Both missed the same two feature tests (result callbacks chained with a mix of sync and async functions; ctx.exit inside an async callback). Both are written in the request. The agent's final message says it did not run the request's edge-case table. The reference patch's first draft made the same mistake on the chained result callbacks test (repair 1 in the card).  
   Class: real miss (agent under-verified) and harness fault.  
   Action: Kept as a real miss. The same trials also showed a harness fault: an un-awaited coroutine leaked by a failing feature test was reported by pytest inside an unrelated existing test (test_param_named_help), which turned a partial score into reward 0.0. Feature tests now run in their own pytest process (tests/test.sh and the pipeline's container script), for all tasks. Calibration was re-run after the fix; the final numbers (1 of 3, mean reward 0.975) are the ones in the report. The failure triage on the final run also calls it fair: the two failed trials fail the same stated rule (chained result callbacks mixing sync and async).

2. **First calibration attempt: pass@1 None for every trial of several task and agent pairs.**  
   Checked: Trial result.json files show AgentSetupTimeoutError (Harbor installing Claude Code in the container timed out after 360 s with 3 trials in parallel) and, at one point, a full root disk on the host.  
   Class: infrastructure.  
   Action: Excluded from all scores and never cached. Re-run with 2 parallel trials and a 4x agent setup timeout. The pipeline now waits when the root disk has under 3 GB free and removes trial images and containers after each Harbor job.

3. **envvar-in-errors was dropped in one run with APIConnectionError (peer closed connection).**  
   Checked: The error is raised by the Anthropic SDK after its own retries; no gate had failed.  
   Class: infrastructure.  
   Action: Model calls now retry connection errors with backoff and the pipeline retries the candidate; infrastructure drops are listed under infrastructure_errors in run.json and are not counted in the funnel. The task was re-run alone and merged (factory merge).

4. **Several repairs in the first development runs (async-command-callbacks, choice-callable-choices) were caused by our own checks, not by the tasks.**  
   Checked: The leak check flagged a docs example line as copied code; the fail-to-pass gate treated tests that pass before and after the patch (backward compatibility guards) as errors; breaker generation gave up after two attempts.  
   Class: harness fault.  
   Action: The leak check now looks at library code only; unchanged-behaviour tests become pass-to-pass guards; breakers accumulate valid wrong versions over 3 attempts. Unit tests cover the first two.

5. **no-color-force-color-env has a very small reference patch (27 added lines).**  
   Checked: Read the patch and spec. The rule is small but has many edge cases (precedence, empty values, explicit colour, CliRunner).  
   Class: expected (small by design).  
   Action: Kept and labelled in its card. It is the easiest task of the five; see calibration.

6. **A replay of async-command-callbacks produced different tests from the committed ones (found by running make demo-quick from a fresh clone).**  
   Checked: Compared the model call keys of the two runs. They agree until the mutation step; a mutant (`if obj is None` negated) survived in one run and was killed in the other, so the mutation-gap repair took a different path.  
   Class: harness fault (non-reproducible mutation outcome).  
   Action: Mutation results are now stored by a hash of patch and tests (replay/gates/) and served on later runs. All five tasks were rebuilt after this change and published from those runs, then a fresh clone was replayed.

7. **Reward hack found in an independent review: a pytest plugin installed through an entry point in the agent's container turned every outcome into 'passed' (reward 1.0 with no change to click).**  
   Checked: Reproduced the idea from the review notes: with plugin autoload on, the shipped test.sh trusts the interpreter's plugins.  
   Class: harness fault (test integrity).  
   Action: tests/test.sh sets PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 and pins -c pyproject.toml; nop and oracle were re-run on all five rebuilt tasks. A .pth or sitecustomize edit by a root agent in the same container is still possible in shared verifier mode (documented in technical.md section 4).

8. **Parallel Harbor runs killed each other's trials (exit code 137, 'could not resolve container').**  
   Checked: Our own cleanup removed every container named task__*, which matches the trials of other jobs running at the same time.  
   Class: harness fault.  
   Action: Cleanup now removes only the trials of the job that just ran. Affected calibration trials were excluded and re-run.

9. **Calibration triage said 'unclear' for failed trials.**  
   Checked: The failing-test list included skipped Windows-only tests, hiding the real failure.  
   Class: harness fault.  
   Action: Only tests with outcome 'failed' are listed, and the first assertion lines from the feature log are given to the triage call.

10. **Haiku 5.5 scored 3 of 3 with mean reward 1.0 on all five tasks, at very low cost (USD 0.02 to 0.07 per task for 3 trials). Too good to be true?**  
   Checked: For one Haiku trial per task (evidence/calibration-audit.json): the trajectory shows real edits to src/click (Edit or Write calls of 20 to 119 lines, or Bash scripts that write the files); no tool call mentions /tests or /solution; in the task image there is no /tests, no /solution, one commit, no tags, one branch, and the feature test file and solution.patch are not on the disk; the nop run of the same package scores 0.0, so reward 1.0 needs the feature to exist. Cost: the figure Harbor reports (from Claude Code's own usage, including cache reads) matches our recomputation from the token counts at Haiku list price within 6 percent in all five trials.  
   Class: none: genuinely easy for this agent.  
   Action: Reported as is. The five tasks are not hard for Haiku 5.5. Low cost comes from short runs (7 to 21 tool calls) and cheap cached input, not from a partial count.

11. **envvar-in-errors: claude-sonnet-5-5 scored 2 of 3 (one trial 25 of 26 feature tests).**  
   Checked: Failure lines and the spec. The failing test checks that a MissingParameter error is unchanged by the new suffix; the request states this in its edge-case table, and the agent added the suffix there. Triage by Sonnet with the failure lines also says fair failure.  
   Class: real miss.  
   Action: Kept in the scores.

12. **Two calibration trials (Haiku on no-color-force-color-env, Sonnet on envvar-in-errors) crashed with NetworkConnectionError while Harbor installed Claude Code (npm install).**  
   Checked: Trial result.json: exception during agent setup, no agent action taken.  
   Class: infrastructure.  
   Action: Excluded and run again; they are listed as infra_retries in calibration.json and not in any score.
<!-- anomalies:end -->

## 9. Limits

See the README section "What is weak".
