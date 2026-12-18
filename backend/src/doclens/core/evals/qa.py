"""Question/answer evals: retrieval recall and answer quality, graded in code.

A case names gold sources as breadcrumb prefixes ("Keyboard shortcuts > Editing"),
which survive a release that moves line numbers, and facts that a right answer
must mention (`|` separates accepted forms). Cases with `answerable = false` ask
about things the docs do not cover; the right answer is "not in the docs".

Metrics:
- recall@k: answerable cases with a gold chunk in the top k excerpts.
- citation accuracy: answered, answerable cases citing at least one gold chunk.
- fact accuracy: answerable cases answered and mentioning every fact.
- hallucination rate: cases whose final answer claims something the docs do not
  back: an answer to an uncovered question, or a bold UI term found in no
  retrieved excerpt. Over all cases.
"""

import json
import statistics
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

from doclens.core.answer.engine import Answer
from doclens.core.answer.terms import mentions
from doclens.core.retrieval.retriever import RankedChunk
from doclens.core.schemas import Chunk


@dataclass(frozen=True)
class Case:
    id: str
    question: str
    gold: tuple[str, ...] = ()
    facts: tuple[str, ...] = ()
    answerable: bool = True


def load_cases(path: Path) -> tuple[str, list[Case]]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    cases = [
        Case(
            id=c["id"],
            question=c["question"],
            gold=tuple(c.get("gold", ())),
            facts=tuple(c.get("facts", ())),
            answerable=bool(c.get("answerable", True)),
        )
        for c in data.get("case", [])
    ]
    ids = [c.id for c in cases]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValueError(f"duplicate case ids: {', '.join(duplicates)}")
    for case in cases:
        if case.answerable and not case.gold:
            raise ValueError(f"case {case.id}: an answerable case needs gold sources")
    return data["app"], cases


def is_gold(chunk: Chunk, gold: Sequence[str]) -> bool:
    path = " > ".join(chunk.breadcrumb)
    return any(path == g or path.startswith(g + " > ") for g in gold)


@dataclass
class CaseResult:
    id: str
    question: str
    answerable: bool
    best_score: float
    gold_rank: int | None
    """1-based rank of the first gold excerpt, None when no gold made the top k."""
    sources: list[str]
    status: str | None = None
    cited_gold: bool | None = None
    citations: list[int] = field(default_factory=list)
    facts_missing: list[str] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)
    miscited: list[str] = field(default_factory=list)
    hallucinated: bool | None = None
    model: str | None = None
    tries: int = 0
    reason: str = ""
    answer: str = ""


def grade_retrieval(case: Case, ranked: list[RankedChunk]) -> CaseResult:
    rank = next((n for n, item in enumerate(ranked, 1) if is_gold(item.chunk, case.gold)), None)
    return CaseResult(
        id=case.id,
        question=case.question,
        answerable=case.answerable,
        best_score=ranked[0].rerank_score if ranked else 0.0,
        gold_rank=rank,
        sources=[" > ".join(item.chunk.breadcrumb) for item in ranked],
    )


def grade_answer(case: Case, result: CaseResult, answer: Answer) -> CaseResult:
    result.status = answer.status
    result.model = answer.model
    result.tries = answer.tries
    result.reason = answer.reason
    result.answer = answer.text
    result.citations = answer.citations
    answered = answer.status == "answered"
    if answered:
        result.cited_gold = any(is_gold(c.chunk, case.gold) for c in answer.cited)
        result.unsupported = answer.unsupported
        result.miscited = answer.miscited
    if case.answerable:
        result.facts_missing = (
            [f for f in case.facts if not mentions(answer.text, f)]
            if answered
            else list(case.facts)
        )
    result.hallucinated = answered and (not case.answerable or bool(answer.unsupported))
    return result


@dataclass
class Summary:
    cases: int
    answerable: int
    k: int
    recall_at_k: float
    mrr: float
    answered: int | None = None
    citation_accuracy: float | None = None
    fact_accuracy: float | None = None
    hallucination_rate: float | None = None
    false_abstentions: int | None = None
    uncovered_answered: int | None = None
    with_unsupported: int | None = None
    with_miscited: int | None = None
    failed: int | None = None
    score_answerable_min: float = 0.0
    score_answerable_median: float = 0.0
    score_uncovered_max: float | None = None


def _rate(part: int, whole: int) -> float:
    return part / whole if whole else 0.0


def summarise(results: list[CaseResult], k: int) -> Summary:
    covered = [r for r in results if r.answerable]
    uncovered = [r for r in results if not r.answerable]
    hits = [r for r in covered if r.gold_rank is not None]
    scores = [r.best_score for r in covered] or [0.0]
    summary = Summary(
        cases=len(results),
        answerable=len(covered),
        k=k,
        recall_at_k=_rate(len(hits), len(covered)),
        mrr=sum(1 / r.gold_rank for r in hits) / len(covered) if covered else 0.0,
        score_answerable_min=min(scores),
        score_answerable_median=statistics.median(scores),
        score_uncovered_max=max((r.best_score for r in uncovered), default=None),
    )
    if any(r.status is None for r in results):
        return summary
    answered = [r for r in results if r.status == "answered"]
    answered_covered = [r for r in answered if r.answerable]
    summary.answered = len(answered)
    summary.citation_accuracy = _rate(
        sum(bool(r.cited_gold) for r in answered_covered), len(answered_covered)
    )
    summary.fact_accuracy = _rate(
        sum(r.status == "answered" and not r.facts_missing for r in covered), len(covered)
    )
    summary.hallucination_rate = _rate(sum(bool(r.hallucinated) for r in results), len(results))
    summary.false_abstentions = sum(r.status == "not_in_docs" for r in covered)
    summary.uncovered_answered = sum(r.status == "answered" for r in uncovered)
    summary.with_unsupported = sum(bool(r.unsupported) for r in answered)
    summary.with_miscited = sum(bool(r.miscited) for r in answered)
    summary.failed = sum(r.status == "failed" for r in results)
    return summary


def run(
    cases: Sequence[Case],
    retrieve: Callable[[str], list[RankedChunk]],
    answer: Callable[[str, list[RankedChunk]], Answer] | None = None,
    progress: Callable[[int, CaseResult], None] | None = None,
) -> list[CaseResult]:
    """Grade every case; with `answer`, also ask for and grade an answer."""
    results = []
    for n, case in enumerate(cases, 1):
        ranked = retrieve(case.question)
        result = grade_retrieval(case, ranked)
        if answer is not None:
            grade_answer(case, result, answer(case.question, ranked))
        results.append(result)
        if progress:
            progress(n, result)
    return results


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{value:.1%}"


def render(app: str, summary: Summary, results: list[CaseResult], meta: dict[str, str]) -> str:
    """Markdown report. Holds questions and grades, not answer text."""
    lines = [f"# {app} Q/A eval", ""]
    lines += [f"- {key}: {value}" for key, value in meta.items()]
    lines += [
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Cases (answerable / not in docs) | {summary.answerable} / "
        f"{summary.cases - summary.answerable} |",
        f"| recall@{summary.k} | {_pct(summary.recall_at_k)} |",
        f"| MRR@{summary.k} | {summary.mrr:.3f} |",
    ]
    if summary.answered is not None:
        lines += [
            f"| Citation accuracy | {_pct(summary.citation_accuracy)} |",
            f"| Fact accuracy | {_pct(summary.fact_accuracy)} |",
            f"| Hallucination rate | {_pct(summary.hallucination_rate)} |",
            f"| Answered | {summary.answered} |",
            f"| Answerable but declined | {summary.false_abstentions} |",
            f"| Not in docs but answered | {summary.uncovered_answered} |",
            f"| Answers with a term in no excerpt | {summary.with_unsupported} |",
            f"| Answers with a term only in an uncited excerpt | {summary.with_miscited} |",
            f"| Failed (no valid reply) | {summary.failed} |",
        ]
    uncovered = "-" if summary.score_uncovered_max is None else f"{summary.score_uncovered_max:.3f}"
    lines += [
        f"| Best score, answerable: min / median | {summary.score_answerable_min:.3f} / "
        f"{summary.score_answerable_median:.3f} |",
        f"| Best score, not in docs: max | {uncovered} |",
        "",
        "| Case | Gold rank | Best score | Status | Cited gold | Missing facts | Flags |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        rank = "-" if r.gold_rank is None else str(r.gold_rank)
        if not r.answerable:
            rank = "n/a"
        flags = []
        if r.hallucinated:
            flags.append("hallucination")
        if r.unsupported:
            flags.append("not in docs: " + ", ".join(r.unsupported))
        if r.miscited:
            flags.append("uncited: " + ", ".join(r.miscited))
        if r.tries > 1:
            flags.append(f"{r.tries} tries")
        cited = "-" if r.cited_gold is None else ("yes" if r.cited_gold else "no")
        lines.append(
            f"| {r.id} | {rank} | {r.best_score:.3f} | {r.status or '-'} | {cited} | "
            f"{', '.join(r.facts_missing) or '-'} | {'; '.join(flags) or '-'} |"
        )
    return "\n".join(lines) + "\n"


def write_json(path: Path, summary: Summary, results: list[CaseResult], meta: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"meta": meta, "summary": asdict(summary), "cases": [asdict(r) for r in results]}
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
