# Making tasks matter for today's agents

## Where agents stand (late 2026)

- Bug-fix benchmarks are near saturation or flawed. OpenAI stopped reporting SWE-bench Verified in Feb 2026; its July 2026 audit estimates about 30% of SWE-bench Pro tasks are broken.
- Feature work is still hard. The best published results on feature benchmarks are roughly 11% (FeatureBench) to 30% (FeatBench). These are aggregator or paper figures; treat them as rough.
- The common way strong agents fail on features: they break old behaviour, go beyond the request, and miss logic across several files.
- Agents game tests when they can (ImpossibleBench, METR, EvilGenie). Every task must be hard to game.

So: realistic click feature tasks, with strict regression checks and fair tests, are exactly the kind of benchmark that is still useful.

## The rule

Make the change harder, never the text vaguer. A vague spec tests guessing, not skill, and spec clarity is scored.

## Difficulty levers (with click examples; check each upstream before use)

| Lever | What it means | click example |
|---|---|---|
| Reach across modules | One behaviour that must hold in 3+ places | A behaviour that must work in parsing, help output and shell completion |
| Existing rules | The feature must respect a rule click already has | Values from an env var for a `multiple=True` option, respecting "command line beats env beats default" |
| Backward compatibility | New behaviour off by default, old output unchanged | A new keyword on an existing type, active only when set |
| Multi-step state | A later step depends on an earlier one | A chained group where a later command reads what an earlier one stored |
| Error paths | Which error, in which order | Two invalid options: which one is reported first |
| Edge semantics | Empty, unset, `None`, repeated | The `UNSET` default vs `None`; an empty env var |
| Size of change | More real code, not more words | Reference patch of 2 to 4 files, 80 to 250 lines |

Avoid terminal and TTY features, Windows-only code, network and credentials: they add noise nobody can reproduce.

## Calibration

- Run real agents through Harbor, 3 trials each (`claude-code` with Sonnet and with Haiku; a third agent if budget allows).
- **Keep** a task when it separates agents (some pass, some fail), or when even the best agent fails and the triage below says the task is fair.
- **Too easy:** every agent passes every trial. Turn a lever and regenerate, or drop it.
- **All fail:** read the failures. If the tests need something the spec does not say, fix the spec. If the spec is clear, keep it: that is real signal.
- Aim for a spread (easy, medium, hard), because Innodata also evaluates smaller and cheaper models.
- Report pass@1 over 3 runs per agent and task, and a per-task results table. Keep infra errors separate.

## Adapting as models improve

The factory takes a difficulty target. When calibration shows a task is too easy, the pipeline can regenerate it with one more lever turned. This keeps the benchmark useful as agents get stronger. Build this only after the core pipeline is solid; it is a strong story, not a requirement.
