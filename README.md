# AnchorDelta

Catch newly broken local Markdown links, including links on pages a pull request
never touched. AnchorDelta compares two directories and fails CI only for
regressions. Python 3.10+ is all it needs. The checker runs offline, reads both
trees in full and writes its report to standard output.

A [replay of a real heading change](docs/replay.md) caught three broken links
in three untouched files. It also exposed two nested links the scanner had
skipped. The write-up includes the exact revisions and a way to repeat the check.

## Try it

From the project directory, run the bundled example.

```sh
python -m anchordelta examples/before examples/after --show-existing
```

The [field notebook](examples/after/README.md) stayed byte-for-byte identical.
One guide moved and another heading changed. This command **intentionally exits 1**.

```text
NEW README.md:5  missing-file  guides/setup.md#pairing [unchanged page]
    try guides/recorder.md#pairing
NEW README.md:6  missing-fragment  guides/sync.md#upload-interval [unchanged page]
    try guides/sync.md#default-upload-interval
EXISTING README.md:7 (defined on line 9)  missing-file  guides/archive.md [unchanged page]
FAIL  2 new, 1 existing, 1 cleared | pages: 3, local links: 5
```

Replace the two destinations on lines 5 and 6 in a **copy** of the after tree.
Comparing that copy to the original baseline passes with one existing failure.
The [CLI tests](tests/test_cli.py) perform this repair in a temporary directory.

## Use it on your docs

Give AnchorDelta two independent directories, typically the base and proposed
versions of the same docs root. From their parent directory, run the tool by
path. You can keep it outside the repository being checked.

```sh
python ./AnchorDelta base/docs proposed/docs
python ./AnchorDelta base/docs proposed/docs --json
```

You can also run a ZIP that has `__main__.py` at its root with
`python AnchorDelta.zip base/docs proposed/docs`. For a GitHub source download,
extract the enclosing directory first and pass that directory to Python.

| Exit | Meaning |
| --- | --- |
| 0 | No new failures, even with a backlog |
| 1 | At least one new failure |
| 2 | Usage or input error, with details on stderr and no report |

Text mode lists new failures. Add `--show-existing` for the backlog. `--json`
always includes both lists. See the [example report](examples/report.json)
for the version 1 fields. Paths in diagnostics are relative to the after root.
Line numbers start at 1. A reference reports both the use and definition line.

Use an empty **before** directory for a first audit. An empty **after** tree
or unreadable Markdown is an input error, so a bad checkout cannot silently pass.
The [pull request example](examples/pull-request.yml) shows a CI gate that runs
the trusted base copy of AnchorDelta. The workflow comments cover setup.

## Try a real change

If you have a documentation edit in progress, compare its base and proposed
trees. Did the result match what you expected?
[Share feedback](https://github.com/Anikets29/AnchorDelta/issues/new) about a
missed link, a false alarm or a useful catch. Include the smallest example you
can share, the expected result and the actual diagnostic. Remove private paths
and query strings first. The CLI sends no usage data.

## What counts as new?

For each broken link in the after tree, AnchorDelta consumes one old failure
with the same source path and normalized destination, including any fragment
and directory requirement. The label, query, line number and failure reason
can change. Invalid and out-of-root links match by literal destination.

- An extra occurrence counts as new. Matching proceeds in source order.
- Moving a **source** page gives its links a new identity.
- `cleared` counts unmatched old failures. Fixing, removing or moving a link
  can all clear its old occurrence.
- `source_unchanged` means the source bytes at that path match the baseline.
- Suggestions use a unique byte-identical Markdown move, a case correction
  or a close heading match. Each suggestion must resolve. Review its meaning
  before editing. AnchorDelta never edits files.

## Resolution rules and limits

- Reads UTF-8 `.md` and `.markdown` files, including a UTF-8 BOM. Checks
  single-line inline links, images and defined reference links, including in
  nested bullet and numbered lists. Skips common fenced and indented code,
  same-line code spans and HTML comments.
- Relative links start at the source directory. A leading `/` starts at the
  supplied root. Empty paths refer to the current page. Paths use `/`, exact
  case on all systems and one round of UTF-8 percent decoding. Queries are
  ignored. An explicit trailing slash requires a directory.
- A missing path yields `missing-file`. Escaping the root yields `outside-root`.
  Windows drive paths, path backslashes, control characters and non-UTF-8
  percent sequences yield `invalid-target`. URI schemes and `//` URLs are skipped.
- A missing heading yields `missing-fragment`. A directory fragment uses
  `README.md`, then `index.md`, and fails if neither exists. For assets such
  as SVG and PDF files, only existence is checked.
- Heading IDs approximate GitHub-style slugs for ATX (`# Title`) and single-line
  Setext headings. Text is lowercased, spaces become hyphens, Unicode letters,
  marks, numbers, hyphens and underscores survive, and duplicates get numeric
  suffixes. Fragment matching is exact.
- This is a focused Markdown scanner. Multiline constructs, complex nested
  blocks, raw HTML anchors, undefined references, front matter, custom IDs
  and site-generator routing can produce missed or extra findings. Use stable
  snapshots. Symlinks, Windows reparse points and entries named `.git`, `.hg`,
  `.svn`, `.venv`, `node_modules` or `__pycache__` are excluded.

## Develop

```sh
python -m unittest discover -s tests -v
python -m anchordelta examples/before examples/after --json
```

The tests compare the second command's UTF-8 output byte-for-byte with the
checked-in report. Include a minimal before/after case with parser or
comparison changes. The example trees contain deliberate broken links.

[MIT license](LICENSE)
