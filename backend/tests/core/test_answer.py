"""Answer engine and UI-term grounding, with a fake retriever and a scripted model."""

import json

import pytest

from doclens.core.answer.engine import AnswerEngine, excerpts
from doclens.core.answer.terms import mentions, normalise, supported, ui_terms, unsupported_terms
from doclens.core.interfaces import ChatResult, Usage
from doclens.core.llm.router import Attempt, RoutedResult
from doclens.core.retrieval.retriever import RankedChunk
from doclens.core.schemas import Chunk

EDITING = "| S | Split clip(s) at the playhead |\n| ⇧+Del | Ripple delete — close the gap |"
EXPORT = "**Save as** at the top of the Export dialog names the file. Range: Entire timeline."


def ranked(*texts, score=0.9):
    items = []
    for n, (crumbs, text, audience) in enumerate(texts, 1):
        chunk = Chunk(
            app="fablecut",
            version="1.24.0",
            source_url=f"https://example.test/{n}",
            id=f"c{n}",
            breadcrumb=crumbs,
            text=text,
            content_hash="0" * 64,
            audience=audience,
        )
        items.append(RankedChunk(chunk, score, n, score))
    return items


SOURCES = ranked(
    (["Keyboard shortcuts", "Editing"], EDITING, "user"),
    (["FableCut manual", "Export"], EXPORT, "agent"),
)


class FakeRetriever:
    def __init__(self, items):
        self.items = items

    def retrieve(self, app, query, candidates=30, top_k=6, where=None, also=()):
        return self.items[:top_k]


class ScriptedChat:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls: list[list] = []

    def generate(self, messages, schema=None, max_tokens=1024):
        self.calls.append(list(messages))
        reply = self.replies.pop(0)
        text = reply if isinstance(reply, str) else json.dumps(reply)
        result = ChatResult(text, "fake-model", Usage(100, 20))
        return RoutedResult(result, "fake", [Attempt("fake", "ok")])


def engine(chat, items=SOURCES, **kwargs):
    return AnswerEngine(FakeRetriever(items), chat, "FableCut", **kwargs)


def reply(answer, citations, answerable=True):
    return {"answerable": answerable, "answer": answer, "citations": citations}


# --- terms -----------------------------------------------------------------


def test_normalise_unifies_key_notation():
    assert normalise("Ctrl/⌘+K") == normalise("Cmd+K") == "ctrl+k"
    assert normalise("⇧+Del") == normalise("Shift + Delete") == "shift+delete"
    assert normalise("Ctrl-click") == "ctrl+click"
    assert normalise("Up arrow") == "up"


def test_ui_terms_split_menu_paths_and_read_kbd():
    text = "Open **Export → Range**, press <kbd>S</kbd> then **Shift+Del**."
    assert ui_terms(text) == ["Export", "Range", "Shift+Del", "S"]


def test_supported_handles_notation_and_alternatives():
    assert supported("Shift+Delete", EDITING)
    assert supported("Ctrl+Right", "Ctrl/Cmd+← / → jumps to the next keyframe")
    assert supported("Ctrl+Z / Ctrl+Y", "Undo Ctrl+Z, also Ctrl+Y")
    assert not supported("Ctrl+Z / Ctrl+Q", "Undo Ctrl+Z, also Ctrl+Y")
    assert unsupported_terms("Press **Render Now**.", EDITING) == ["Render Now"]


def test_mentions_needs_short_keys_as_bold_terms():
    assert mentions("Press **S**.", "S")
    assert not mentions("Select the clip's start.", "S")
    assert mentions("Press **Shift+M** or **Alt+Shift+M**.", "Shift+M")
    assert mentions("Use the **padlock** in the header.", "lock|padlock")
    assert mentions("Press **[** to trim.", "[")


def test_mentions_short_words_as_whole_words():
    # Found in the D4 run: these answers were right but graded as missing the fact.
    assert mentions("It leaves a gap on the timeline.", "gap")
    assert mentions("Save it as a\u202f`.zip`.", "zip")
    assert not mentions("The gaps close.", "gap")
    assert mentions("Right\u2011click the track name.", "right-click")


# --- engine ----------------------------------------------------------------


def test_grounded_answer_passes_first_time():
    chat = ScriptedChat(reply("Press **S** to split [1].", [1]))
    answer = engine(chat).answer("fablecut", "how do I split?")
    assert answer.status == "answered"
    assert answer.citations == [1]
    assert answer.grounded
    assert answer.tries == 1
    assert answer.model == "fake"
    assert len(chat.calls) == 1


def test_low_best_score_answers_without_a_model_call():
    chat = ScriptedChat()
    low = ranked((["A"], "unrelated", "user"), score=0.01)
    answer = engine(chat, low, min_score=0.05).answer("fablecut", "dvd?")
    assert answer.status == "not_in_docs"
    assert "below 0.05" in answer.reason
    assert chat.calls == []


def test_model_can_say_not_in_docs():
    chat = ScriptedChat(reply("The docs do not cover DVDs.", [], answerable=False))
    answer = engine(chat).answer("fablecut", "dvd?")
    assert answer.status == "not_in_docs"
    assert answer.grounded


def test_markers_in_text_count_as_citations():
    chat = ScriptedChat(reply("Use **Save as** [2].", []))
    answer = engine(chat).answer("fablecut", "file name?")
    assert answer.citations == [2]
    assert answer.status == "answered"


def test_invalid_citation_is_sent_back_and_fixed():
    chat = ScriptedChat(reply("Press **S** [7].", [7]), reply("Press **S** [1].", [1]))
    answer = engine(chat).answer("fablecut", "split?")
    assert answer.citations == [1]
    assert answer.tries == 2
    feedback = chat.calls[1][-1].content
    assert "citations [7] do not match any excerpt" in feedback


def test_made_up_term_is_flagged_after_one_retry():
    bad = reply("Click **Render Now** [1].", [1])
    chat = ScriptedChat(bad, bad)
    answer = engine(chat).answer("fablecut", "export?")
    assert answer.status == "answered"
    assert answer.unsupported == ["Render Now"]
    assert not answer.grounded
    assert answer.tries == 2
    assert "appear in no excerpt" in chat.calls[1][-1].content


def test_term_from_an_uncited_excerpt_is_miscited():
    chat = ScriptedChat(reply("Use **Save as** [1].", [1]), reply("Use **Save as** [1].", [1]))
    answer = engine(chat).answer("fablecut", "file name?")
    assert answer.miscited == ["Save as"]
    assert answer.unsupported == []
    assert "cite the excerpt that contains" in chat.calls[1][-1].content


def test_answer_without_citations_is_rejected():
    chat = ScriptedChat(reply("Press S.", []), reply("Press **S** [1].", [1]))
    answer = engine(chat).answer("fablecut", "split?")
    assert answer.tries == 2
    assert "must cite at least one" in chat.calls[1][-1].content


def test_non_json_twice_fails():
    chat = ScriptedChat("Sure! Press S.", "Still not JSON")
    answer = engine(chat).answer("fablecut", "split?")
    assert answer.status == "failed"
    assert answer.tries == 2


def test_json_inside_a_fence_or_after_thinking_is_read():
    text = (
        "<think>hmm {not json}</think>\n```json\n"
        + json.dumps(reply("Press **S** [1].", [1]))
        + "\n```"
    )
    answer = engine(ScriptedChat(text)).answer("fablecut", "split?")
    assert answer.status == "answered"


def test_extra_fields_are_rejected():
    chat = ScriptedChat(
        {**reply("Press **S** [1].", [1]), "confidence": 1},
        reply("Press **S** [1].", [1]),
    )
    assert engine(chat).answer("fablecut", "split?").tries == 2


def test_prompt_numbers_excerpts_and_marks_agent_docs():
    text = excerpts(SOURCES)
    assert text.startswith("[1] Keyboard shortcuts > Editing (user docs)")
    assert "[2] FableCut manual > Export (agent docs)" in text


def test_prompt_holds_only_question_and_doc_text():
    chat = ScriptedChat(reply("Press **S** [1].", [1]))
    engine(chat).answer("fablecut", "how do I split?")
    system, user = chat.calls[0]
    assert system.role == "system" and "FableCut" in system.content
    assert user.content.endswith("Question: how do I split?")
    assert EDITING in user.content


@pytest.mark.parametrize("bad", [0, -1, 3])
def test_out_of_range_citations_are_invalid(bad):
    chat = ScriptedChat(reply("**S** [1]", [1, bad]), reply("**S** [1]", [1]))
    assert engine(chat).answer("fablecut", "q").tries == 2
