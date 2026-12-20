import json

from doclens import cli
from doclens.cli import load_env_file
from doclens.core.uigraph.model import graph_file, read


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


def test_a_recording_is_added_to_the_stored_graph(tmp_path, capsys):
    saved = {"role": "button", "name": "File", "scope": [], "locators": []}
    recording = {
        "doclens": "recording",
        "format": 1,
        "app": "fablecut",
        "version": "1",
        "controls": {"file": saved, "open": {**saved, "name": "Open"}},
        "screens": {"a": ["file"], "b": ["file", "open"]},
        "steps": [{"from": "a", "to": "b", "action": "click", "control": "file"}],
    }
    file = tmp_path / "recording.json"
    file.write_text(json.dumps(recording), encoding="utf-8")
    for _ in range(2):  # the second time changes nothing
        assert cli._add_recording("fablecut", file, tmp_path) == 0
        graph = read(graph_file(tmp_path, "fablecut", "1"))
        assert (len(graph.screens), len(graph.steps)) == (2, 1)
    assert cli._add_recording("other", file, tmp_path) == 1
    file.write_text("{}", encoding="utf-8")
    assert cli._add_recording("fablecut", file, tmp_path) == 1
    assert "not a DocLens recording" in capsys.readouterr().err
