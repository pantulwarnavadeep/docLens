"""Q/A eval grading: gold matching, metrics, the report, and the real FableCut case file."""

from pathlib import Path

import pytest

from doclens.core.answer.engine import Answer
from doclens.core.evals import qa
from doclens.core.retrieval.retriever import RankedChunk
from doclens.core.schemas import Chunk

REPO = Path(__file__).resolve().parents[3]


def item(*crumbs, score=0.8, text="text"):
    chunk = Chunk(
        app="fablecut",
        version="1.24.0",
        source_url="https://example.test/x",
        id="-".join(crumbs),
        breadcrumb=list(crumbs),
        text=text,
        content_hash="0" * 64,
    )
    return RankedChunk(chunk, score, 1, score)


EDIT = item("Keyboard shortcuts", "Editing")
FEAT = item("FableCut README", "Features", "Editing")
OTHER = item("FableCut changelog", "1.0.0")


def test_gold_matches_whole_breadcrumb_parts():
    assert qa.is_gold(FEAT.chunk, ["FableCut README > Features"])
    assert qa.is_gold(EDIT.chunk, ["Keyboard shortcuts > Editing"])
    assert not qa.is_gold(
        item("Keyboard shortcuts", "Editing extra").chunk, ["Keyboard shortcuts > Editing"]
    )


def test_load_cases_checks_ids_and_gold(tmp_path):
    path = tmp_path / "qa.toml"
    path.write_text(
        'app = "x"\n[[case]]\nid = "a"\nquestion = "q"\n[[case]]\nid = "b"\nquestion = "q"\n'
        'gold = ["G"]\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="needs gold"):
        qa.load_cases(path)
    path.write_text(
        'app = "x"\n' + '[[case]]\nid = "a"\nquestion = "q"\nanswerable = false\n' * 2,
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate case ids: a"):
        qa.load_cases(path)


def answer(case, status, text="", citations=(), sources=(), unsupported=()):
    return Answer(
        case.question,
        status,
        text,
        list(sources),
        list(citations),
        list(unsupported),
        model="m",
        tries=1,
    )


def test_metrics_end_to_end():
    split = qa.Case("split", "split?", ("Keyboard shortcuts > Editing",), ("S",))
    lock = qa.Case("lock", "lock?", ("Keyboard shortcuts > Timeline",), ("padlock",))
    dvd = qa.Case("dvd", "dvd?", answerable=False)
    retrieved = {
        "split?": [OTHER, EDIT],
        "lock?": [OTHER],
        "dvd?": [item("A", score=0.2)],
    }
    answers = {
        "split?": lambda r: answer(split, "answered", "Press **S** [2].", [2], r),
        "lock?": lambda r: answer(lock, "answered", "Click **Lock it** [1].", [1], r, ["Lock it"]),
        "dvd?": lambda r: answer(dvd, "answered", "Use **Burn** [1].", [1], r),
    }
    results = qa.run([split, lock, dvd], retrieved.__getitem__, lambda q, r: answers[q](r))
    summary = qa.summarise(results, 6)
    assert results[0].gold_rank == 2
    assert results[1].gold_rank is None
    assert summary.recall_at_k == pytest.approx(0.5)
    assert summary.mrr == pytest.approx(0.25)
    assert summary.citation_accuracy == pytest.approx(0.5)
    assert summary.fact_accuracy == pytest.approx(0.5)
    assert results[1].facts_missing == ["padlock"]
    # lock: made-up term; dvd: answered although the docs do not cover it.
    assert summary.hallucination_rate == pytest.approx(2 / 3)
    assert summary.uncovered_answered == 1
    assert summary.score_uncovered_max == pytest.approx(0.2)


def test_declining_is_not_a_hallucination():
    dvd = qa.Case("dvd", "dvd?", answerable=False)
    results = qa.run(
        [dvd], lambda q: [OTHER], lambda q, r: answer(dvd, "not_in_docs", "Not covered.")
    )
    summary = qa.summarise(results, 6)
    assert summary.hallucination_rate == 0
    assert summary.false_abstentions == 0


def test_retrieval_only_summary_has_no_answer_metrics():
    case = qa.Case("split", "split?", ("Keyboard shortcuts > Editing",))
    summary = qa.summarise(qa.run([case], lambda q: [EDIT]), 6)
    assert summary.recall_at_k == 1
    assert summary.citation_accuracy is None


def test_report_holds_grades_not_answer_text(tmp_path):
    case = qa.Case("split", "split?", ("Keyboard shortcuts > Editing",), ("S",))
    results = qa.run(
        [case], lambda q: [EDIT], lambda q, r: answer(case, "answered", "SECRET **S** [1]", [1], r)
    )
    summary = qa.summarise(results, 6)
    report = qa.render("fablecut", summary, results, {"date": "today"})
    assert "| recall@6 | 100.0% |" in report
    assert "| split | 1 |" in report
    assert "SECRET" not in report
    qa.write_json(tmp_path / "r.json", summary, results, {"date": "today"})
    assert "SECRET" in (tmp_path / "r.json").read_text(encoding="utf-8")


def test_fablecut_case_file_is_valid_and_big_enough():
    app, cases = qa.load_cases(REPO / "evals" / "fablecut" / "qa.toml")
    assert app == "fablecut"
    answerable = [c for c in cases if c.answerable]
    assert len(answerable) >= 40
    assert len(cases) - len(answerable) >= 5
    assert all(c.facts for c in answerable)
