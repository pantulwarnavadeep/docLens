from doclens.cli import load_env_file


def test_env_file_fills_only_unset_variables(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text(
        "# comment\nDOCLENS_A=one\nDOCLENS_B = 'two'\nDOCLENS_EMPTY=\nnot a pair\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("DOCLENS_A", raising=False)
    monkeypatch.setenv("DOCLENS_B", "kept")
    monkeypatch.delenv("DOCLENS_EMPTY", raising=False)
    load_env_file(env)
    import os

    assert os.environ["DOCLENS_A"] == "one"
    assert os.environ["DOCLENS_B"] == "kept"
    assert "DOCLENS_EMPTY" not in os.environ
    monkeypatch.delenv("DOCLENS_A")


def test_missing_env_file_is_ignored(tmp_path):
    load_env_file(tmp_path / "absent.env")
