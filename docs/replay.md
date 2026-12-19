# One heading change, three broken links

This is a maintainer-run replay of public history in
[openai/codex](https://github.com/openai/codex). It shows how AnchorDelta handles a real
documentation edit. The upstream project did not participate in this test.

## The change

[Commit `2e95e56`](https://github.com/openai/codex/commit/2e95e5602d5736ea5b3a41e89c20f9db0b820282) changed
only `docs/config.md`. A heading that generated `#mcp_servers` now generated
`#mcp-servers`. No one had edited the following lines in that commit.

| Unchanged source | Line | Replacement at that revision |
| --- | ---: | --- |
| [codex-rs/README.md](https://github.com/openai/codex/blob/2e95e5602d5736ea5b3a41e89c20f9db0b820282/codex-rs/README.md#L26) | 26 | `../docs/config.md#mcp-servers` |
| [codex-rs/config.md](https://github.com/openai/codex/blob/2e95e5602d5736ea5b3a41e89c20f9db0b820282/codex-rs/config.md#L6) | 6 | `../docs/config.md#mcp-servers` |
| [docs/advanced.md](https://github.com/openai/codex/blob/2e95e5602d5736ea5b3a41e89c20f9db0b820282/docs/advanced.md#L65) | 65 | `config.md#mcp-servers` |

AnchorDelta found **3 new failures** across 53 Markdown files and kept 7
older findings separate. All three new diagnostics had `source_unchanged`
set to `true`. In a local copy, applying only those three suggestions brought
the new count to zero and left all seven older findings visible.

## Reproduce the comparison

Download the [parent archive](https://github.com/openai/codex/archive/87a654cf6bf7adaa1d3e785442e7629db8a8205f.zip)
and [changed archive](https://github.com/openai/codex/archive/2e95e5602d5736ea5b3a41e89c20f9db0b820282.zip).
Extract the two ZIPs separately. Name the inner directories containing each
top-level README `before` and `after`. Put them alongside your AnchorDelta
checkout. The comparison itself works offline.

```sh
python -I -B -S AnchorDelta before after --json
```

The expected exit is 1. Look for these summary values.

```json
{
  "before_pages": 53,
  "after_pages": 53,
  "before_links": 89,
  "after_links": 89,
  "new": 3,
  "existing": 7,
  "cleared": 0
}
```

## What the replay uncovered in AnchorDelta

The [original scanner](https://github.com/Anikets29/AnchorDelta/blob/73f7b4e7e4737a8810496bd959770cee6a378df5/anchordelta/markdown.py)
counted 87 local links. It skipped two valid entries on
[lines 51 and 54 of a nested table of contents](https://github.com/openai/codex/blob/2e95e5602d5736ea5b3a41e89c20f9db0b820282/codex-cli/README.md#L50-L55).
Four leading spaces looked like code. The scanner now measures indentation
from the enclosing list item's text column. The [regression test](../tests/test_compare.py)
covers a heading rename reached from a third-level bullet.

## A later upstream fix

The heading changed again. A [later correction](https://github.com/openai/codex/commit/c1bde2a4ef9faeb3ae158cd7990015ac0570db97)
updated the link in `codex-rs/config.md` to `#connecting-to-mcp-servers`.
A separate comparison of just that file and `docs/config.md` at
[the correction's parent](https://github.com/openai/codex/tree/6b0c486861ffcf6e0bbab65697d181985e692ded) and
the correction returned **1 cleared, 0 new**. The earlier suggestions above
belong to the earlier revision.
