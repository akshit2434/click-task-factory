"""Pytest plugin: writes {nodeid: outcome} JSON to $HARBOR_REPORT."""
import json
import os

_out = {}


def pytest_runtest_logreport(report):
    if report.when == "call" or (report.when == "setup" and report.outcome != "passed"):
        _out[report.nodeid] = report.outcome  # passed | failed | skipped


def pytest_sessionfinish(session):
    with open(os.environ["HARBOR_REPORT"], "w") as f:
        json.dump(_out, f)
