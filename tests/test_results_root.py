"""Regression: every command reads the same configured results folder (exported variable, then .env, then ./results)."""
from atlas.io import results_root


def test_exported_variable_wins_over_dotenv(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(f"ATLAS_RESULTS={tmp_path / 'from-dotenv'}\n", encoding="utf-8")
    monkeypatch.setenv("ATLAS_RESULTS", str(tmp_path / "exported"))
    assert results_root(tmp_path) == tmp_path / "exported"


def test_dotenv_location_then_checkout_default(tmp_path, monkeypatch):
    monkeypatch.delenv("ATLAS_RESULTS", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    # Without configuration the frozen files stay in the checkout.
    assert results_root(tmp_path) == tmp_path / "results"
    # A data-disk location in .env is honored, and reading it does not export the other secrets.
    (tmp_path / ".env").write_text(f"ATLAS_RESULTS={tmp_path / 'data'}\nOPENAI_API_KEY=not-a-key\n", encoding="utf-8")
    assert results_root(tmp_path) == tmp_path / "data"
    import os
    assert "OPENAI_API_KEY" not in os.environ


def test_blank_setting_falls_back_to_checkout(tmp_path, monkeypatch):
    monkeypatch.delenv("ATLAS_RESULTS", raising=False)
    (tmp_path / ".env").write_text("ATLAS_RESULTS=\n", encoding="utf-8")
    assert results_root(tmp_path) == tmp_path / "results"
