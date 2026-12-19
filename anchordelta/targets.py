"""Local URL resolution, validation and conservative repair hints."""

from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
import posixpath
import re
from urllib.parse import quote, unquote

from .markdown import decode_destination
from .tree import Tree


@dataclass(frozen=True)
class Target:
    path: str
    fragment: str
    directory: bool


def resolve(source: str, destination: str) -> Target | None:
    """Resolve relative to source using URL paths on every OS. None means external."""
    url = decode_destination(destination)
    if re.match(r"^[A-Za-z]:[/\\]", url):
        raise ValueError("invalid-target")
    if re.match(r"^(?:[A-Za-z][A-Za-z0-9+.-]*:|//)", url):
        return None

    head, _, fragment = url.partition("#")
    path = head.partition("?")[0]
    try:
        path = unquote(path, errors="strict")
        fragment = unquote(fragment, errors="strict")
    except UnicodeDecodeError as exc:
        raise ValueError("invalid-target") from exc
    if "\\" in path or re.search(r"[\x00-\x1f\x7f]", path + fragment):
        raise ValueError("invalid-target")
    if not path:
        return Target(source, fragment, False)

    parts = [] if path.startswith("/") else source.split("/")[:-1]
    for part in path.split("/"):
        if part == "..":
            if not parts:
                raise ValueError("outside-root")
            parts.pop()
        elif part not in {"", "."}:
            parts.append(part)
    return Target("/".join(parts), fragment, path.rpartition("/")[2] in {"", ".", ".."})


def problem(tree: Tree, target: Target) -> str | None:
    if target.path not in tree.directories and (target.directory or target.path not in tree.files):
        return "missing-file"
    if target.fragment:
        anchors = tree.anchors(target.path)
        if anchors is not None and target.fragment not in anchors:
            return "missing-fragment"
    return None


def _close_heading(fragment: str, options: frozenset[str]) -> str | None:
    if not (1 <= len(fragment) <= 128):
        return None
    scores = sorted(
        (SequenceMatcher(None, fragment.casefold(), slug.casefold()).ratio(), slug)
        for slug in options if 0 < len(slug) <= 128
    )
    if not scores or scores[-1][0] < 0.68:
        return None
    if len(scores) > 1 and scores[-1][0] - scores[-2][0] < 0.10:
        return None
    return scores[-1][1]


class Suggestions:
    """Prefer evidence of an actual move over filename similarity."""

    def __init__(self, before: Tree, after: Tree):
        self.before = before
        self.after = after
        self.by_content = defaultdict(list)
        self.by_case = defaultdict(list)
        for path in after.pages.keys() - before.pages.keys():
            self.by_content[after.digests[path]].append(path)
        for path in after.files | after.directories:
            self.by_case[path.casefold()].append(path)

    def suggest(self, source: str, raw: str, target: Target, reason: str) -> str | None:
        path, fragment = target.path, target.fragment
        if reason == "missing-fragment":
            fragment = _close_heading(fragment, self.after.anchors(path) or frozenset())
            if not fragment:
                return None
        else:
            digest = self.before.digests.get(path)
            matches = self.by_content.get(digest) or self.by_case.get(path.casefold())
            if not matches or len(matches) != 1:
                return None
            path = matches[0]

        original, sep, query = raw.partition("#")[0].partition("?")
        if original.startswith("/"):
            replacement = "/" + path
        elif original:
            replacement = posixpath.relpath(path or ".", posixpath.dirname(source) or ".")
            if target.directory:
                replacement += "/"
        else:
            replacement = ""
        hint = quote(replacement) + sep + query
        if fragment:
            hint += "#" + quote(fragment)
        # A suggestion must itself work from the linking page.
        try:
            candidate = resolve(source, hint)
        except ValueError:
            return None
        if candidate is not None and not problem(self.after, candidate):
            return hint
        return None
