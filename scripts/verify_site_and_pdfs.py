"""Verify generated pages on a loopback server and check the three print PDFs."""

import argparse
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

if __package__:
    from . import reader_content as rc
else:
    import reader_content as rc

PREFIX = "/time-is-money-fire/"
VIEWPORTS = {"desktop": {"width": 1280, "height": 800}, "mobile": {"width": 375, "height": 812}}


@contextmanager
def serve_docs(docs_dir):
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(docs_dir.resolve()), **kwargs)

        def do_GET(self):
            self.under_prefix(super().do_GET)

        def do_HEAD(self):
            self.under_prefix(super().do_HEAD)

        def under_prefix(self, handle):
            if not urlsplit(self.path).path.startswith(PREFIX):
                self.send_error(404)
                return
            handle()

        def translate_path(self, path):
            if not urlsplit(path).path.startswith(PREFIX):
                return str(docs_dir / ".no-such-file")
            return super().translate_path("/" + path[len(PREFIX):])

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{PREFIX}"
        finally:
            server.shutdown()
            thread.join()


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def check_pdfs(docs_dir, build_dir):
    errors = []
    for lang in rc.LANGUAGES:
        pdf = docs_dir / "pdf" / rc.pdf_filename(lang)
        print_html = build_dir / f"book-print-{lang}.html"
        if not pdf.is_file():
            errors.append(f"{pdf}: missing PDF")
        else:
            data = pdf.read_bytes()
            if not data.startswith(b"%PDF-"):
                errors.append(f"{pdf}: missing PDF signature")
            if not 300_000 <= len(data) <= 45_000_000:
                errors.append(f"{pdf}: {len(data):,} bytes is outside 300 KB–45 MB")
            if b"/Outlines" not in data:
                errors.append(f"{pdf}: missing PDF bookmarks")
        if not print_html.is_file():
            errors.append(f"{print_html}: missing print HTML")
        elif "{{" in print_html.read_text(encoding="utf-8"):
            errors.append(f"{print_html}: unresolved template token")
    return errors


def check_archive(page, expect, archive):
    results = page.locator("#archive-results li")
    status = page.locator("#archive-status")
    page_size = min(len(archive), 100)
    require(page_size, "The archive has no records to verify")
    expect(results).to_have_count(page_size)
    if len(archive) > 100:
        page.locator("#archive-next").click()
        expect(results.first).to_have_attribute("data-entry-id", str(archive[100][0]))
        page.locator("#archive-prev").click()
        expect(results.first).to_have_attribute("data-entry-id", str(archive[0][0]))

    saved = next((row for row in archive if row[5] and row[1] and row[2]), None)
    require(saved, "The archive has no curated record with a date and category to verify")
    entry_id, date, category, _, _, _ = saved
    page.locator("#archive-year").select_option(date[:4])
    page.locator("#archive-category").select_option(category)
    page.locator("#archive-book-only").check()
    expect(status).to_be_visible()
    expect(results.first).to_have_attribute("data-year", date[:4])
    expect(results.first).to_have_attribute("data-category", category)
    require(results.evaluate_all('(rows) => rows.every(row => row.querySelector("a").getAttribute("href").startsWith("./entry-"))'),
            "In-book archive filter returned a link outside the reader")
    page.locator("#archive-keyword").fill(str(entry_id))
    selected = page.locator(f'#archive-results [data-entry-id="{entry_id}"] a')
    expect(selected).to_have_attribute("href", f"./entry-{entry_id}.html")
    return entry_id


def check_site(docs_dir):
    from playwright.sync_api import expect, sync_playwright

    archive = rc.read_json(docs_dir / "assets" / "archive-index.json")
    with serve_docs(docs_dir) as base, sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=rc.CHROME, headless=True)
        try:
            for name, viewport in VIEWPORTS.items():
                with browser.new_context(viewport=viewport, locale="zh-CN") as context:
                    def route_request(route):
                        url = route.request.url
                        if url.startswith(base):
                            route.continue_()
                        else:
                            route.abort()

                    context.route("http*://**", route_request)
                    page = context.new_page()
                    problems = []
                    page.on("console", lambda msg: problems.append(f"console: {msg.text}") if msg.type == "error" else None)
                    page.on("pageerror", lambda err: problems.append(f"page: {err}"))
                    page.on("response", lambda response: problems.append(f"{response.status} {response.url}") if response.status >= 400 else None)

                    def layout():
                        expect(page.locator("main h1")).to_be_visible()
                        require(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),
                                f"{name}: horizontal overflow on {page.url}")
                        require(not problems, f"{name}: " + "\n".join(problems))

                    def visit(path):
                        page.goto(base + path, wait_until="load")
                        layout()

                    page.goto(base, wait_until="load")
                    expect(page).to_have_url(base + "zh/index.html")
                    for lang in rc.LANGUAGES:
                        visit(f"{lang}/index.html")
                        expect(page.locator("#wealth-chart svg")).to_be_visible()
                        if lang == "zh":
                            page.screenshot(path=docs_dir / "assets" / f"preview-{name}.png", full_page=True)
                            if name == "desktop":
                                page.locator("#wealth-chart").screenshot(path=docs_dir / "assets" / "preview-chart.png")

                    visit("zh/archive.html")
                    entry_id = check_archive(page, expect, archive)
                    layout()
                    visit("zh/vol-1.html")
                    search = page.locator("#search-input")
                    search.fill(f"entry-{entry_id}.html")
                    found = page.locator(f'#search-results a[href="./entry-{entry_id}.html"]')
                    expect(found).to_be_visible()
                    layout()
                    found.click()
                    expect(page).to_have_url(base + f"zh/entry-{entry_id}.html")
                    layout()
                    for lang in ("en", "ja"):
                        page.locator(f'.languages [data-lang="{lang}"]').click()
                        expect(page).to_have_url(base + f"{lang}/entry-{entry_id}.html")
                        layout()
                    page.goto(base, wait_until="load")
                    expect(page).to_have_url(base + "ja/index.html")
                    layout()

                    # Exercise the JSON-free local-file data path with the same browser settings.
                    page.goto((docs_dir / "zh" / "archive.html").resolve().as_uri(), wait_until="load")
                    expect(page.locator("#archive-results li").first).to_be_visible()
                    page.locator("#search-input").fill(f"entry-{entry_id}.html")
                    expect(page.locator(f'#search-results a[href="./entry-{entry_id}.html"]')).to_be_visible()
                    layout()
                print(f"Verified reader, search, archive and language switching at {name} viewport")
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docs-dir", type=Path, default=rc.ROOT / "docs")
    parser.add_argument("--build-dir", type=Path, default=rc.ROOT / "build")
    args = parser.parse_args()
    errors = check_pdfs(args.docs_dir, args.build_dir)
    try:
        check_site(args.docs_dir)
    except (AssertionError, OSError, ImportError, ValueError) as error:
        errors.append(str(error))
    else:
        if not errors:
            print("Verified all three PDF files and print templates")
    if errors:
        parser.exit(1, "\n".join(errors) + "\n")


if __name__ == "__main__":
    main()
