"""Write the registry as JSON and the coverage and verification results as Markdown."""

import json
from collections import Counter, defaultdict
from collections.abc import Sequence
from pathlib import Path

from doclens.core.registry import Registry
from doclens.core.registry.coverage import Coverage
from doclens.core.registry.live import Check, Status
from doclens.core.schemas import UIEntry


def with_docs_refs(registry: Registry, coverage: Coverage) -> Registry:
    """The registry with each entry's `docs_ref` set from the coverage run."""
    entries = [
        UIEntry.model_validate(
            {**entry.model_dump(), "docs_ref": coverage.docs_refs.get(entry.ui_id)}
        )
        for entry in registry.entries
    ]
    return Registry(registry.app, registry.version, entries, registry.notes)


def write_json(registry: Registry, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "app": registry.app,
        "version": registry.version,
        "entries": [entry.model_dump(mode="json") for entry in registry.entries],
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def render(
    registry: Registry,
    coverage: Coverage,
    docs_note: str,
    checks: Sequence[Check] | None,
) -> str:
    entries = registry.entries
    out = [f"# {registry.app} {registry.version}: UI registry report", ""]

    out += ["## Registry", ""]
    out += [f"{len(entries)} entries, {sum(e.destructive for e in entries)} destructive.", ""]
    out += _table(("Source", "Entries"), Counter(e.source for e in entries).most_common())
    out += _table(("Type", "Entries"), Counter(e.element_type.value for e in entries).most_common())
    out += _table(("Area", "Entries"), Counter(e.area for e in entries).most_common())
    if registry.notes:
        out += ["Skipped by the parsers:", ""]
        out += [f"- {note}" for note in registry.notes] + [""]
    out += ["Destructive (Auto mode asks before using these):", ""]
    out += [f"- `{e.ui_id}`: {e.label}" for e in entries if e.destructive] + [""]

    out += ["## Docs coverage", "", docs_note, ""]
    out += [
        f"- Documented tasks: {coverage.tasks}; every step resolves in "
        f"{coverage.covered} ({coverage.ratio:.0%})",
        f"- Steps: {coverage.refs}; resolved {coverage.resolved_refs}",
        f"- Gestures (not counted as steps): {coverage.gestures}",
        f"- Entries named by the docs: {len(coverage.docs_refs)} of {len(entries)}",
        "",
        "Unresolved steps, by page:",
        "",
    ]
    by_page: dict[str, list[str]] = defaultdict(list)
    for task, ref in coverage.unresolved:
        by_page[task.url].append(ref.text)
    for url, names in by_page.items():
        out.append(f"- {url}: " + ", ".join(f"`{name}`" for name in names))
    out.append("")

    out += ["## Live verification", ""]
    if checks is None:
        out += ["Not run. Use `--verify` to check the entries against the running app.", ""]
    else:
        counts = Counter(check.status.value for check in checks)
        out += _table(("Status", "Entries"), [(s.value, counts.get(s.value, 0)) for s in Status])
        failed = (Status.MISSING, Status.AMBIGUOUS, Status.LABEL_MISMATCH)
        problems = [c for c in checks if c.status in failed]
        labels = {e.ui_id: e.label for e in entries}
        if problems:
            out += ["Problems:", ""]
            for c in problems:
                detail = f"found {c.name!r} ({c.how})" if c.name is not None else c.reason
                out.append(f"- `{c.ui_id}` ({labels[c.ui_id]!r}): {c.status.value}, {detail}")
            out.append("")
        skipped = Counter(c.reason for c in checks if c.status == Status.NOT_CHECKED)
        out += _table(("Not checked because", "Entries"), skipped.most_common())
    return "\n".join(out)


def _table(header: tuple[str, str], rows: Sequence[tuple[object, object]]) -> list[str]:
    lines = [f"| {header[0]} | {header[1]} |", "| --- | ---: |"]
    lines += [f"| {a} | {b} |" for a, b in rows]
    return [*lines, ""]


def read_json(path: Path) -> Registry:
    """A registry written by `write_json`."""
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = [UIEntry.model_validate(entry) for entry in data["entries"]]
    return Registry(data["app"], data["version"], entries)
