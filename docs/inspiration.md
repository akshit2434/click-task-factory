# Inspiration, seeds and sources

## Ideas we borrow

| Source | What we take |
|---|---|
| SWE-bench | `fail_to_pass` / `pass_to_pass` test format |
| SWE-rebench | Fail-to-pass rule (fails at base, passes with patch); fresh tasks against contamination |
| FEA-Bench, FeatBench, FeatureBench | Feature tasks, not bug fixes; specs with no code hints |
| SWE-smith | Build the repo environment once, generate many tasks from it |
| R2E-Gym | A judge as a second verifier next to tests |
| OpenAI SWE-bench Verified / Pro audits | The four task defects: overly strict tests, underspecified specs, weak tests, misleading specs |
| Spec-Test Coverage Gap paper | Two-judge alignment check between spec and tests |
| SWE-ABS, PatchDiff, UTBoost | Mutation and stronger tests expose wrong "passing" patches |
| ImpossibleBench | Hack canary: a test that contradicts the spec |
| Terminal-Bench guidance | Instructions written by people, direct; tests check outcomes, allow other correct solutions |
| DeepSWE | Fresh tasks kept out of upstream; verifiers that accept any valid implementation |
| Harbor | Task format, nop/oracle, `lint`, `check`, `view`, built-in agents |

## Seed features from real click demand

Checked absent on click `main` (6 Dec 2026). Use them to ground ideation and as the fallback set; the pipeline should still generate its own candidates.

| Feature | Behaviour | Demand | Category |
|---|---|---|---|
| Completion sees earlier values | In a `shell_complete` callback, `ctx.params` holds values typed before the cursor (today `None`) | #2303 (+14, maintainer open to a PR), #2184, #1574 | completion × parsing |
| Context-aware `Choice` | `Choice` accepts a callable taking `ctx` that returns the choices, for conversion and completion | #928 (+8) | new parameter type |
| Styled `ClickException` | `show()` styles the `Error:` line when colour is on, plain otherwise | #944 (maintainer engaged) | error output |
| Epilog without indentation | Opt-in flush-left epilog | #2881 | help formatting |
| Parameter source through `ctx.invoke` / `forward` | `get_parameter_source` reports a real source, not `None` | #2753 | cross-feature |
| Typed `Context` | `Context[T]` generic over `obj` | #2493 (+13) | typing |
| `NO_COLOR` / `FORCE_COLOR` | Env vars decide colour when not set explicitly | #3022 | output / env |
| `usage` in info dict | `to_info_dict` includes `usage` | none (info-dict keys accepted before) | introspection |
| `show_envvar` in `context_settings` | Applies to every option, like `show_default` | #2313 | help / config |
| `%(prog)s` in help text | Substituted with the program name | #2683 | help text |
| Completion test helper | `click.testing` returns completion candidates | #2917 | testing utilities |

**Do not use** (rejected by maintainers or left to add-ons): mutually exclusive options, option groups, command aliases, default subcommand, config files, enum matching by value, `nargs=-1` options, hidden or prompting arguments, path non-existence, progress-bar hiding, rich help, REPL.

**Already upstream** (do not use): did-you-mean, `Path(executable=True)`, partial Path completion, PowerShell completion, `Argument(help=)`, `custom_version_option`, `ClickException` `show_color`, custom invalid-choice message, `CliRunner.invoke(context_settings=)`, help hyphen wrapping.

**In flight upstream** (avoid collisions): parser rewrite PR #3924 (negative numbers), dynamic parameters PR #2784, `PromptBuilder` PR #2880, formatter system #561.

## What Innodata values (from its guide and public pages)

- Deterministic ground truth first; judges second; human review of a sample.
- Rubrics that are hard to game; audit-ready evidence (logs, failure records).
- Cost and tokens next to pass rate.
- From the guide: reliability of the automated pipeline over manual fixes; strict validation; realistic features, clear requirements, meaningful variation; mutation testing strongly recommended.

## Sources

1. OpenAI, Why we no longer evaluate SWE-bench Verified (Feb 2026): https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/
2. OpenAI, Separating signal from noise in coding evaluations (Jul 2026): https://openai.com/index/separating-signal-from-noise-coding-evaluations/
3. SWE-rebench: https://arxiv.org/abs/2505.20411
4. FEA-Bench: https://arxiv.org/abs/2503.06680
5. FeatBench: https://arxiv.org/abs/2509.22237
6. FeatureBench: https://arxiv.org/abs/2602.10975
7. SWE-smith: https://arxiv.org/abs/2504.21798
8. R2E-Gym: https://arxiv.org/abs/2504.07164
9. Spec-Test Coverage Gap: https://arxiv.org/abs/2611.31839
10. SWE-ABS: https://arxiv.org/abs/2603.00520
11. PatchDiff, Are "Solved Issues" in SWE-bench Really Solved Correctly?: https://arxiv.org/abs/2503.15223
12. ImpossibleBench: https://arxiv.org/abs/2510.20270
13. METR, Recent frontier models are reward hacking: https://metr.org/blog/2025-06-05-recent-reward-hacking/
14. DeepSWE: https://arxiv.org/abs/2607.07946
15. Terminal-Bench, What makes a good task: https://www.tbench.ai/news/writing-a-good-terminal-bench-task
16. Anthropic, Infrastructure noise in agentic coding evaluations: https://www.anthropic.com/engineering/infrastructure-noise
17. Harbor: https://github.com/harbor-framework/harbor and https://docs.harborframework.com
18. mutmut: https://mutmut.readthedocs.io ; cosmic-ray: https://cosmic-ray.readthedocs.io
19. Pallets LLM and AI policy: https://palletsprojects.com/contributing/llm-ai
20. Innodata AI benchmarks and evaluation: https://innodata.com/benchmarks/ , https://innodata.com/generative-ai/test-and-evaluation-platform/
