| Task | Category | nop / oracle (3 runs each) | F2P / P2P | Patch | Mutation | Breakers | 2nd solution | Agent pass@1 (3 trials) |
|---|---|---|---|---|---|---|---|---|
| async-command-callbacks | decorators | 0.0 / 1.0 | 28 / 2436 | 4 files, +142 | 23/23 | 4/4 | passes | haiku-5-5 1.0, sonnet-5-5 0.333 |
| choice-callable-choices | parameter-types | 0.0 / 1.0 | 35 / 2436 | 4 files, +111 | 18/19 | 4/4 | passes | haiku-5-5 1.0, sonnet-5-5 1.0 |
| context-normalized-args | introspection | 0.0 / 1.0 | 39 / 2435 | 3 files, +130 | 42/42 | 4/4 | passes | haiku-5-5 1.0, sonnet-5-5 1.0 |
| envvar-in-errors | env-and-config | 0.0 / 1.0 | 26 / 2437 | 4 files, +111 | 35/36 | 4/4 | passes | haiku-5-5 1.0, sonnet-5-5 0.667 |
| no-color-force-color-env | terminal-io | 0.0 / 1.0 | 21 / 2455 | 3 files, +27 | 5/6 | 3/3 | passes | haiku-5-5 1.0, sonnet-5-5 1.0 |

Reward is fractional: the share of fail-to-pass tests that pass, or 0.0 if any pass-to-pass test fails. nop gives 0.0 and oracle gives 1.0 for every task, three runs each.

All API spend for this repository, including development runs, re-runs and calibration, is USD 22.48 (`evidence/cost-ledger.jsonl`, one line per paid call). Per-task cost on the cards counts every call made for that task, including calls replayed from the cache at their original price.
