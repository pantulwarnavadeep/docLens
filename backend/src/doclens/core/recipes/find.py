"""Which recipe, if any, a question asks for (R3). No model is asked.

Two local steps, as a small ranker before a larger judge: the embedder's meaning shortlists
the recipes nearest the question, then the reranker reads the question against each
shortlisted recipe's texts (its goal, each way to ask, and its goal with its steps), and a
recipe's score is its best. Other phrasings of the question, such as its goal in the docs'
words, are read the same way, and the best of all counts. The best recipe is used only
when its score clears a bar and beats the next by a margin; otherwise the question goes to
the model as before.
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from doclens.core.interfaces.models import Reranker
from doclens.core.recipes.model import Recipe

SHORTLIST = 8
"""How many recipes the reranker reads, nearest in meaning first."""
BAR = 0.1
"""The best recipe's reranker score must reach this (0 to 1). Set with `doclens recipe-match`
on the docs-worded questions: the most right with none wrong, the stricter of equals."""
MARGIN = 0.1
"""And beat the next recipe's by this much."""

Embed = Callable[[Sequence[str]], list[list[float]]]


@dataclass(frozen=True)
class Found:
    recipe: Recipe | None
    """The recipe to follow, or None: ask the model."""
    ranked: tuple[tuple[str, float], ...]
    """Recipe ids the reranker read, with their scores, best first."""
    why: str


def texts(recipe: Recipe) -> list[str]:
    steps = " ".join(step.say for step in recipe.steps)
    return [recipe.goal, *recipe.asks, f"{recipe.goal}. {steps}"]


class RecipeFinder:
    def __init__(
        self,
        recipes: Sequence[Recipe],
        reranker: Reranker,
        embed: Embed | None = None,
        *,
        bar: float = BAR,
        margin: float = MARGIN,
        shortlist: int = SHORTLIST,
    ) -> None:
        """`embed`: texts to dense vectors. Without it the reranker reads every recipe."""
        self.recipes = list(recipes)
        self.bar, self.margin, self.shortlist = bar, margin, shortlist
        self._reranker, self._embed = reranker, embed
        self._texts = [texts(r) for r in self.recipes]
        self._vectors: list[list[list[float]]] | None = None

    def near(self, asked: Sequence[str]) -> list[int]:
        """Recipe indexes to read, nearest in meaning to any of `asked` first."""
        everything = list(range(len(self.recipes)))
        if self._embed is None or len(self.recipes) <= self.shortlist:
            return everything
        if self._vectors is None:
            flat = [t for group in self._texts for t in group]
            vectors = iter(_unit(v) for v in self._embed(flat))
            self._vectors = [[next(vectors) for _ in group] for group in self._texts]
        queries = [_unit(v) for v in self._embed(list(asked))]
        close = [max(math.sumprod(q, v) for q in queries for v in group) for group in self._vectors]
        return sorted(everything, key=lambda n: -close[n])[: self.shortlist]

    def rank(self, question: str, also: Sequence[str] = ()) -> list[tuple[Recipe, float]]:
        asked = [question, *(a for a in also if a.strip())]
        read = [(n, t) for n in self.near(asked) for t in self._texts[n]]
        best: dict[int, float] = {}
        for query in asked:
            scores = self._reranker.score(query, [t for _, t in read])
            for (n, _), score in zip(read, scores, strict=True):
                best[n] = max(best.get(n, 0.0), score)
        return sorted(((self.recipes[n], s) for n, s in best.items()), key=lambda r: -r[1])

    def find(self, question: str, also: Sequence[str] = ()) -> Found:
        """`also`: other phrasings of the question, such as a rewrite's goal and queries."""
        if not self.recipes:
            return Found(None, (), "no recipe has worked on this version of the app")
        ranked = self.rank(question, also)
        listed = tuple((r.id, round(s, 4)) for r, s in ranked)
        (top, score), next_score = ranked[0], ranked[1][1] if len(ranked) > 1 else 0.0
        if score < self.bar:
            return Found(None, listed, f"best recipe {top.id} scores {score:.3f} < {self.bar}")
        if score - next_score < self.margin:
            why = f"{top.id} ({score:.3f}) is not clear of {ranked[1][0].id} ({next_score:.3f})"
            return Found(None, listed, why)
        return Found(top, listed, f"{top.id} scores {score:.3f}")


def _unit(vector: Sequence[float]) -> list[float]:
    size = math.sqrt(math.sumprod(vector, vector)) or 1.0
    return [x / size for x in vector]
