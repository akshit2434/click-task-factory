# Submission form texts

Plain text, paste as is. Counts are characters.

## Prototype brief (996 characters)

click task factory reads pallets/click 8.5.1 (commit cf19179e) and generates feature-development tasks for AI coding agents as Harbor 0.25 packages: issue-style instruction, reference patch, hidden tests, Docker environment. Stages: prepare, ideate (30 ideas from real click issues), select (rule filters, check against click main, diversity grid), spec, reference patch by Claude Code, tests written from the spec only, validate, repair, calibrate, report. A task is kept only if real runs prove it: feature tests fail before and pass after the patch, existing tests stay green, Harbor nop = 0.0 and oracle = 1.0 (3 runs each), lint, leak checks, changed-line mutation testing, breaker patches, and a second independent solution scoring 1.0. Results: 30 ideas, 6 built, 5 accepted; 148 feature tests; 122/126 mutants killed; 19/19 breakers caught; 5/5 second solutions pass; 5 automatic repairs, 0 manual fixes; 14.59 USD total API cost. Every model call is cached, so judges can re-run it free.

## Technology stack (919 characters)

Language: Python 3.12 (uv, Typer, Rich, Pydantic, Jinja2, Anthropic SDK). Target repo: pallets/click 8.5.1. Evaluation: Harbor 0.25.0 (task format, nop and oracle agents, lint, claude-code agent), Docker (python:3.12-slim task images), git, pytest 8.4.1, ruff. Mutation testing: our own AST-based changed-line mutator (mutate.py), no external mutation library. Models (Anthropic API): claude-opus-5-5 for ideas, specs, hidden tests, breakers, repair adjudicator and judge A, and Claude Code patches for hard or repaired tasks; claude-sonnet-5-5 for Claude Code reference patches and the second solution, judge B, failure triage and agent calibration; claude-haiku-5-5 for the upstream check, mutant triage and agent calibration. Claude Code 2.1 headless runs the coding agent. Replay cache of every model and agent call keyed by request hash; cost ledger in evidence/. Static HTML report via Jinja2. No agent framework.
