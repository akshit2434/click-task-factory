import json

import pytest
from pydantic import BaseModel

from factory import config
from factory.llm import (
    LLM,
    BudgetExceeded,
    Cache,
    ReplayMiss,
    RunLog,
    check_budget,
    ledger_add,
    ledger_total,
    request_hash,
    resolve_mode,
    strict_schema,
)


class Out(BaseModel):
    names: list[str]
    n: int = 3


def test_request_hash_is_stable_and_order_free():
    assert request_hash({"a": 1, "b": 2}) == request_hash({"b": 2, "a": 1})
    assert request_hash({"a": 1}) != request_hash({"a": 2})


def test_strict_schema_closes_objects():
    s = strict_schema(Out)
    assert s["additionalProperties"] is False
    assert s["required"] == ["names", "n"]
    assert "default" not in s["properties"]["n"]


def test_mode_defaults_to_replay_without_key(monkeypatch):
    monkeypatch.delenv("FACTORY_MODE", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert resolve_mode() == "replay"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert resolve_mode() == "live"


def _seed(label="t", **req):
    base = {"model": config.HAIKU, "system": "s", "user": "u", "schema": None, "effort": "low",
            "max_tokens": 100}
    base.update(req)
    key = request_hash(base)
    Cache("llm").put(key, {"key": key, "label": label, "text": "hello", "usage": {"input": 1, "output": 1},
                           "cost_usd": 0.01, "seconds": 1})
    return key


def test_replay_serves_cache_and_marks_call_replayed():
    _seed()
    log = RunLog()
    out = LLM(log, "replay").complete(label="t", model=config.HAIKU, system="s", user="u", effort="low",
                                      max_tokens=100)
    assert out == "hello"
    assert log.calls[0]["replayed"] and log.cost == 0.0 and log.replayed_cost == 0.01


def test_replay_miss_raises_and_label_fallback_is_flagged():
    _seed(label="same-call")
    llm = LLM(RunLog(), "replay")
    with pytest.raises(ReplayMiss):
        llm.complete(label="nope", model=config.HAIKU, system="s", user="other", effort="low", max_tokens=100)
    out = llm.complete(label="same-call", model=config.HAIKU, system="s", user="changed text", effort="low",
                       max_tokens=100)
    assert out == "hello" and llm.log.calls[-1]["replay_drift"]


def test_structured_output_is_validated():
    req = {"model": config.HAIKU, "system": "s", "user": "u", "schema": strict_schema(Out),
           "effort": "low", "max_tokens": 100}
    key = request_hash(req)
    Cache("llm").put(key, {"key": key, "label": "o", "text": json.dumps({"names": ["a"], "n": 2}),
                           "usage": {}, "cost_usd": 0.0, "seconds": 0})
    r = LLM(RunLog(), "replay").complete(label="o", model=config.HAIKU, system="s", user="u", schema=Out,
                                         effort="low", max_tokens=100)
    assert r.names == ["a"] and r.n == 2


def test_budget_stop(monkeypatch):
    ledger_add({"cost_usd": config.BUDGET_STOP_USD - 1})
    check_budget()
    ledger_add({"cost_usd": 2.0})
    assert ledger_total() > config.BUDGET_STOP_USD
    with pytest.raises(BudgetExceeded):
        check_budget()


def test_cost_formula():
    assert config.cost_usd(config.OPUS, 1_000_000, 1_000_000) == pytest.approx(24.0)
    assert config.cost_usd(config.HAIKU, 1_000_000, 0) == pytest.approx(0.10)
