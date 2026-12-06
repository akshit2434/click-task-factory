.PHONY: setup doctor test lint demo demo-quick verify report clean

setup:
	uv sync

doctor: setup
	uv run factory doctor

test: setup
	uv run pytest

lint: setup
	uv run ruff check src tests

# Re-runs the whole pipeline from the committed replay cache. No API key needed.
# Rebuilds every task, re-runs Harbor nop/oracle 3 times each, mutation, breakers and the
# second solution, and checks that the result is byte for byte the committed tasks/.
demo: doctor
	env -u ANTHROPIC_API_KEY FACTORY_MODE=replay uv run factory demo

# One task, one repeat: about 10 minutes.
demo-quick: doctor
	env -u ANTHROPIC_API_KEY FACTORY_MODE=replay uv run factory demo --quick

# Harbor lint + nop (must be 0.0) + oracle (must be 1.0) on the committed tasks.
verify: setup
	uv run factory verify --repeats 1

report: setup
	uv run factory report

clean:
	rm -rf work
