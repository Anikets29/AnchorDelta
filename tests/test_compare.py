from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from anchordelta.compare import compare
from anchordelta.tree import Tree


def write(root: Path, files: dict[str, str | bytes]):
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))


class CompareTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.before = Path(tmp.name, "base")
        self.after = Path(tmp.name, "next")
        self.before.mkdir()
        self.after.mkdir()

    def check(self, before, after):
        write(self.before, before)
        write(self.after, after)
        return compare(self.before, self.after)

    def test_renamed_heading_breaks_a_deeply_nested_contents_link(self):
        index = {"README.md": "- Guide\n  - Build\n    - [Modes](build.md#build_modes)"}
        result = self.check(
            {**index, "build.md": "## build_modes"},
            {**index, "build.md": "## Build modes"},
        )
        self.assertEqual(result["new"], [{
            "source": "README.md", "line": 3, "destination": "build.md#build_modes",
            "reason": "missing-fragment", "source_unchanged": True,
            "suggestion": "build.md#build-modes",
        }])
        self.assertEqual(result["summary"]["after_links"], 1)

    def test_target_only_edits_break_two_links_in_an_untouched_page(self):
        links = {"how/start.md": "[a](../api.md#flags)\n[b](/install.md#steps)"}
        result = self.check(
            {**links, "api.md": "# Flags", "install.md": "# Steps"},
            {**links, "api.md": "# CLI flags", "getting started.md": "# Steps"},
        )
        self.assertEqual([r["reason"] for r in result["new"]], ["missing-fragment", "missing-file"])
        self.assertTrue(all(r["source_unchanged"] for r in result["new"]))
        self.assertEqual(result["new"][1]["suggestion"], "/getting%20started.md#steps")

    def test_backlog_ignores_line_query_label_and_equivalent_path_spelling(self):
        result = self.check(
            {"docs/x.md": "[old](./dir/../a%20b.md?mode=1#%C3%A9)"},
            {"docs/x.md": "\n\n[text](</docs/a b.md#é>)"},
        )
        self.assertFalse(result["new"])
        self.assertEqual(result["existing"][0]["line"], 3)
        self.assertFalse(result["existing"][0]["source_unchanged"])

    def test_duplicate_is_new_only_after_old_occurrences_are_consumed(self):
        result = self.check({"x.md": "[a](gone)"}, {"x.md": "\n[b](gone)\n[c](gone)"})
        self.assertEqual([row["line"] for row in result["existing"]], [2])
        self.assertEqual([row["line"] for row in result["new"]], [3])

    def test_source_and_fragment_are_part_of_the_identity(self):
        result = self.check(
            {"p.md": "[a](gone#one)"},
            {"p.md": "[a](gone#two)", "q.md": "[b](gone#one)"},
        )
        self.assertEqual([row["source"] for row in result["new"]], ["p.md", "q.md"])
        self.assertEqual(result["summary"]["cleared"], 1)

    def test_a_changed_reason_is_still_one_existing_failure(self):
        result = self.check(
            {"p.md": "[a](page.md#absent)", "page.md": "# Here"},
            {"p.md": "[a](page.md#absent)"},
        )
        self.assertFalse(result["new"])
        self.assertEqual(result["existing"][0]["reason"], "missing-file")

    def test_case_sensitive_lookup_and_repair_even_on_windows(self):
        result = self.check({}, {"p.md": "[a](api.md?raw=1#go)", "API.md": "# Go"})
        self.assertEqual(result["new"][0]["suggestion"], "API.md?raw=1#go")

    def test_same_page_and_directory_fragments(self):
        result = self.check({}, {
            "toc.md": "# Index\n[t](#index) [a](/#root) [b](d/#child) [x](d/#wrong) [y](d)",
            "README.md": "# Root",
            "index.md": "# Lower priority",
            "d/index.md": "# Child",
        })
        self.assertEqual([r["destination"] for r in result["new"]], ["d/#wrong"])
        self.assertEqual(result["summary"]["after_links"], 5)

    def test_bom_crlf_encoding_unicode_and_single_decoding(self):
        result = self.check({}, {
            "guide/GO.MARKDOWN": "\ufeff# Café\r\n[a](?q#caf%C3%A9) [b](../a%23b.md#資料) "
                                 "[c](../%2520.md) [d](../a+b.svg#icon)\r\n[x](absent)",
            "a#b.md": "資料\n---",
            "%20.md": "",
            "a+b.svg": b"\xff",
        })
        self.assertEqual(result["summary"]["after_pages"], 3)
        self.assertEqual([r["line"] for r in result["new"]], [3])

    def test_external_schemes_and_network_paths_are_never_checked(self):
        with patch("socket.socket", side_effect=AssertionError("unexpected network access")):
            result = self.check({}, {
                "a.md": "[a](https://example.invalid) [b](//example.invalid/file.md) "
                        "[c](mailto:user@example.invalid) ![d](data:image/png;base64,AA) "
                        "[e](file:///does-not-exist) [f](custom+v1:name) [local](#)",
            })
        self.assertEqual(result["summary"]["after_links"], 1)
        self.assertFalse(result["new"])

    def test_traversal_cannot_escape_even_if_the_file_exists(self):
        (self.after.parent / "outside.md").write_bytes(b"# Exists")
        result = self.check({}, {
            "x.md": "[one](../outside.md) [two](/%2e%2E%2Foutside.md) [three](a/../../outside.md)",
        })
        self.assertEqual([r["reason"] for r in result["new"]], ["outside-root"] * 3)

    def test_invalid_targets_and_file_used_as_directory(self):
        result = self.check({}, {
            "x.md": r"[one](%00a) [two](a.md#%FF) [three](a\b.md) [four](C:/a) [five](x.md/)",
        })
        reasons = [row["reason"] for row in result["new"]]
        self.assertEqual(reasons, ["invalid-target"] * 4 + ["missing-file"])
        self.assertTrue(all("suggestion" not in row for row in result["new"]))

    def test_symlink_policy_and_reparse_points(self):
        # A unit fixture also exercises this on Windows without symlink privileges.
        from anchordelta.tree import _redirect
        import stat
        from types import SimpleNamespace

        self.assertTrue(_redirect(SimpleNamespace(st_mode=stat.S_IFLNK)))
        self.assertTrue(_redirect(SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=1024)))
        self.assertFalse(_redirect(SimpleNamespace(st_mode=stat.S_IFREG)))

    def test_ignored_directories_are_not_opened(self):
        result = self.check({}, {
            "x.md": "OK", ".git/config.md": b"\xff", "node_modules/p.md": b"\xfe",
        })
        self.assertEqual(result["summary"]["after_pages"], 1)

    def test_ampersand_in_filename_is_not_an_incomplete_html_entity(self):
        result = self.check({}, {
            "x.md": "[a](tools&copy.md) [b](tools&amp;copy.md)", "tools&copy.md": "",
        })
        self.assertFalse(result["new"])

    def test_ambiguous_renames_get_no_suggestion(self):
        source = {"x.md": "[a](gone.md)"}
        result = self.check(
            {**source, "gone.md": "same"},
            {**source, "new.md": "same", "copy.md": "same"},
        )
        self.assertNotIn("suggestion", result["new"][0])

    def test_suggestions_must_fix_the_entire_link(self):
        result = self.check({}, {
            "d.md": "[a](#retries-x) [b](api.md#absent) [c](#nose)\n# Retries A\n# Retries B",
            "API.md": "# Hello",
        })
        self.assertEqual(len(result["new"]), 3)
        self.assertTrue(all("suggestion" not in row for row in result["new"]))

    def test_duplicate_heading_loss_and_same_page_suggestion(self):
        result = self.check(
            {"x.md": "# Uploads\n# Uploads\n[second](#uploads-1)"},
            {"x.md": "# Uploads\n[second](#uploads-1)"},
        )
        self.assertEqual(result["new"][0]["suggestion"], "#uploads")

    def test_no_silent_pass_if_markdown_is_unreadable_or_candidate_is_empty(self):
        with self.assertRaisesRegex(ValueError, "no Markdown"):
            compare(self.before, self.after)
        write(self.after, {"bad.md": b"\xff"})
        with self.assertRaisesRegex(ValueError, "UTF-8.*bad.md"):
            compare(self.before, self.after)

    def test_root_must_be_a_directory(self):
        write(self.before, {"single.md": "# Title"})
        with self.assertRaisesRegex(ValueError, "directory"):
            Tree.read(self.before / "single.md")
