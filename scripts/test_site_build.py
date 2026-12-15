"""Offline integration tests for both reader builders."""

import json
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from scripts import reader_content as rc
from scripts.verify_site_and_pdfs import check_pdfs

ROOT = Path(__file__).resolve().parents[1]


class HTMLReferences(HTMLParser):
    def __init__(self, document):
        super().__init__()
        self.targets = set()
        self.sections = []
        self.links = []
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "article" and attributes.get("class") == "book-section":
            self.sections.append(attributes["id"])
        for key, value in attrs:
            if key == "id":
                self.targets.add(value)
            elif key in ("href", "src") and value:
                self.links.append(urlsplit(value))


class SiteBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.docs = Path(temporary.name) / "docs"
        cls.build = Path(temporary.name) / "build"
        # The builders must work with and without an existing local PDF.
        pdf = cls.docs / "pdf" / "time-is-money-zh.pdf"
        pdf.parent.mkdir(parents=True)
        pdf.write_bytes(b"%PDF-1.7\n/Type /Page\n/Type /Page\n/Type /Pages\n")
        cls.site_log = cls.run_script("build_site.py", "--docs-dir", cls.docs)
        cls.print_log = cls.run_script("build_pdfs.py", "--html-only", "--build-dir", cls.build, "--docs-dir", cls.docs)

    @staticmethod
    def run_script(name, *args):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / name), *map(str, args)],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if result.returncode:
            raise AssertionError(f"{name} exited {result.returncode}\n{result.stdout}\n{result.stderr}")
        return result.stdout

    def test_site_outputs(self):
        self.assertEqual((self.docs / ".nojekyll").read_bytes(), b"")
        redirect = (self.docs / "index.html").read_text()
        manifest = rc.read_json(ROOT / "data" / "book" / "manifest.json")
        structure = rc.read_json(ROOT / "data" / "book" / "structure.json")
        for lang in rc.LANGUAGES:
            with self.subTest(lang=lang):
                directory = self.docs / lang
                self.assertIn(f'./{lang}/index.html', redirect)
                for name in ("index", "archive", *(f"vol-{i}" for i in range(7))):
                    self.assertTrue((directory / f"{name}.html").is_file())
                editorial = rc.read_json(ROOT / "content" / "editorial" / f"{lang}.json")
                cover = (directory / "index.html").read_text()
                self.assertIn(rc.esc(editorial["ui"]["preface_heading"]), cover)
                self.assertIn(editorial["book"]["repo_url"], cover)
                self.assertIn('href="./vol-1.html" class="btn-primary"', cover)
                self.assertIn('class="exec-summary prose"', cover)
                for volume, group in structure.items():
                    document = (directory / f"{volume}.html").read_text()
                    expected = [f"entry-{entry_id}" for part in group["parts"] for entry_id in part["entry_ids"]]
                    self.assertEqual(HTMLReferences(document).sections, expected)
                    for entry in expected:
                        stub = (directory / f"{entry}.html").read_text()
                        href = f"./{volume}.html#{entry}"
                        self.assertIn(f'content="0; url={href}"', stub)
                        self.assertIn(f'location.replace("{href}")', stub)
                        self.assertIn(f'href="{href}"', stub)
                        self.assertNotIn('class="book-section"', stub)
                first_volume = (directory / "vol-1.html").read_text()
                self.assertEqual(len(HTMLReferences(first_volume).sections), 36)
                self.assertIn("§ 1.36", first_volume)
                self.assertNotIn('class="reader-qa"', first_volume)
                self.assertNotIn("作者评论区答疑", first_volume)
                self.assertNotIn("著者コメント返信", first_volume)
                self.assertNotIn("Comment Replies", first_volume)
                search = json.loads((directory / "search-index.json").read_text())
                self.assertEqual(len(search), 7 + len(manifest))
                targets = {row[0] for row in search}
                self.assertEqual(targets, {f"vol-{i}.html#top" for i in range(7)} |
                                 {f'{entry["volume_id"]}.html#entry-{entry["id"]}' for entry in manifest})
                self.assertTrue((directory / "search-index.js").is_file())
                appendix = (directory / "vol-6.html").read_text()
                self.assertEqual(appendix.count('<th scope="col">'), 9)
                self.assertIn("<td>2012</td>", appendix)
                self.assertIn("<td>2026</td>", appendix)
        self.assertRegex(self.site_log, r"zh: \d+/\d+ chapters missing text")
        self.assertIn("2 页", (self.docs / "zh" / "index.html").read_text())
        self.assertIn("PDF coming soon", (self.docs / "en" / "index.html").read_text())

    def test_compact_archive_index(self):
        index = self.docs / "assets" / "archive-index.json"
        rows = json.loads(index.read_text())
        source = rc.read_json(ROOT / "data" / "raw" / "index.json")
        self.assertEqual(len(rows), len(source))
        self.assertTrue(all(len(row) == 6 for row in rows))
        self.assertTrue(all("/" not in row[1] for row in rows))
        self.assertLess(index.stat().st_size, 500_000)
        self.assertTrue(index.with_suffix(".js").is_file())

    def test_all_html_uses_relative_internal_paths(self):
        documents = {}
        for path in (*self.docs.rglob("*.html"), *self.build.rglob("*.html")):
            with self.subTest(path=path.name):
                document = path.read_text()
                self.assertNotRegex(document, r"""(?:href|src)\s*=\s*["']/""")
                documents[path] = HTMLReferences(document)
        for path, references in documents.items():
            for link in references.links:
                if not link.scheme and not link.netloc:
                    target = (path.parent / unquote(link.path)).resolve() if link.path else path
                    self.assertTrue(target.is_file(), f"{path.name} points at missing {target}")
                    if link.fragment and target in documents:
                        self.assertIn(unquote(link.fragment), documents[target].targets)

    def test_print_html_embeds_chart_and_permission(self):
        for lang in rc.LANGUAGES:
            with self.subTest(lang=lang):
                path = self.build / f"book-print-{lang}.html"
                document = path.read_text()
                editorial = rc.read_json(ROOT / "content" / "editorial" / f"{lang}.json")
                self.assertIn(rc.esc(editorial["book"]["permission_notice"]), document)
                self.assertIn(rc.AUTHOR, document)
                self.assertIn("TsangerJinKai02", document)
                self.assertIn(rc.esc(editorial["ui"]["preface_heading"]), document)
                self.assertIn(editorial["book"]["repo_url"], document)
                self.assertEqual(len(HTMLReferences(document).sections), 200)
                self.assertIn('href="#part-1-1"', document)
                self.assertIn('href="#entry-3"', document)
                self.assertIn('<svg class="wealth-svg"', document)
                self.assertIn('class="chart-net"', document)
                self.assertIn('href="#vol-6"', document)
                self.assertIn("3,569", document)
                self.assertNotIn('class="reader-qa"', document)
                self.assertNotIn("{{", document)
        self.assertFalse((self.docs / "pdf" / "time-is-money-ja.pdf").exists())

    def test_pdf_checks_report_missing_and_invalid_files(self):
        errors = "\n".join(check_pdfs(self.docs, self.build))
        self.assertIn("missing PDF bookmarks", errors)
        self.assertIn("time-is-money-en.pdf: missing PDF", errors)
        self.assertNotIn("unresolved template token", errors)

    def test_markdown_renders_book_blocks_and_safe_links(self):
        document, headings = rc.markdown(
            "### TL;DR\n\nA **bold** *italic* phrase.\n\n> Quote\n\n"
            "1. First\n2. Second\n\n- Item\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n\n"
            "[source](https://example.org/) [unsafe](javascript:alert(1))\n\n### TL;DR",
            "test",
        )
        self.assertEqual(headings, [("test-tl-dr", "TL;DR"), ("test-tl-dr-2", "TL;DR")])
        for tag in ("<strong>", "<em>", "<blockquote>", "<ol>", "<ul>", "<table>"):
            self.assertIn(tag, document)
        self.assertIn('href="https://example.org/"', document)
        self.assertNotIn("javascript:", document)


if __name__ == "__main__":
    unittest.main()
