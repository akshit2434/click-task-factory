import importlib.util
import json
from pathlib import Path

from factory.docker_env import MARK_A, MARK_B, parse_report, pytest_script

GRADE = Path(__file__).parents[1] / "src" / "factory" / "templates" / "grade.py"


def load_grade():
    spec = importlib.util.spec_from_file_location("grade", GRADE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_reward_rules():
    g = load_grade()
    f2p, p2p = ["f1", "f2"], ["p1"]
    assert g.compute({"f1": "passed", "f2": "passed", "p1": "passed"}, f2p, p2p) == 1.0
    assert g.compute({"f1": "passed", "f2": "failed", "p1": "passed"}, f2p, p2p) == 0.5
    assert g.compute({"f1": "passed", "f2": "passed", "p1": "failed"}, f2p, p2p) == 0.0
    assert g.compute({"f1": "passed", "f2": "passed"}, f2p, p2p) == 0.0  # missing id counts as failed
    assert g.compute({"p1": "passed"}, f2p, p2p) == 0.0


def test_parse_report_between_markers():
    out = f"noise\n{MARK_A}\n{json.dumps({'t::a': 'passed'})}\n{MARK_B}\n"
    assert parse_report(out) == {"t::a": "passed"}
    assert parse_report("no markers") == {}
    assert parse_report(f"{MARK_A}\nnot json\n{MARK_B}") == {}


def test_container_script_applies_patch_only_when_asked():
    with_patch = pytest_script("test_x.py", True, "tests/test_x.py")
    without = pytest_script("test_x.py", False, "tests/test_x.py")
    assert "git apply /solution/solution.patch" in with_patch
    assert "git apply" not in without
    assert "cp /tests/test_x.py tests/test_x.py" in with_patch


def test_feature_tests_run_in_their_own_process_with_the_suite():
    s = pytest_script("test_x.py", True, "tests")
    assert "--ignore=tests/test_x.py" in s and s.count("pytest -c pyproject.toml -p harbor_report") == 2
    assert "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1" in s
    single = pytest_script("test_x.py", False, "tests/test_x.py")
    assert single.count("pytest -c pyproject.toml -p harbor_report") == 1
