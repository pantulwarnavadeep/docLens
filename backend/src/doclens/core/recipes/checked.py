"""Which recipes worked when they were played on a scratch copy of the app (R2).

`doclens recipe-eval` writes `data/recipes/<app>.checked.json`; only recipes that passed on the
app's current version are to be used to guide (R3).
"""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class _HasId(Protocol):
    @property
    def id(self) -> str: ...


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StepResult(_Strict):
    say: str
    control: str | None = None
    status: str
    """What the cursor did: pointed, opener (gave up on the way), keys, not_found, ..."""
    opened: list[str] = Field(default_factory=list)
    """What was opened on the way to the control, as the cursor said."""
    landed: bool | None = None
    """The ring is on the step's own control. None: nothing to point at."""
    pressed: bool = False
    """The player used the control (or pressed the keys), as the user would."""
    held: str | None = None
    """Why it was not used: it could change the project, or it needs a value."""
    check: bool | None = None
    """The step's check came true after it was used. None: no check, or not used."""

    @property
    def worked(self) -> bool:
        if self.status == "keys":
            return self.check is not False
        if self.status != "pointed":
            return False
        if self.check is not None:
            return self.check
        return self.landed is True


class RecipeResult(_Strict):
    passed: bool
    steps: list[StepResult] = Field(default_factory=list)
    error: str | None = None
    seconds: float = 0.0


class Checked(_Strict):
    app: str
    version: str
    """The app version they were played on."""
    date: str
    results: dict[str, RecipeResult] = Field(default_factory=dict)
    kind: Literal["doclens-recipes-checked"] = "doclens-recipes-checked"

    def passed(self, version: str) -> set[str]:
        """Ids of the recipes that worked on this version of the app."""
        if version != self.version:
            return set()
        return {i for i, r in self.results.items() if r.passed}


def working[R: _HasId](recipes: Sequence[R], checked: "Checked | None", version: str) -> list[R]:
    """The recipes that worked when played on this version of the app."""
    passed = checked.passed(version) if checked else set()
    return [r for r in recipes if r.id in passed]


def checked_file(data_dir: Path, app: str) -> Path:
    return data_dir / "recipes" / f"{app}.checked.json"


def read_checked(path: Path) -> Checked | None:
    if not path.is_file():
        return None
    return Checked.model_validate_json(path.read_text(encoding="utf-8"))


def write_checked(checked: Checked, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(checked.model_dump(), indent=1, ensure_ascii=False)
    path.write_text(data + "\n", encoding="utf-8")
