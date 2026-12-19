"""Extract links and heading IDs from a deliberately small Markdown dialect."""

from collections.abc import Iterator
from dataclasses import dataclass
from html import unescape
import re
import string
import unicodedata


@dataclass(frozen=True)
class Link:
    line: int
    destination: str
    definition_line: int | None = None


@dataclass(frozen=True)
class Document:
    anchors: frozenset[str]
    links: tuple[Link, ...]


_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)")
_LIST_MARKER = re.compile(r"(?:[-+*]|[0-9]{1,9}[.)])([ \t]+)(?=\S)")
_RULE = re.compile(r"(?:(?:-[ \t]*){3,}|(?:\*[ \t]*){3,})")
_CODE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
_ATX = re.compile(r"^ {0,3}#{1,6}(?=[ \t]|$)(.*)")
_DEFINITION = re.compile(r"^ {0,3}\[([^\[\]]+)\]:[ \t]*(.*)")
_TITLE = r"""(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|\((?:[^()\\]|\\.)*\))"""
_END = re.compile(r"(?:[ \t]+" + _TITLE + r")?[ \t]*\)")
_ESCAPES = re.compile(r"\\([" + re.escape(string.punctuation) + r"])")
_TAG = re.compile(r"</?[A-Za-z][^<>]*>")
_CODE_PUNCTUATION = str.maketrans("[]<>", "****")
_ENTITY = re.compile(r"&(?:#[xX][a-fA-F0-9]+|#\d+|[a-zA-Z][a-zA-Z0-9]*);")


def decode_destination(raw: str) -> str:
    return _ENTITY.sub(lambda match: unescape(match[0]), _ESCAPES.sub(r"\1", raw))


def _list_content(body: str, indent: int, margins: list[int]) -> str:
    """Measure indented code relative to the current list item's text column."""
    if not body:
        return ""
    while indent < margins[-1]:
        margins.pop()
    extra = indent - margins[-1]
    if extra >= 4:
        return ""
    marker = _LIST_MARKER.match(body)
    if not marker or _RULE.fullmatch(body):
        return " " * extra + body

    # A tab advances to the next multiple of four, including the marker.
    column = indent + marker.start(1)
    start = column % 4
    padding = len((" " * start + marker[1]).expandtabs(4)) - start
    if padding > 4:
        margins.append(column + 1)
        return ""  # The item starts with indented code.
    margins.append(column + padding)
    return body[marker.end():]


def _lines(text: str) -> Iterator[tuple[int, str]]:
    """Keep physical line numbers even when entire blocks are skipped."""
    fence = ""
    comment = False
    margins = [0]
    quote_depth = 0
    for number, raw in enumerate(text.split("\n"), 1):
        line = re.sub(r"^(?: {0,3}>[ \t]?)+", "", raw)
        depth = raw[:len(raw) - len(line)].count(">")
        body = line.lstrip(" \t")
        indent = len(line[:len(line) - len(body)].expandtabs(4))
        if fence:
            # A fence ends with its container even if no closing run was written.
            if depth < quote_depth or (body and indent < margins[-1]):
                fence = ""
            else:
                if (depth == quote_depth and indent - margins[-1] <= 3
                        and body.startswith(fence) and not body.rstrip(" \t").strip(fence[0])):
                    fence = ""
                continue
        if depth != quote_depth:
            margins = [0]
            quote_depth = depth
        if not comment:
            line = _list_content(body, indent, margins)
            match = _FENCE.match(line)
            if match and not (match[1][0] == "`" and "`" in match[2]):
                fence = match[1]
                continue

        # Keep code text for heading IDs, but hide its Markdown delimiters.
        line = _CODE.sub(lambda m: m[0].translate(_CODE_PUNCTUATION), line)
        parts = []
        while line:
            head, marker, rest = line.partition("-->" if comment else "<!--")
            if not comment:
                parts.append(head)
            if not marker:
                break
            comment = not comment
            line = rest
        yield number, "".join(parts)


def _destination(text: str, start: int) -> tuple[str, int] | None:
    """Read an angle-delimited or balanced bare destination and its end offset."""
    angle = text.startswith("<", start)
    start += int(angle)
    i = start
    depth = 0
    while i < len(text):
        char = text[i]
        if char == "\\" and i + 1 < len(text) and text[i + 1] in string.punctuation:
            i += 2
            continue
        if angle:
            if char == ">":
                return text[start:i], i + 1
            if char == "<":
                return None
        elif char.isspace() or (char == ")" and depth == 0):
            break
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        i += 1
    if not angle and depth == 0:
        return text[start:i], i
    return None


def _label(text: str) -> str:
    return " ".join(text.casefold().split())


def _links(line: str, number: int, definitions: dict[str, Link]) -> tuple[list[Link], str]:
    """Scan bracket pairs. A consumed destination cannot itself contain links."""
    stack = []
    links = []
    visible = []
    i = last = 0
    while i < len(line):
        char = line[i]
        i += 1
        if char == "\\":
            i += 1
        elif char == "[":
            stack.append(i)
        elif char == "]" and stack:
            opening = stack.pop()
            end = i
            if line.startswith("(", i):
                start = i + 1
                while start < len(line) and line[start] in " \t":
                    start += 1
                parsed = _destination(line, start)
                if not parsed or not (close := _END.match(line, parsed[1])):
                    continue
                links.append(Link(number, parsed[0]))
                end = close.end()
            else:
                if not definitions:
                    continue
                label = line[opening:i - 1]
                if line.startswith("[", i):
                    stop = line.find("]", i + 1)
                    if stop == -1:
                        continue
                    label = line[i + 1:stop] or label
                    end = stop + 1
                definition = definitions.get(_label(label))
                if not definition:
                    continue
                links.append(Link(number, definition.destination, definition.line))
            visible.append(line[last:i])
            i = last = end
    visible.append(line[last:])
    return links, "".join(visible)


def _prose(text: str) -> str:
    text = decode_destination(_TAG.sub("", text))
    return re.sub(r"(?<!\w)(_{1,2})(?![_\s])(.+?)(?<=\S)\1(?!\w)", r"\2", text)


def _slug(text: str) -> str:
    # Literal underscores in inline code (e.g. __init__) must survive.
    parts = []
    start = 0
    for code in _CODE.finditer(text):
        parts.extend((_prose(text[start:code.start()]), code[2]))
        start = code.end()
    parts.append(_prose(text[start:]))
    text = "".join(parts).strip().lower()
    return "".join(
        "-" if c in " \t" else c
        for c in text
        if c in "-_ \t" or unicodedata.category(c)[0] in "LMN"
    )


def parse(text: str) -> Document:
    lines = []
    definitions = {}
    for number, line in _lines(text):
        match = _DEFINITION.match(line)
        if match and (dest := _destination(match[2], 0)):
            rest = match[2][dest[1]:].strip()
            if dest[0] and (not rest or re.fullmatch(_TITLE, rest)):
                definitions.setdefault(_label(match[1]), Link(number, dest[0]))
                continue
        lines.append((number, line))

    links = []
    anchors = set()
    suffixes = {}
    previous = ""
    previous_number = 0
    for number, line in lines:
        found, visible = _links(line, number, definitions)
        links.extend(found)
        heading = None
        if match := _ATX.match(visible):
            heading = match[1].rstrip()
            stem = heading.rstrip("#")
            if stem.endswith((" ", "\t")):
                heading = stem
        elif (previous and previous_number == number - 1
              and re.fullmatch(r" {0,3}(?:=+|-+)[ \t]*", line)):
            heading = previous
        previous = visible.strip() if heading is None else ""
        previous_number = number
        if heading is None:
            continue
        base = _slug(heading)
        slug = base
        while slug in anchors:
            suffixes[base] = suffixes.get(base, 0) + 1
            slug = f"{base}-{suffixes[base]}"
        anchors.add(slug)
    return Document(frozenset(anchors), tuple(links))
