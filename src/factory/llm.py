"""Anthropic client with a replay cache, a cost ledger and a hard budget.

Every model response is stored under replay/llm/<hash>.json, keyed by a hash of the request.
With no API key (or FACTORY_MODE=replay) the cache is the only source, so a run is free and
reproduces the same output. The ledger records the cost of every paid call.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from . import config

T = TypeVar("T", bound=BaseModel)


class BudgetExceeded(RuntimeError):
    pass


class ReplayMiss(RuntimeError):
    pass


def request_hash(payload: dict[str, Any]) -> str:
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()[:24]


def ledger_total(path: Path | None = None) -> float:
    path = path or config.LEDGER_PATH
    if not path.exists():
        return 0.0
    total = 0.0
    for line in path.read_text().splitlines():
        if line.strip():
            total += json.loads(line).get("cost_usd", 0.0)
    return round(total, 4)


def ledger_add(entry: dict[str, Any], path: Path | None = None) -> None:
    path = path or config.LEDGER_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")


def check_budget() -> None:
    total = ledger_total()
    if total >= config.BUDGET_STOP_USD:
        raise BudgetExceeded(
            f"spent USD {total:.2f}, stop limit USD {config.BUDGET_STOP_USD:.2f}"
        )


def resolve_mode(mode: str | None = None) -> str:
    """live: call the API on a cache miss. replay: cache only."""
    mode = mode or os.environ.get("FACTORY_MODE", "auto")
    if mode == "auto":
        return "live" if os.environ.get("ANTHROPIC_API_KEY") else "replay"
    return mode


@dataclass
class RunLog:
    """Everything that costs money or time in one run; written to run.json."""

    calls: list[dict[str, Any]] = field(default_factory=list)

    def add(self, rec: dict[str, Any]) -> None:
        self.calls.append(rec)

    @property
    def cost(self) -> float:
        return round(sum(c.get("cost_usd", 0.0) for c in self.calls if not c.get("replayed")), 4)

    @property
    def replayed_cost(self) -> float:
        """What the replayed calls cost when they were first made."""
        return round(sum(c.get("cost_usd", 0.0) for c in self.calls if c.get("replayed")), 4)


class Cache:
    def __init__(self, kind: str):
        self.dir = config.REPLAY_DIR / kind
        self._labels: dict[str, str] | None = None

    def path(self, key: str) -> Path:
        return self.dir / f"{key}.json"

    def get(self, key: str) -> dict[str, Any] | None:
        p = self.path(key)
        if p.exists():
            return json.loads(p.read_text())
        return None

    def put(self, key: str, rec: dict[str, Any]) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path(key).write_text(json.dumps(rec, indent=1, ensure_ascii=False, sort_keys=True))
        if self._labels is not None:
            self._labels[rec["label"]] = key

    def by_label(self, label: str) -> dict[str, Any] | None:
        if self._labels is None:
            self._labels = {}
            for p in sorted(self.dir.glob("*.json")) if self.dir.exists() else []:
                self._labels[json.loads(p.read_text())["label"]] = p.stem
        key = self._labels.get(label)
        return self.get(key) if key else None


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """JSON schema the API accepts for structured output (additionalProperties false)."""
    schema = model.model_json_schema()

    def fix(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object" or "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node.get("properties", {}).keys())
            for k in ("minLength", "maxLength", "minimum", "maximum", "minItems", "maxItems",
                      "default", "title"):
                if k in node and not isinstance(node[k], dict):
                    node.pop(k)
            for v in node.values():
                fix(v)
        elif isinstance(node, list):
            for v in node:
                fix(v)

    fix(schema)
    return schema


class LLM:
    def __init__(self, log: RunLog, mode: str | None = None):
        self.log = log
        self.mode = resolve_mode(mode)
        self.cache = Cache("llm")
        self._client: Any = None

    @property
    def client(self) -> Any:
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic(max_retries=4, timeout=900)
        return self._client

    def complete(
        self,
        *,
        label: str,
        model: str,
        system: str,
        user: str,
        schema: type[T] | None = None,
        effort: str = "medium",
        max_tokens: int = 16000,
    ) -> str | T:
        req = {
            "model": model,
            "system": system,
            "user": user,
            "schema": strict_schema(schema) if schema else None,
            "effort": effort,
            "max_tokens": max_tokens,
        }
        key = request_hash(req)
        hit = self.cache.get(key)
        drift = False
        if hit is None and self.mode == "replay":
            hit = self.cache.by_label(label)
            drift = hit is not None
            if hit is None:
                raise ReplayMiss(f"no cached response for call '{label}' (hash {key})")
        if hit is not None:
            self.log.add(
                {
                    "kind": "llm", "label": label, "model": model, "replayed": True,
                    "replay_drift": drift, "cost_usd": hit["cost_usd"], "usage": hit["usage"],
                    "seconds": hit.get("seconds", 0), "key": hit["key"],
                }
            )
            return self._parse(hit["text"], schema)

        check_budget()
        t0 = time.time()
        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        out_cfg: dict[str, Any] = {"effort": effort}
        if schema:
            out_cfg["format"] = {"type": "json_schema", "schema": req["schema"]}
        kwargs["output_config"] = out_cfg
        msg = None
        for attempt in range(5):  # connection drops are infrastructure, not a quality result
            try:
                with self.client.messages.stream(**kwargs) as stream:
                    msg = stream.get_final_message()
                break
            except Exception as e:
                if type(e).__name__ not in ("APIConnectionError", "APITimeoutError", "InternalServerError",
                                            "OverloadedError") or attempt == 4:
                    raise
                time.sleep(5 * 2**attempt)
        assert msg is not None
        if msg.stop_reason in ("refusal", "max_tokens"):
            raise RuntimeError(f"call '{label}' stopped: {msg.stop_reason}")
        text = "".join(b.text for b in msg.content if b.type == "text")
        u = msg.usage
        usage = {
            "input": u.input_tokens,
            "output": u.output_tokens,
            "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,
            "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0,
        }
        cost = config.cost_usd(model, usage["input"], usage["output"], usage["cache_read"],
                               usage["cache_write"])
        secs = round(time.time() - t0, 1)
        rec = {
            "key": key, "label": label, "model": model, "request": req, "text": text,
            "usage": usage, "cost_usd": round(cost, 5), "seconds": secs,
        }
        self.cache.put(key, rec)
        ledger_add({"label": label, "model": model, "cost_usd": round(cost, 5), "kind": "llm",
                    "usage": usage})
        self.log.add({"kind": "llm", "label": label, "model": model, "replayed": False,
                      "replay_drift": False, "cost_usd": round(cost, 5), "usage": usage,
                      "seconds": secs, "key": key})
        return self._parse(text, schema)

    @staticmethod
    def _parse(text: str, schema: type[T] | None) -> str | T:
        if schema is None:
            return text
        return schema.model_validate_json(text)
