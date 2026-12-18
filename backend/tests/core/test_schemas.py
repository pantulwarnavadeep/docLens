from datetime import UTC, date, datetime

import pytest
from pydantic import BaseModel, ValidationError

from doclens.core.schemas import ActionLog, Chunk, Manifest, UIAction

SOURCE = {
    "app": "claude-code",
    "version": "2.1.0",
    "source_url": "https://code.claude.com/docs/en/settings",
}
STEP = {"label": "/config", "menu_path": None, "shortcut": None, "element_type": "command"}

VALID: dict[type[BaseModel], dict] = {
    Chunk: {
        **SOURCE,
        "id": "settings-0",
        "breadcrumb": ["Settings", "Scopes"],
        "text": "Claude Code reads settings from JSON files.",
        "content_hash": "a" * 64,
    },
    UIAction: {**SOURCE, "task": "Open settings", "steps": [STEP]},
    Manifest: {
        "app": "claude-code",
        "domains": ["code.claude.com"],
        "version": "2.1.0",
        "crawl_date": date(2026, 12, 17),
        "summary": "Agentic coding tool.",
        "nav_map": [{"title": "Docs", "children": [{"title": "Settings"}]}],
    },
    ActionLog: {
        "ts": datetime(2026, 12, 17, tzinfo=UTC),
        "app": "claude-code",
        "task": "Open settings",
        "step": 0,
        "mode": "guide",
        "target": "/config",
        "result": "success",
        "confirmed_by_user": False,
    },
}


@pytest.mark.parametrize("model", VALID, ids=lambda m: m.__name__)
def test_json_round_trip(model):
    instance = model.model_validate(VALID[model])
    assert model.model_validate_json(instance.model_dump_json()) == instance


@pytest.mark.parametrize("model", VALID, ids=lambda m: m.__name__)
def test_unknown_fields_are_rejected(model):
    with pytest.raises(ValidationError) as error:
        model.model_validate({**VALID[model], "surprise": 1})
    assert [e["type"] for e in error.value.errors()] == ["extra_forbidden"]


@pytest.mark.parametrize("model", [Chunk, UIAction], ids=lambda m: m.__name__)
@pytest.mark.parametrize("field", ["app", "version", "source_url"])
def test_provenance_is_required(model, field):
    data = {k: v for k, v in VALID[model].items() if k != field}
    with pytest.raises(ValidationError) as error:
        model.model_validate(data)
    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize(
    ("model", "change"),
    [
        (Chunk, {"content_hash": "not-a-hash"}),
        (Chunk, {"text": "   "}),
        (UIAction, {"source_url": "not a url"}),
        (UIAction, {"steps": []}),
        (UIAction, {"steps": [{**STEP, "element_type": "hologram"}]}),
        (UIAction, {"steps": [{**STEP, "menu_path": []}]}),
        (Manifest, {"domains": []}),
        (ActionLog, {"ts": datetime(2026, 12, 17)}),
        (ActionLog, {"mode": "yolo"}),
    ],
)
def test_bad_values_are_rejected(model, change):
    with pytest.raises(ValidationError):
        model.model_validate({**VALID[model], **change})
