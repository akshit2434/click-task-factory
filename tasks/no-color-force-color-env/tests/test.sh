#!/bin/bash
# Runs in the agent's container after the agent finishes (Harbor "shared" verifier).
cd /app
mkdir -p /logs/verifier
# Put back every original test and the pytest config, so only the agent's changes
# to the library and docs are graded. Then add the feature tests.
git checkout -q -- tests pyproject.toml
git clean -fdq tests
rm -f /app/conftest.py
cp /tests/test_no_color_force_color_env.py tests/test_no_color_force_color_env.py
export PYTHONPATH=/tests
# Load only the plugin we name. Without this, a pytest plugin installed by the agent through an
# entry point would load by itself and could rewrite test outcomes. The config file is pinned
# for the same reason (a new pytest.ini or tox.ini in the repo must not win).
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
# Existing tests and feature tests run in separate pytest processes. A failing solution can leak
# warnings from a feature test (for example a coroutine that is never awaited); that must not
# turn an unrelated existing test red.
HARBOR_REPORT=/logs/verifier/report-existing.json pytest -c pyproject.toml -p harbor_report -p no:cacheprovider -q tests \
  --ignore=tests/test_no_color_force_color_env.py > /logs/verifier/pytest-existing.log 2>&1
HARBOR_REPORT=/logs/verifier/report-feature.json pytest -c pyproject.toml -p harbor_report -p no:cacheprovider -q \
  tests/test_no_color_force_color_env.py > /logs/verifier/pytest-feature.log 2>&1
python /tests/grade.py /logs/verifier/report-existing.json /logs/verifier/report-feature.json \
  || echo 0 > /logs/verifier/reward.txt
