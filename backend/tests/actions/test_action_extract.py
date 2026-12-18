import json

import pytest

from doclens.actions.extract import SCHEMA, check_reply, extract_page, split_page
from doclens.interfaces import JsonReply, Usage
from doclens.storage.pages import Page

PAGE_TEXT = """\
# Settings

> Configure the app.

## Change the theme

Run `/config`, then pick **Theme**. Press `Ctrl + T` to toggle it quickly.
"""


def page(markdown: str = PAGE_TEXT, url: str = "https://docs.example.com/settings") -> Page:
    return Page(
        app="demo",
        source_url=url,
        title="Settings",
        markdown=markdown,
        content_hash="a" * 64,
        version="1.2.3",
        fetched_at="2026-12-01T00:00:00+00:00",
    )


def reply(*actions: dict, stop_reason: str = "end_turn") -> JsonReply:
    return JsonReply(json.dumps({"actions": list(actions)}), stop_reason, Usage(10, 5))


def action(path=("/config", "Theme"), shortcut="Ctrl+T", element_type="command") -> dict:
    return {
        "task": "Change the theme",
        "steps": [
            {
                "label": "Open the theme setting",
                "menu_path": list(path) if path is not None else None,
                "shortcut": shortcut,
                "element_type": element_type,
            }
        ],
    }


class ScriptedModel:
    """Returns queued replies and records every request."""

    name = "scripted"

    def __init__(self, *replies: JsonReply) -> None:
        self.replies = list(replies)
        self.requests: list[dict] = []

    async def generate(self, *, system, document, instruction, schema) -> JsonReply:
        self.requests.append({"document": document, "instruction": instruction})
        return self.replies.pop(0)


async def test_valid_reply_becomes_sourced_actions():
    model = ScriptedModel(reply(action()))
    result = await extract_page(page(), model)
    assert result.valid
    [found] = result.actions
    assert (found.app, found.version, str(found.source_url)) == (
        "demo",
        "1.2.3",
        "https://docs.example.com/settings",
    )
    assert found.steps[0].menu_path == ["/config", "Theme"]
    assert len(model.requests) == 1
    assert "URL: https://docs.example.com/settings" in model.requests[0]["document"]


async def test_page_with_no_actions_is_valid():
    result = await extract_page(page(), ScriptedModel(reply()))
    assert result.valid and result.actions == []


async def test_invented_label_is_retried_with_the_error():
    model = ScriptedModel(reply(action(path=("/config", "Appearance"))), reply(action()))
    result = await extract_page(page(), model)
    assert result.valid
    assert result.parts[0].attempts == 2
    assert "'Appearance' is not in the page" in model.requests[1]["instruction"]
    assert result.usage == Usage(20, 10)


async def test_second_failure_rejects_the_part():
    model = ScriptedModel(reply(action(shortcut="Ctrl+K")), reply(action(shortcut="Ctrl+K")))
    result = await extract_page(page(), model)
    assert not result.valid
    assert result.actions == []
    assert "shortcut 'Ctrl+K' is not in the page" in result.errors[0]
    assert len(model.requests) == 2


async def test_one_bad_action_rejects_the_whole_part():
    # Keeping the good half would accept output that failed validation.
    good, bad = action(), action(path=("Preferences",))
    result = await extract_page(page(), ScriptedModel(reply(good, bad), reply(good, bad)))
    assert not result.valid and result.actions == []


@pytest.mark.parametrize(
    ("text", "stop_reason", "message"),
    [
        ("{not json", "end_turn", "not JSON"),
        (json.dumps({"actions": [action()]}), "max_tokens", "stopped early (max_tokens)"),
        (json.dumps({"actions": [action()]}), "refusal", "stopped early (refusal)"),
        (json.dumps({"actions": [], "notes": "x"}), "end_turn", "Extra inputs"),
        (json.dumps({"actions": [action(element_type="slider")]}), "end_turn", "element_type"),
        (json.dumps({"actions": [{"task": "x", "steps": []}]}), "end_turn", "at least 1"),
        (json.dumps({"actions": [action(path=())]}), "end_turn", "at least 1"),
        (json.dumps([]), "end_turn", "valid dictionary"),
    ],
)
def test_bad_replies_are_rejected(text, stop_reason, message):
    actions, errors = check_reply(text, stop_reason, page(), PAGE_TEXT)
    assert actions == []
    assert any(message in error for error in errors), errors


def test_enum_case_is_the_only_repair():
    actions, errors = check_reply(
        json.dumps({"actions": [action(element_type="Command")]}), "end_turn", page(), PAGE_TEXT
    )
    assert errors == [] and actions[0].steps[0].element_type == "command"


@pytest.mark.parametrize("shortcut", ["Ctrl+T", "ctrl + t", "`Ctrl+T`"])
def test_grounding_ignores_spacing_case_and_markup(shortcut):
    _, errors = check_reply(
        json.dumps({"actions": [action(shortcut=shortcut)]}), "end_turn", page(), PAGE_TEXT
    )
    assert errors == []


def test_nulls_need_no_grounding():
    actions, errors = check_reply(
        json.dumps({"actions": [action(path=None, shortcut=None)]}), "end_turn", page(), PAGE_TEXT
    )
    assert errors == [] and actions[0].steps[0].menu_path is None


def test_grounding_uses_the_part_the_model_saw():
    # "Theme" is elsewhere on the page but not in this part.
    actions, errors = check_reply(
        json.dumps({"actions": [action()]}), "end_turn", page(), "# Settings\nRun `/config`."
    )
    assert actions == []
    assert any("'Theme'" in error for error in errors)


async def test_long_page_is_sent_in_parts_and_one_bad_part_is_dropped():
    sections = [f"## Section {n}\n\nRun `/config`, then pick **Theme**.\n\n" for n in range(3)]
    markdown = "# Settings\n\n" + "".join(sections)
    long_page = page(markdown)
    parts = split_page(markdown, limit=70)
    assert len(parts) == 3

    model = ScriptedModel(
        reply(action(shortcut=None)),
        reply(action(shortcut="Ctrl+Q")),
        reply(action(shortcut="Ctrl+Q")),
        reply(action(shortcut=None)),
    )
    result = await extract_page(long_page, model, max_part_chars=70)
    assert [len(part.errors) > 0 for part in result.parts] == [False, True, False]
    assert len(result.actions) == 2
    assert not result.valid
    assert "Part 2 of 3" in model.requests[1]["document"]
    assert result.errors[0].startswith("part 2:")


def test_split_keeps_fences_whole_and_loses_nothing():
    fence = "```bash\n" + "".join(f"## not a heading {n}\n" for n in range(20)) + "```\n"
    markdown = "# Title\n\nintro\n\n## A\n\n" + fence + "\n## B\n\ntext\n"
    parts = split_page(markdown, limit=120)
    assert any(fence in part for part in parts)
    rebuilt = parts[0] + "".join(part.removeprefix("# Title (continued)\n\n") for part in parts[1:])
    assert rebuilt == markdown
    assert all(part.startswith("# Title") for part in parts)


def test_split_falls_back_to_lines_for_huge_tables():
    table = "| a | b |\n| - | - |\n" + "".join(f"| {n} | x |\n" for n in range(200))
    parts = split_page("# T\n\n" + table, limit=500)
    assert len(parts) > 1
    assert all(len(part) <= 500 + len("# T (continued)\n\n") for part in parts)


def test_schema_fits_structured_output_rules():
    def objects(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                yield node
            for value in node.values():
                yield from objects(value)
        elif isinstance(node, list):
            for value in node:
                yield from objects(value)

    for obj in objects(SCHEMA):
        assert obj["additionalProperties"] is False
        assert set(obj["required"]) == set(obj["properties"])
    text = json.dumps(SCHEMA)
    for unsupported in ("minLength", "maxLength", "maxItems", "oneOf", "minimum"):
        assert unsupported not in text
