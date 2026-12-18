import json
from dataclasses import replace
from datetime import date

import pytest

from doclens.actions.manifest import (
    build_manifest,
    dedupe,
    latest_version,
    nav_map,
    summarize,
    write_outputs,
)
from doclens.actions.run import extract_pages
from doclens.apps import AppConfig
from doclens.interfaces import JsonReply, Usage
from doclens.llm.claude import FALLBACK_BETA, ClaudeJson, cost
from doclens.schemas import Manifest, UIAction
from doclens.storage.actions import ActionStore
from doclens.storage.pages import Page

PREFIX = "https://docs.example.com/en/"


def page(slug: str, text: str = "Run `/config`.", content_hash: str = "a", **kw) -> Page:
    return Page(
        app="demo",
        source_url=PREFIX + slug,
        title=slug.split("/")[-1].title(),
        markdown=f"# {slug}\n\n> About {slug}.\n\n{text}\n",
        content_hash=content_hash * 64,
        version=kw.get("version", "1.0.0"),
        fetched_at=kw.get("fetched_at", "2026-12-01T10:00:00+00:00"),
    )


ONE_ACTION = json.dumps(
    {
        "actions": [
            {
                "task": "Open settings",
                "steps": [
                    {
                        "label": "Type the command",
                        "menu_path": ["/config"],
                        "shortcut": None,
                        "element_type": "command",
                    }
                ],
            }
        ]
    }
)


class CountingModel:
    def __init__(self, name: str = "fake@low", fail_on: str | None = None) -> None:
        self.name = name
        self.fail_on = fail_on
        self.calls: list[str] = []

    async def generate(self, *, system, document, instruction, schema) -> JsonReply:
        self.calls.append(document)
        if self.fail_on and self.fail_on in document:
            raise ConnectionError("network down")
        return JsonReply(ONE_ACTION, "end_turn", Usage(100, 20))


@pytest.fixture
def store():
    actions = ActionStore(":memory:")
    yield actions
    actions.close()


async def test_extracts_and_stores_each_page(store):
    pages = [page("a"), page("b")]
    report = await extract_pages(pages, store, CountingModel())
    assert len(report.results) == 2 and all(r.valid for r in report.results)
    assert report.usage == Usage(200, 40)
    stored = store.maps("demo")
    assert set(stored) == {PREFIX + "a", PREFIX + "b"}
    assert stored[PREFIX + "a"].actions[0].task == "Open settings"
    assert stored[PREFIX + "a"].extractor == "fake@low|extractor-1"


async def test_rerun_skips_unchanged_and_redoes_changed(store):
    await extract_pages([page("a"), page("b")], store, CountingModel())
    model = CountingModel()
    report = await extract_pages([page("a"), page("b", content_hash="b")], store, model)
    assert report.unchanged == [PREFIX + "a"]
    assert len(model.calls) == 1 and PREFIX + "b" in model.calls[0]


async def test_new_model_or_redo_extracts_again(store):
    await extract_pages([page("a")], store, CountingModel())
    other = CountingModel(name="fake@high")
    assert len((await extract_pages([page("a")], store, other)).results) == 1
    again = CountingModel(name="fake@high")
    assert len((await extract_pages([page("a")], store, again, redo=True)).results) == 1


async def test_pages_gone_from_the_site_lose_their_maps(store):
    await extract_pages([page("a"), page("b")], store, CountingModel())
    report = await extract_pages([page("a")], store, CountingModel(), all_pages=[page("a")])
    assert report.removed == [PREFIX + "b"]
    assert set(store.maps("demo")) == {PREFIX + "a"}


async def test_failed_request_keeps_the_old_map(store):
    await extract_pages([page("a")], store, CountingModel())
    changed = page("a", content_hash="c")
    report = await extract_pages([changed, page("b")], store, CountingModel(fail_on=PREFIX + "a"))
    assert list(report.errored) == [PREFIX + "a"]
    assert "ConnectionError" in report.errored[PREFIX + "a"]
    assert store.maps("demo")[PREFIX + "a"].content_hash == "a" * 64
    assert PREFIX + "b" in store.maps("demo")


def ui_action(task: str, slug: str) -> UIAction:
    return UIAction.model_validate(
        {
            "app": "demo",
            "version": "1.0.0",
            "source_url": PREFIX + slug,
            "task": task,
            "steps": [
                {
                    "label": "Type it",
                    "menu_path": ["/config"],
                    "shortcut": None,
                    "element_type": "command",
                }
            ],
        }
    )


def test_dedupe_keeps_first_url_and_ignores_case_and_punctuation():
    unique = dedupe(
        [
            ui_action("Open settings.", "b"),
            ui_action("open Settings", "a"),
            ui_action("Change theme", "c"),
        ]
    )
    assert [(a.task, str(a.source_url)) for a in unique] == [
        ("open Settings", PREFIX + "a"),
        ("Change theme", PREFIX + "c"),
    ]


def test_nav_map_groups_by_path():
    tree = nav_map([page("overview"), page("sdk/python"), page("sdk/typescript")], PREFIX)
    assert [node.title for node in tree] == ["Overview", "sdk"]
    sdk = tree[1]
    assert sdk.url is None
    assert [str(child.url) for child in sdk.children] == [
        PREFIX + "sdk/python",
        PREFIX + "sdk/typescript",
    ]


def test_latest_version_compares_numerically():
    pages = [page("a", version="2.1.99"), page("b", version="2.1.351"), page("c", version="2.1.4")]
    assert latest_version(pages) == "2.1.351"


def test_manifest_and_outputs_round_trip(tmp_path):
    config = AppConfig(
        app="demo", domains=("docs.example.com",), root_url=PREFIX, url_prefix=PREFIX
    )
    pages = [
        page("a", fetched_at="2026-12-01T10:00:00+00:00"),
        page("b", fetched_at="2026-12-03T09:00:00+00:00"),
    ]
    manifest = build_manifest(config, pages, "1.0.0", "A demo product.")
    assert manifest.crawl_date == date(2026, 12, 3)
    write_outputs(tmp_path, manifest, [ui_action("Open settings", "a")])
    assert Manifest.model_validate_json((tmp_path / "manifest.json").read_text()) == manifest
    [stored] = json.loads((tmp_path / "ui_actions.json").read_text())
    assert UIAction.model_validate(stored).task == "Open settings"


class SummaryModel:
    name = "summary"

    def __init__(self, text: str, stop_reason: str = "end_turn") -> None:
        self.reply = JsonReply(text, stop_reason, Usage())
        self.document = ""

    async def generate(self, *, system, document, instruction, schema) -> JsonReply:
        self.document = document
        return self.reply


async def test_summary_uses_titles_and_descriptions():
    model = SummaryModel(json.dumps({"summary": " A demo tool. "}))
    assert await summarize([page("a")], model) == "A demo tool."
    assert "- A: About a." in model.document


@pytest.mark.parametrize(
    ("text", "stop_reason"),
    [
        (json.dumps({"summary": "x", "extra": 1}), "end_turn"),
        (json.dumps({"summary": 3}), "end_turn"),
        (json.dumps({"summary": "x"}), "max_tokens"),
    ],
)
async def test_bad_summary_is_rejected(text, stop_reason):
    with pytest.raises(ValueError):
        await summarize([page("a")], SummaryModel(text, stop_reason))


class FakeStream:
    def __init__(self, message):
        self.message = message

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get_final_message(self):
        return self.message


class FakeAnthropic:
    """Records the request; returns a canned message."""

    def __init__(self, message):
        self.kwargs: dict = {}
        outer = self

        class Messages:
            def stream(self, **kwargs):
                outer.kwargs = kwargs
                return FakeStream(message)

        class Beta:
            messages = Messages()

        self.beta = Beta()


async def test_claude_request_shape():
    from types import SimpleNamespace as NS

    message = NS(
        content=[NS(type="thinking", thinking=""), NS(type="text", text='{"actions": []}')],
        stop_reason="end_turn",
        usage=NS(
            input_tokens=7,
            output_tokens=3,
            cache_read_input_tokens=None,
            cache_creation_input_tokens=1000,
        ),
    )
    client = FakeAnthropic(message)
    model = ClaudeJson(client, effort="low", cache_document=True)
    reply = await model.generate(system="S", document="DOC", instruction="DO", schema={"x": 1})
    assert reply == JsonReply('{"actions": []}', "end_turn", Usage(7, 3, 0, 1000))
    sent = client.kwargs
    assert sent["model"] == "claude-opus-5-5"
    assert sent["output_config"] == {
        "effort": "low",
        "format": {"type": "json_schema", "schema": {"x": 1}},
    }
    assert sent["betas"] == [FALLBACK_BETA] and sent["fallbacks"] == "default"
    document, instruction = sent["messages"][0]["content"]
    assert document == {"type": "text", "text": "DOC", "cache_control": {"type": "ephemeral"}}
    assert instruction == {"type": "text", "text": "DO"}
    assert "thinking" not in sent and "tool_choice" not in sent
    assert model.name == "claude-opus-5-5@low"


def test_cost_estimate():
    usage = Usage(
        input_tokens=1_000_000,
        output_tokens=100_000,
        cache_read_tokens=1_000_000,
        cache_write_tokens=0,
    )
    assert cost("claude-opus-5-5", usage) == pytest.approx(4 + 2 + 0.2)
    assert cost("unknown", usage) is None


def test_page_dataclass_replace_is_available():
    # Guards the test helper: Page stays a frozen dataclass.
    assert replace(page("a"), title="X").title == "X"


async def test_document_is_not_cached_by_default():
    from types import SimpleNamespace as NS

    message = NS(
        content=[NS(type="text", text="{}")],
        stop_reason="end_turn",
        usage=NS(
            input_tokens=1,
            output_tokens=1,
            cache_read_input_tokens=0,
            cache_creation_input_tokens=0,
        ),
    )
    client = FakeAnthropic(message)
    await ClaudeJson(client).generate(system="S", document="D", instruction="I", schema={})
    assert client.kwargs["messages"][0]["content"][0] == {"type": "text", "text": "D"}
