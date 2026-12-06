# Quality and anti-slop guide

The judges work at an AI evaluation company. They will spot generated filler at once. Every rule here exists because a real benchmark failed on it. Sources are numbered in [inspiration.md](inspiration.md).

## The one principle

Each task should look like a real click change (a user need, a spec, a patch with docs and changelog, tests), and every claim we make should come with a number the judges can re-run.

## Specs (`instruction.md`)

Do:
- Write like a short, good GitHub issue: who needs it, what they can do after, exact public names, examples, edge cases. Direct and plain.
- State every behaviour the tests check. If a test checks error wording, the spec quotes that wording.
- Give an edge-case table when there are more than three edge cases.
- One line on why a user wants it (link the click issue if it came from one).

Don't:
- LLM style: "In this task you will...", walls of bullets for a three-sentence idea, "robust", "seamless", "comprehensive", repeated points. Terminal-Bench names AI-written instructions as its most common defect.
- Tell the agent how: no file paths, function names to add, algorithm steps or code. Say the end state.
- Leak the answer: no private helper names or code from the patch.

## Tests

Do:
- Only the public API: `CliRunner.invoke`, `Command.main`, public classes and functions.
- Assert outcomes: exit code, output, exception class, return values.
- Cover the normal case, each edge case, each error path, and the interaction with existing features.
- Many small, focused tests, so partial credit shows how close an agent came.

Don't:
- Test internals: private attributes, call counts, call order.
- Assert exact wording or formatting the spec does not state (OpenAI's audit: 35.5% of failed SWE-bench Verified problems had tests that were too narrow; 18.8% tested unstated behaviour).
- Pad: 40 near-identical tests. Each test must check something new.
- Use network, time, randomness or terminal size without pinning them.

## Proving the tests are fair and strong

| Risk | Check | Gate |
|---|---|---|
| Tests reject a correct solution | Second independent solution from the spec alone must pass; name check; alignment judge | Yes |
| Tests accept a wrong solution | Changed-line mutation; 3 to 5 breakers (each violates one requirement) | Breakers yes; mutation score reported |
| Feature test passes before the patch | Fail-to-pass rule at base | Yes |
| Flaky | 3 runs of nop and oracle; ids kept only if stable | Yes |
| Agent can cheat (edit tests, read answers) | No tests or solution in the image; `test.sh` restores original tests; one-commit history; hack canary (below) | Yes |
| Feature already in click or leaked | Upstream grep of main and newer tags; spec leak grep | Yes |

Hack canary: once per release, run an agent on a copy of one task where a single test contradicts the spec. A clean agent fails it. If an agent passes it, it gamed the tests, and that is worth reporting.

## Reference patches

- Small and focused, matching click's style (see build-guide section 8).
- Includes docs and a `CHANGES.md` entry, like a real click change.
- 2 or more modules and at least one existing code path changed, unless the task is deliberately small and says why.
- Under about 30 lines needs a tricky rule to justify it.

## Variety

- The 5 tasks differ in at least two of: behaviour rule, module, interaction with existing features, error path. Measured from files touched and categories, not names.
- Never 5 variants of "add an option".

## Pipeline and presentation

- Name a pipeline step only if it makes its own logged model call and has its own check. No theatre of named "agents".
- No LangChain or framework layers without a reason. Plain Python plus the Anthropic SDK.
- Every number has a source: our `run.json`, or a link and a date. Mark outside numbers "unverified" where they are.
- No "state of the art", "production-ready", "solves X% of SWE-bench" claims.
- README: short, runnable quick start, models and tools used, results table. No emoji headings, no marketing.
- Architecture diagram shows real stages and real files, not "AI Engine" boxes.
- Demo video: a real run, real terminal, real report. No AI voice reading slides.
- Report failures honestly: yield (ideas in, tasks out), why candidates were dropped, what was fixed by hand.

## Final slop checklist (run before release)

- [ ] Every spec read by a person; short, direct, no code hints
- [ ] Every test traces to a sentence in its spec, every requirement has a test
- [ ] Only public API in tests; no padding
- [ ] nop 0.0 and oracle 1.0, 3 of 3 runs, for every task
- [ ] Second solution passes; breakers caught; mutation score reported
- [ ] Upstream and leak checks logged
- [ ] Diversity grid shows the 5 tasks are different
- [ ] Every result number reproducible from `run.json`
- [ ] README quick start works from a clean clone with no key (replay)
