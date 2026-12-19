import unittest

from anchordelta.markdown import Link, parse


class MarkdownTests(unittest.TestCase):
    def test_balanced_destinations_images_and_titles(self):
        doc = parse(
            '[notes [v2]](notes(change(1)).md "notes")\n'
            "![plot](<plots/a b.png> 'legend')\n"
            r"[escaped](old\(1\).md) and [empty]()"
        )
        self.assertEqual(doc.links, (
            Link(1, "notes(change(1)).md"), Link(2, "plots/a b.png"),
            Link(3, r"old\(1\).md"), Link(3, ""),
        ))

    def test_link_wrapped_image(self):
        doc = parse("[![record](dot.svg)](recorder.md)")
        self.assertEqual(doc.links, (Link(1, "dot.svg"), Link(1, "recorder.md")))

    def test_nested_contents_keep_original_line_numbers(self):
        doc = parse(
            "- Guide\n  - Install\n    - [Windows](#windows)\n"
            "  - Build\n    - [Linux](#linux)\n- [Overview](#overview)"
        )
        self.assertEqual(doc.links, (
            Link(3, "#windows"), Link(5, "#linux"), Link(6, "#overview"),
        ))

    def test_ordered_lists_use_marker_width_and_preserve_references(self):
        doc = parse("10. Guide\n    + Details\n      1) [read][doc]\n\n[doc]: guide.md")
        self.assertEqual(doc.links, (Link(3, "guide.md", 5),))

    def test_lists_and_indented_code_have_separate_margins(self):
        doc = parse(
            "    - [standalone code](a)\n\n- Guide\n\n      - [list code](b)\n"
            "  - Child\n    See [real](c)\n\n        [code](d)\n"
            "After list\n\n    - [standalone code](e)\n"
        )
        self.assertEqual(doc.links, (Link(7, "c"),))

    def test_list_fence_does_not_consume_the_following_list_item(self):
        doc = parse("- Guide\n  - ~~~md\n    [hidden](x)\n    ~~~\n  - [visible](y)")
        self.assertEqual(doc.links, (Link(5, "y"),))

    def test_top_level_fence_ignores_fake_list_markers(self):
        doc = parse("~~~\n- One\n  - Two\n~~~\n\n    - [code](a)\n[real](b)")
        self.assertEqual(doc.links, (Link(7, "b"),))

    def test_tab_stops_and_padding_after_markers(self):
        doc = parse("-\tMain\n\t- [nested](a)\n-     [code](b)\n- [visible](c)")
        self.assertEqual(doc.links, (Link(2, "a"), Link(4, "c")))

    def test_quoted_list_does_not_leak_into_top_level_code(self):
        doc = parse("> - Main\n>   - Child\n>     - [link](a)\n\n    - [code](b)")
        self.assertEqual(doc.links, (Link(3, "a"),))

    def test_unclosed_fence_ends_on_leaving_the_list(self):
        doc = parse("- ~~~\n  [code](x)\n\n[next paragraph](y)")
        self.assertEqual(doc.links, (Link(4, "y"),))

    def test_horizontal_rule_does_not_open_a_list(self):
        doc = parse("* * *\n\n    [code](x)\n\n- - -\n\n    [code](y)")
        self.assertEqual(doc.links, ())

    def test_reference_uses_preserve_both_line_numbers(self):
        doc = parse(
            "[first][A B]\n[A   b][]\n[a b]\n[unknown]\n\n"
            '[a   B]: <folder/a b.md> "title"\n[A B]: ignored.md\n[unused]: stale.md'
        )
        self.assertEqual(doc.links, tuple(Link(i, "folder/a b.md", 6) for i in (1, 2, 3)))

    def test_code_fences_must_match_character_and_length(self):
        doc = parse(
            "~~~~text\n# fake\n~~~\n[wrong](a)\n```\n[no](b)\n~~~~~\n"
            "> ```md\n> [quoted](c)\n> ```\n[real](d)\n"
            "    [indented](e)\n\t# ignored"
        )
        self.assertEqual(doc.links, (Link(11, "d"),))
        self.assertFalse(doc.anchors)

    def test_comments_escapes_and_inline_code(self):
        doc = parse(
            r"\[no](a) `[code](b)` ``[mixed](`c`)`` [yes](d) <!-- [hidden](e)" "\n"
            "# hidden\n--> [again](f) <!-- [no](g) -->"
        )
        self.assertEqual(doc.links, (Link(1, "d"), Link(3, "f")))
        self.assertFalse(doc.anchors)

    def test_code_delimiters_cannot_create_links_or_headings(self):
        doc = parse("`# not a heading`\n[not a link]`(lost.md)`\n# Run `init_db`")
        self.assertEqual(doc.links, ())
        self.assertEqual(doc.anchors, {"run-init_db"})

    def test_unicode_headings_and_visible_link_text(self):
        doc = parse(
            "# **Café** / 東京! ###\n## API_v2 &amp; [Setup](doc.md) ##\n"
            "Поиск `find()`\n====\n_Noise_ & signal\n---\n#no-space"
        )
        self.assertEqual(doc.anchors, {"café--東京", "api_v2--setup", "поиск-find", "noise--signal"})
        self.assertEqual(doc.links, (Link(2, "doc.md"),))

    def test_duplicate_headings_avoid_existing_numbered_ids(self):
        doc = parse("# Test\n## Test-1\n## Test\n### Test\n# Test-1")
        self.assertEqual(doc.anchors, {"test", "test-1", "test-2", "test-3", "test-1-1"})

    def test_inline_code_preserves_identifier_underscores(self):
        doc = parse("# Use `__init__` or **build_it**\n## __Hello__")
        self.assertEqual(doc.anchors, {"use-__init__-or-build_it", "hello"})

    def test_unclosed_syntax_is_not_a_destination(self):
        doc = parse("[unclosed](a(b)\n[bad](<unclosed)\n[bad](ok.md garbage)\n[ok](yes.md)")
        self.assertEqual(doc.links, (Link(4, "yes.md"),))
