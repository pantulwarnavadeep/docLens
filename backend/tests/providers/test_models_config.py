"""models.toml: the packaged chain, modes, missing keys and the paid guard."""

import pytest

from doclens.core.llm.ledger import UsageLedger
from doclens.providers.config import ConfigError, build_chain, build_router, load_config

ENV = {
    "GROQ_API_KEY": "gsk_secret",
    "OPENROUTER_API_KEY": "sk-or-secret",
    "OPENROUTER_MODEL": "some/model:free",
}


def names(chain):
    return [m.name for m in chain]


def test_packaged_config_defaults():
    config = load_config()
    assert config.mode == "hybrid"
    assert config.allow_paid is False
    assert config.chains["answer"][0] == "groq-gpt-oss-120b"
    groq = config.models["groq-gpt-oss-120b"].limits
    assert (groq.rpm, groq.rpd, groq.tpm) == (10, 100, 8000)


def test_hybrid_chain_with_keys_and_no_local_model():
    chain, notes = build_chain(load_config(), "answer", ENV)
    assert names(chain) == ["groq-gpt-oss-120b", "groq-gpt-oss-20b", "openrouter-free"]
    assert notes == ["ollama-local: OLLAMA_MODEL is not set"]
    assert chain[2].model == "some/model:free"
    assert chain[2]._options == {"provider": {"data_collection": "deny"}}


def test_modes_filter_cloud_and_local():
    env = {**ENV, "OLLAMA_MODEL": "qwen3:8b"}
    local, _ = build_chain(load_config(), "answer", env, mode="local")
    assert names(local) == ["ollama-local"]
    cloud, notes = build_chain(load_config(), "answer", env, mode="cloud")
    assert "ollama-local" not in names(cloud)
    assert "ollama-local: local model, mode is cloud" in notes


def test_missing_keys_are_noted_by_name_only():
    chain, notes = build_chain(load_config(), "answer", {"OPENROUTER_MODEL": "x:free"})
    assert chain == []
    assert "groq-gpt-oss-120b: GROQ_API_KEY is not set" in notes
    assert "openrouter-free: OPENROUTER_API_KEY is not set" in notes


def test_openrouter_model_without_free_suffix_counts_as_paid():
    env = {**ENV, "OPENROUTER_MODEL": "openai/gpt-5"}
    chain, notes = build_chain(load_config(), "answer", env)
    assert "openrouter-free" not in names(chain)
    assert "openrouter-free: openai/gpt-5 can cost money and allow_paid is off" in notes


def test_no_usable_model_is_an_error_naming_the_reasons():
    with pytest.raises(ConfigError, match="GROQ_API_KEY is not set"):
        build_router(load_config(), "answer", UsageLedger(":memory:"), {})


def test_notes_never_contain_key_values():
    _, notes = build_chain(load_config(), "answer", {**ENV, "OPENROUTER_MODEL": "paid/model"})
    assert not any("secret" in note for note in notes)


def test_bad_config_is_rejected(tmp_path):
    path = tmp_path / "models.toml"
    path.write_text('mode = "turbo"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="mode must be"):
        load_config(path)
    path.write_text('[chains]\nanswer = ["ghost"]\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="unknown models ghost"):
        load_config(path)


def test_env_var_points_at_another_config(tmp_path, monkeypatch):
    path = tmp_path / "mine.toml"
    path.write_text('mode = "local"\n', encoding="utf-8")
    monkeypatch.setenv("DOCLENS_MODELS", str(path))
    assert load_config().mode == "local"
