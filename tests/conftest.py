import pytest


@pytest.fixture(autouse=True)
def isolated_paths(tmp_path, monkeypatch):
    """Never touch the real replay cache or cost ledger from unit tests."""
    from factory import config

    monkeypatch.setattr(config, "REPLAY_DIR", tmp_path / "replay")
    monkeypatch.setattr(config, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setenv("FACTORY_MODE", "replay")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
