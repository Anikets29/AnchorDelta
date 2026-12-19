"""Classify failures by occurrence so a backlog cannot mask extra copies."""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .markdown import Link
from .targets import Suggestions, Target, problem, resolve
from .tree import Tree


@dataclass(frozen=True)
class Failure:
    source: str
    link: Link
    target: Target | None
    reason: str

    @property
    def key(self) -> tuple[str, Target | str]:
        # Neither a shifted line nor a changed failure reason is a new link.
        return self.source, self.target or self.link.destination


def _inspect(tree: Tree) -> tuple[int, list[Failure]]:
    count = 0
    failures = []
    for source in sorted(tree.pages):
        for link in tree.pages[source].links:
            try:
                target = resolve(source, link.destination)
            except ValueError as exc:
                target, reason = None, str(exc)
            else:
                if target is None:
                    continue
                reason = problem(tree, target)
            count += 1
            if reason:
                failures.append(Failure(source, link, target, reason))
    return count, failures


def compare(before: Path, after: Path) -> dict:
    old = Tree.read(before)
    current = Tree.read(after)
    if not current.pages:
        raise ValueError("no Markdown pages in the after directory")

    old_count, prior = _inspect(old)
    count, failures = _inspect(current)
    remaining = Counter(item.key for item in prior)
    hints = Suggestions(old, current)
    new, existing = [], []
    for failure in failures:
        source, link = failure.source, failure.link
        row = {
            "source": source,
            "line": link.line,
            "destination": link.destination,
            "reason": failure.reason,
            "source_unchanged": old.digests.get(source) == current.digests[source],
        }
        if link.definition_line is not None:
            row["definition_line"] = link.definition_line
        if failure.target is not None:
            hint = hints.suggest(source, link.destination, failure.target, failure.reason)
            if hint:
                row["suggestion"] = hint
        if remaining[failure.key]:
            remaining[failure.key] -= 1
            existing.append(row)
        else:
            new.append(row)

    return {
        "schema_version": 1,
        "summary": {
            "before_pages": len(old.pages),
            "after_pages": len(current.pages),
            "before_links": old_count,
            "after_links": count,
            "new": len(new),
            "existing": len(existing),
            "cleared": sum(remaining.values()),
        },
        "new": new,
        "existing": existing,
    }
