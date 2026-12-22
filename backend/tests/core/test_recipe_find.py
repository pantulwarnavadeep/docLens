"""Which recipe a question asks for (R3): the finder, its place in the guide, its eval."""

from test_answer import SOURCES, FakeRetriever, ScriptedChat
from test_guide import reply, step
from test_match import ENTRIES, catalog, page
from test_recipes import EXPORT
from test_rewrite import said

from doclens.core.answer.rewrite import Rewriter
from doclens.core.evals.recipe_match import Outcome, tally
from doclens.core.evals.wording import Case
from doclens.core.guide.candidates import words
from doclens.core.guide.plan import GuideEngine
from doclens.core.recipes.checked import Checked, RecipeResult, working
from doclens.core.recipes.find import Found, RecipeFinder
from doclens.core.recipes.model import Recipe

UNLINK = {
    "id": "unlink-clip",
    "goal": "Unlink",
    "asks": ["split a video from its audio"],
    "steps": [{"say": "Right-click the clip.", "control": "ctx:clip:unlink"}],
}


class WordReranker:
    """Scores by the share of the query's words that the text has, 0 to 1."""

    name = "words"

    def __init__(self):
        self.read: list[int] = []

    def score(self, query, documents):
        self.read.append(len(documents))
        asked = words(query)
        return [len(asked & words(d)) / max(len(asked), 1) for d in documents]


def finder(*more, **tuning):
    recipes = [Recipe(**EXPORT), Recipe(**UNLINK), *more]
    return RecipeFinder(recipes, WordReranker(), **tuning)


def test_a_question_a_recipe_clearly_fits_finds_it():
    found = finder().find("save my video as mp4")
    assert found.recipe is not None and found.recipe.id == "export-video"
    assert found.ranked[0] == ("export-video", 1.0) and "export-video" in found.why


def test_below_the_bar_or_too_close_to_the_next_none_is_chosen():
    assert finder().find("change the colour of a title").recipe is None
    twin = Recipe(**{**EXPORT, "id": "export-twin"})  # reads the same as export-video
    found = finder(twin).find("save my video as mp4")
    assert found.recipe is None and "is not clear of" in found.why
    assert finder().find("unlink the clip").recipe.id == "unlink-clip"


def test_another_phrasing_counts_as_well():
    assert finder().find("detach the sound").recipe is None
    found = finder().find("detach the sound", ["split a video from its audio"])
    assert found.recipe is not None and found.recipe.id == "unlink-clip"


def test_meaning_shortlists_what_the_reranker_reads():
    reranker = WordReranker()
    near = {"export": [1.0, 0.0], "unlink": [0.0, 1.0]}

    def embed(texts):
        return [near["unlink" if "audio" in t or "Unlink" in t else "export"] for t in texts]

    found = RecipeFinder([Recipe(**EXPORT), Recipe(**UNLINK)], reranker, embed, shortlist=1)
    assert found.find("split a video from its audio").recipe.id == "unlink-clip"
    assert reranker.read == [3]  # one recipe's three texts, not both recipes'


def test_only_recipes_that_worked_on_this_version_are_used():
    played = Checked(app="fablecut", version="1.24.0", date="2026-12-21T10:00")
    played.results = {
        "export-video": RecipeResult(passed=True),
        "unlink-clip": RecipeResult(passed=False),
    }
    recipes = [Recipe(**EXPORT), Recipe(**UNLINK)]
    assert [r.id for r in working(recipes, played, "1.24.0")] == ["export-video"]
    assert working(recipes, played, "1.25.0") == [] and working(recipes, None, "1.24.0") == []


# --- in the guide ---------------------------------------------------------------------


def engine(chat, **more):
    return GuideEngine(
        FakeRetriever(SOURCES),
        chat,
        "FableCut",
        ENTRIES,
        catalog=catalog(),
        recipes=finder(),
        **more,
    )


def test_a_question_a_recipe_fits_is_guided_with_no_model():
    guide = engine(ScriptedChat()).guide("fablecut", "save my video as mp4", page=page("export"))
    assert (guide.recipe, guide.model, guide.status) == ("export-video", None, "answered")
    assert [s.ui_id for s in guide.steps] == ["btnExport", "dlvFormat"]
    assert guide.sources and guide.sources[0] is SOURCES[0] and "export-video" in guide.reason


def test_a_rewrite_does_not_choose_a_recipe():
    rewriter = Rewriter(ScriptedChat(said("split a video from its audio")), "FableCut")
    said_it = reply("Right-click and **Unlink** [1].", [1], [step("Click **Unlink** [1].", None)])
    chat = ScriptedChat(said_it, said_it)
    guide = engine(chat, rewriter=rewriter).guide("fablecut", "detach the sound")
    assert guide.recipe is None and guide.model == "fake"
    assert guide.rewrite.goal == "split a video from its audio"


def test_otherwise_the_model_answers_as_before():
    said_it = reply("Press **Export** [1].", [1], [step("Press **Export** [1].", "btnExport")])
    chat = ScriptedChat(said_it, said_it)
    guide = engine(chat).guide("fablecut", "how do I change the colour of a title")
    assert guide.recipe is None and guide.model == "fake" and chat.calls


# --- the eval ---------------------------------------------------------------------------


def test_the_eval_grades_the_question_alone_then_with_its_rewrite():
    def outcome(want, alone, rewritten=None):
        case = Case("t", "everyday", "q", ())
        return Outcome(
            case, want, Found(None, alone, ""), 0.1, rewritten and Found(None, rewritten, "")
        )

    right = outcome("a", (("a", 0.9), ("b", 0.1)))
    late = outcome("a", (("b", 0.3), ("a", 0.2)), (("a", 0.8), ("b", 0.3)))
    wrong = outcome("a", (("b", 0.9), ("a", 0.1)))
    declined = outcome(None, (("b", 0.2),))
    missed = outcome("a", (("a", 0.6), ("b", 0.55)))
    assert [o.grade(0.5, 0.1) for o in (right, late, wrong, declined, missed)] == [
        "right",
        "right",
        "wrong",
        "declined",
        "missed",
    ]
    assert right.without_model(0.5, 0.1) and not late.without_model(0.5, 0.1)
    assert tally([right, late, wrong], 0.5, 0.1) == {
        "right": 2,
        "wrong": 1,
        "missed": 0,
        "declined": 0,
    }
