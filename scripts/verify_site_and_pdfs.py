"""Verify generated pages on a loopback server and check the three print PDFs."""

import argparse
import errno
import mimetypes
import re
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import unquote, urlsplit

if __package__:
    from . import reader_content as rc
    from .build_pdfs import KAMI_FONTS
else:
    import reader_content as rc
    from build_pdfs import KAMI_FONTS

PREFIX = "/time-is-money-fire/"
VIEWPORTS = {"desktop": {"width": 1440, "height": 900}, "mobile": {"width": 390, "height": 844}}
REPO = "https://github.com/anneheartrecord/time-is-money-fire"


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

    try:
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    except OSError as error:
        if error.errno not in (errno.EACCES, errno.EPERM):
            raise
        print("Loopback bind is blocked. Serving the same subpath through Playwright routes.")
        yield f"http://127.0.0.1{PREFIX}", True
        return
    with server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{PREFIX}", False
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
            if len(data) >= 45_000_000:
                errors.append(f"{pdf}: {len(data):,} bytes exceeds the 45 MB limit")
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
    require(results.evaluate_all(r'(rows) => rows.every(row => /^\.\/vol-\d\.html#entry-\d+$/.test(row.querySelector("a").getAttribute("href")))'),
            "In-book archive filter returned a link outside the reader")
    page.locator("#archive-keyword").fill(str(entry_id))
    selected = page.locator(f'#archive-results [data-entry-id="{entry_id}"] a')
    expect(selected).to_have_attribute("href", f"./{saved[5]}.html#entry-{entry_id}")
    return entry_id, saved[5]


def route_offline(route, base, intercept_local, docs_dir):
    url = route.request.url
    if url.startswith(base):
        if not intercept_local:
            route.continue_()
            return
        path = (docs_dir / unquote(urlsplit(url).path[len(PREFIX):])).resolve()
        if path.is_dir():
            path /= "index.html"
        if path.is_relative_to(docs_dir.resolve()) and path.is_file():
            route.fulfill(path=path, content_type=mimetypes.guess_type(path)[0] or "application/octet-stream")
        else:
            route.fulfill(status=404, body="Not found")
        return
    if url.startswith("https://cdn.jsdelivr.net/npm/@fontsource"):
        route.fulfill(content_type="text/css", body="", headers={"access-control-allow-origin": "*"})
        return
    kami = "https://cdn.jsdelivr.net/gh/tw93/Kami@main/assets/fonts/"
    if url.startswith(kami) and url.removeprefix(kami) in {"TsangerJinKai02-W04.ttf", "TsangerJinKai02-W05.ttf"}:
        font = KAMI_FONTS / url.removeprefix(kami)
        if font.is_file():
            route.fulfill(path=font, content_type="font/ttf", headers={"access-control-allow-origin": "*"})
        else:
            route.fulfill(status=204, headers={"access-control-allow-origin": "*"})
        return
    route.abort()


def check_site(docs_dir):
    from playwright.sync_api import expect, sync_playwright

    archive = rc.read_json(docs_dir / "assets" / "archive-index.json")
    with serve_docs(docs_dir) as (base, intercept_local), sync_playwright() as playwright:
        args = [*rc.chromium_args(), "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]
        for name, viewport in VIEWPORTS.items():
            browser = playwright.chromium.launch(args=args)
            try:
                context = browser.new_context(viewport=viewport, locale="zh-CN", reduced_motion="reduce")
                context.route(re.compile(r"^https?://"), lambda route: route_offline(route, base, intercept_local, docs_dir))
                page = context.new_page()
                page.set_default_timeout(8000)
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

                search = page.locator("#book-search")
                drawer = page.locator("#mobile-drawer")
                page.goto(base, wait_until="load")
                expect(page).to_have_url(base + "zh/index.html")
                for lang in rc.LANGUAGES:
                    visit(f"{lang}/index.html")
                    expect(page.locator("#wealth-chart svg")).to_be_visible()
                    expect(page.locator(".book-cover a.btn-ghost").last).to_have_attribute("href", REPO)
                    expect(page.locator(".book-section")).to_have_count(7)
                    if lang == "zh":
                        page.evaluate("document.fonts.ready")
                        page.screenshot(path=docs_dir / "assets" / f"preview-{name}.png")
                        if name == "desktop":
                            page.locator("#wealth-chart").screenshot(path=docs_dir / "assets" / "preview-chart.png")

                    visit(f"{lang}/vol-1.html")
                    expect(page.locator(".book-section")).to_have_count(36)
                    expect(page.locator(".nav-star")).to_have_attribute("href", REPO)
                    expect(page.locator(".takeaway a")).to_have_attribute("href", REPO)
                    page.keyboard.press("Meta+k")
                    expect(search).to_be_visible()
                    search.locator("#search-input").fill("entry-3")
                    expect(search.locator('a[href="./vol-1.html#entry-3"]')).to_be_visible()
                    if name == "mobile":
                        page.keyboard.press("Escape")
                        expect(search).to_be_hidden()
                        page.locator("#toc-trigger").click()
                        expect(drawer).to_be_visible()
                        expect(drawer.locator("nav").first.locator(":scope > ul > li")).to_have_count(7)
                        page.keyboard.press("Escape")
                        expect(drawer).to_be_hidden()
                        page.locator("#toc-trigger").click()
                        drawer.locator('a[href="#entry-3"]').click()
                        expect(drawer).to_be_hidden()
                    else:
                        search.locator('a[href="./vol-1.html#entry-3"]').click()
                        expect(search).to_be_hidden()
                        active = page.locator('.toc a[href="#entry-3"]')
                        expect(active).to_have_attribute("aria-current", "location")
                        if lang == "zh":
                            page.locator("#part-1-1").evaluate("(part) => part.scrollIntoView()")
                            page.screenshot(path=docs_dir / "assets" / "preview-volume.png")

                    anchor = f"{lang}/vol-1.html#entry-3"
                    expect(page).to_have_url(base + anchor)
                    layout()
                    for target in (target for target in rc.LANGUAGES if target != lang):
                        page.locator(f'.languages [data-lang="{target}"]').click()
                        expect(page).to_have_url(base + f"{target}/vol-1.html#entry-3")
                        layout()
                    page.goto(base + f"{lang}/entry-3.html")
                    expect(page).to_have_url(base + anchor)
                    layout()
                    visit(f"{lang}/vol-6.html")
                    expect(page.locator(".ledger-table tbody tr")).to_have_count(15)
                    expect(page.locator('.ledger-table tbody a[href^="' + rc.FC2 + '"]')).to_have_count(15)
                    page.locator("#theme-toggle").click()
                    require(page.locator("main h1").evaluate("(h) => getComputedStyle(h).color") == "rgb(236, 233, 223)",
                            f"{name}: dark mode heading color is incorrect for {lang}")
                    page.locator("#theme-toggle").click()

                visit("zh/archive.html")
                entry_id, volume = check_archive(page, expect, archive)
                layout()
                page.goto((docs_dir / "zh" / "archive.html").resolve().as_uri(), wait_until="load")
                expect(page.locator("#archive-results li").first).to_be_visible()
                page.locator("#search-trigger").click()
                search.locator("#search-input").fill(f"entry-{entry_id}")
                expect(search.locator(f'a[href="./{volume}.html#entry-{entry_id}"]')).to_be_visible()
                layout()
            finally:
                browser.close()
            print(f"Verified reader, search, archive and language switching at {name} viewport")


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
