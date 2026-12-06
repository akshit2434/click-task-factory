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
export HARBOR_REPORT=/logs/verifier/report.json PYTHONPATH=/tests
pytest -p harbor_report -p no:cacheprovider -q tests > /logs/verifier/pytest.log 2>&1
python /tests/grade.py "$HARBOR_REPORT" || echo 0 > /logs/verifier/reward.txt
