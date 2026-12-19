"""Command-line entry point for AnchorDelta."""

import argparse
import json
from pathlib import Path
import sys

from .compare import compare


def _text(value: str) -> str:
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in value)


def render(report: dict, show_existing: bool) -> str:
    lines = []
    for group in ("new", "existing"):
        if group == "existing" and not show_existing:
            continue
        for row in report[group]:
            where = f"{_text(row['source'])}:{row['line']}"
            if "definition_line" in row:
                where += f" (defined on line {row['definition_line']})"
            unchanged = " [unchanged page]" if row["source_unchanged"] else ""
            lines.append(
                f"{group.upper()} {where}  {row['reason']}  "
                f"{_text(row['destination'])}{unchanged}"
            )
            if "suggestion" in row:
                lines.append(f"    try {_text(row['suggestion'])}")
    stats = report["summary"]
    status = "FAIL" if stats["new"] else "PASS"
    lines.append(
        f"{status}  {stats['new']} new, {stats['existing']} existing, "
        f"{stats['cleared']} cleared | pages: {stats['after_pages']}, "
        f"local links: {stats['after_links']}"
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="anchordelta",
        description="Compare local Markdown links in two directories. No network access.",
        epilog="Exit 0 for no new failures, 1 for regressions, 2 for usage or input errors.",
        allow_abbrev=False,
    )
    parser.add_argument("before", type=Path, help="baseline documentation directory")
    parser.add_argument("after", type=Path, help="candidate documentation directory")
    parser.add_argument(
        "--json", action="store_true", help="emit one JSON report including existing failures"
    )
    parser.add_argument(
        "--show-existing", action="store_true", help="also list existing failures in text mode"
    )
    args = parser.parse_args()
    try:
        report = compare(args.before, args.after)
    except (OSError, ValueError) as exc:
        print(f"anchordelta: {_text(str(exc))}", file=sys.stderr)
        return 2

    if args.json:
        output = json.dumps(report, indent=2, ensure_ascii=False)
    else:
        output = render(report, args.show_existing)
    sys.stdout.buffer.write((output + "\n").encode("utf-8"))
    return int(bool(report["new"]))


if __name__ == "__main__":
    raise SystemExit(main())
