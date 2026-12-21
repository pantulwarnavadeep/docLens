"""Putting a question in the docs' words before searching."""

from test_answer import SOURCES, FakeRetriever, ScriptedChat, reply

from doclens.core.answer.engine import AnswerEngine
from doclens.core.answer.rewrite import Rewrite, Rewriter
from doclens.core.llm.router import AllModelsFailed
from doclens.core.retrieval.index import Hit
from doclens.core.retrieval.retriever import Retriever


def said(goal, *queries):
    return {"goal": goal, "queries": list(queries)}


def test_the_reply_is_tidied():
    chat = ScriptedChat(said(" vertical  9:16 canvas ", "canvas size", "How do I go portrait?", ""))
    got = Rewriter(chat, "FableCut").rewrite("How do I go portrait?")
    # The question itself and empty queries are left out; spaces are tidied.
    assert got == Rewrite("vertical 9:16 canvas", ("canvas size",), "fake")
    assert got.texts == ("vertical 9:16 canvas", "canvas size")
    system, user = chat.calls[0]
    assert user.content == "How do I go portrait?"  # only the question goes out
    assert "Do not answer it" in system.content and "FableCut" in system.content


def test_trouble_leaves_the_question_as_it_is():
    class Down:
        def generate(self, *args, **kwargs):
            raise AllModelsFailed([])

    assert Rewriter(Down(), "FableCut").rewrite("q") is None
    assert Rewriter(ScriptedChat("not json"), "FableCut").rewrite("q") is None
    assert Rewriter(ScriptedChat(said("q?")), "FableCut").rewrite("Q") is None  # nothing new


class Searching(FakeRetriever):
    def __init__(self, items):
        super().__init__(items)
        self.also = None

    def retrieve(self, app, query, candidates=30, top_k=6, where=None, also=()):
        self.also = tuple(also)
        return self.items[:top_k]


def test_the_engine_searches_with_both_and_tells_the_model():
    retriever = Searching(SOURCES)
    rewriter = Rewriter(ScriptedChat(said("make the clip play slower", "clip speed")), "FableCut")
    chat = ScriptedChat(reply("Ctrl+Z undoes [1].", [1]))
    engine = AnswerEngine(retriever, chat, "FableCut", rewriter=rewriter)
    answer = engine.answer("fablecut", "slow mo?")
    assert retriever.also == ("make the clip play slower", "clip speed")
    assert answer.rewrite.goal == "make the clip play slower"
    prompt = chat.calls[0][1].content
    assert prompt.endswith(
        "Question: slow mo?\n(Perhaps, in the docs' words: make the clip play slower)"
    )


def test_without_a_rewrite_nothing_changes():
    retriever, chat = Searching(SOURCES), ScriptedChat(reply("Ctrl+Z undoes [1].", [1]))
    answer = AnswerEngine(retriever, chat, "FableCut").answer("fablecut", "undo?")
    assert retriever.also == () and answer.rewrite is None
    assert chat.calls[0][1].content.endswith("Question: undo?")


class Index:
    """Each text finds its own chunks."""

    def __init__(self, found):
        self.found = found

    def search(self, app, query, limit=60, where=None):
        return [Hit(chunk, 1.0) for chunk in self.found.get(query, [])][:limit]


class Reranker:
    """Scores a chunk by the words it shares with the text."""

    def score(self, query, documents):
        asked = set(query.lower().split())
        return [len(asked & set(d.lower().split())) / 10 for d in documents]


def test_the_retriever_fuses_and_keeps_the_better_score():
    a, b = (s.chunk for s in SOURCES[:2])
    a = a.model_copy(update={"text": "slow mo please"})
    b = b.model_copy(update={"text": "clip speed slider"})
    retriever = Retriever(Index({"slow mo?": [a], "clip speed": [b]}), Reranker())
    plain = retriever.retrieve("fablecut", "slow mo?")
    assert [r.chunk.text for r in plain] == ["slow mo please"]
    both = retriever.retrieve("fablecut", "slow mo?", also=["clip speed"])
    assert {r.chunk.text: r.rerank_score for r in both} == {
        "clip speed slider": 0.2,  # against the phrasing
        "slow mo please": 0.1,  # against the question: "mo?" is not "mo"
    }


def test_the_apps_words_are_cleaned_and_cut_to_a_budget():
    from doclens.core.answer.rewrite import vocabulary

    terms = [
        "Export",
        "+ New project",
        "export",
        "`fablecut_patch_project`",
        "project.json schema",
        "OK",
        "Sequences",
        "A very long section title that goes on and on and on",
    ]
    assert vocabulary(terms) == ["Export", "New project", "Sequences"]
    assert vocabulary(["Export", "Sequences"], budget=10) == ["Export"]


def test_the_apps_words_go_into_the_prompt():
    chat = ScriptedChat(said("new sequence"))
    Rewriter(chat, "FableCut", words=["Sequences", "Project bin"]).rewrite("another edit?")
    system = chat.calls[0][0].content
    assert system.endswith("where they mean what the person asks for:\nSequences; Project bin")


def test_a_failure_is_told():
    class Down:
        def generate(self, *args, **kwargs):
            raise AllModelsFailed([])

    rewriter = Rewriter(Down(), "FableCut")
    assert rewriter.rewrite("q") is None and rewriter.failed.startswith("every model")
    ok = Rewriter(ScriptedChat(said("goal")), "FableCut")
    assert ok.rewrite("q") is not None and ok.failed is None
