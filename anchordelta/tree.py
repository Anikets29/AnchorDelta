"""Take a snapshot using filesystem entries, never paths supplied by a link."""

from dataclasses import dataclass, field
from hashlib import sha256
import os
from pathlib import Path
import stat

from .markdown import Document, parse


_SKIP = {".git", ".hg", ".svn", ".venv", "node_modules", "__pycache__"}


def _redirect(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


@dataclass
class Tree:
    files: set[str] = field(default_factory=set)
    directories: set[str] = field(default_factory=lambda: {""})
    pages: dict[str, Document] = field(default_factory=dict)
    digests: dict[str, bytes] = field(default_factory=dict)

    @classmethod
    def read(cls, root: Path) -> "Tree":
        info = root.lstat()
        if _redirect(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"expected a directory (no symlinks or junctions): {root}")
        tree = cls()
        pending = [root]
        while pending:
            directory = pending.pop()
            with os.scandir(directory) as entries:
                for entry in sorted(entries, key=lambda item: item.name):
                    if entry.name in _SKIP:
                        continue
                    info = entry.stat(follow_symlinks=False)
                    if _redirect(info):
                        continue
                    path = Path(entry.path)
                    name = path.relative_to(root).as_posix()
                    try:
                        name.encode("utf-8")
                    except UnicodeEncodeError as exc:
                        raise ValueError(f"filename cannot be encoded as UTF-8: {name!r}") from exc
                    if stat.S_ISDIR(info.st_mode):
                        pending.append(path)
                        tree.directories.add(name)
                    elif stat.S_ISREG(info.st_mode):
                        tree._add_file(path, name)
        return tree

    def _add_file(self, path: Path, name: str) -> None:
        self.files.add(name)
        if path.suffix.lower() not in {".md", ".markdown"}:
            return
        data = path.read_bytes()
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError(f"expected UTF-8 Markdown in {name}") from exc
        self.pages[name] = parse(text.replace("\r\n", "\n").replace("\r", "\n"))
        self.digests[name] = sha256(data).digest()

    def anchors(self, path: str) -> frozenset[str] | None:
        """A directory fragment is checked against its landing page, if any."""
        if path in self.directories:
            prefix = f"{path}/" if path else ""
            for filename in ("README.md", "index.md"):
                if page := self.pages.get(prefix + filename):
                    return page.anchors
            return frozenset()
        return self.pages[path].anchors if path in self.pages else None
