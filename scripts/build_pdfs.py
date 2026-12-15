"""Build print-ready HTML and render offline PDFs with Playwright's Chromium."""

import argparse
import re
import shutil
import subprocess
from pathlib import Path

if __package__:
    from . import reader_content as rc
else:
    import reader_content as rc

KAMI_FONTS = Path.home() / ".gemini/config/skills/kami/assets/fonts"


def toc_link(identifier, label):
    return (f'<a href="#{identifier}"><span>{rc.esc(label)}</span>'
            f'<span class="toc-leader" aria-hidden="true"></span><span class="toc-page"></span></a>')


def print_toc(edition):
    volumes = []
    for volume in edition.volumes:
        identifier = volume["id"]
        parts = []
        for part in edition.parts[identifier]:
            chapters = "".join(
                f'<li>{toc_link(f'entry-{entry["id"]}', f'{entry["section"]} · {entry["title"]}')}</li>'
                for entry in part["chapters"]
            )
            parts.append(f'<li>{toc_link(part["id"], part["title"])}<ul>{chapters}</ul></li>')
        heading = toc_link(identifier, f'{volume["number"]} · {volume["title"]}')
        volumes.append(f'<li>{heading}<ul>{"".join(parts)}</ul></li>')
    return "".join(volumes)


def print_volume(edition, volume, monthly, annual):
    esc = rc.esc
    identifier = volume["id"]
    opening = rc.prologue_content(edition, monthly) if identifier == "vol-0" else ""
    ledger = rc.ledger_section(edition, annual) if identifier == "vol-6" else ""
    return f"""
<section class="volume" id="{identifier}">
  <header class="volume-header">
    <p class="eyebrow">{esc(volume["number"])} · {esc(volume["period"])}</p>
    <h1>{esc(volume["title"])}</h1>
  </header>
  {opening}{rc.volume_intro(edition, volume)}{ledger}{rc.book_parts(edition, identifier)}
</section>"""


def print_styles():
    local_fonts = "\n".join(
        '@font-face {font-family: "TsangerJinKai02"; '
        f'src: url("{(KAMI_FONTS / f"TsangerJinKai02-W0{weight // 100}.ttf").as_uri()}") format("truetype"); '
        f'font-weight: {weight}; font-display: swap;}}'
        for weight in (400, 500)
    )
    styles = [(rc.SRC / name).read_text(encoding="utf-8") for name in ("book.css", "print.css")]
    return "\n".join([local_fonts, *styles])


def build_html(root, build_dir):
    raw = rc.read_json(root / "data" / "raw" / "index.json", [])
    monthly, annual = rc.ledger_data(root, raw)
    manifest = rc.read_json(root / "data" / "book" / "manifest.json")
    structure = rc.read_json(root / "data" / "book" / "structure.json")
    styles = print_styles()
    print_files = {}
    esc = rc.esc
    for lang in rc.LANGUAGES:
        edition = rc.Edition(root, lang, manifest, structure)
        book, ui = edition.book, edition.ui
        volumes = "".join(print_volume(edition, volume, monthly, annual) for volume in edition.volumes)
        body = f"""
<header class="cover book-cover">
  <div>
    <p class="cover-eyebrow">2012–2026 · {rc.AUTHOR}</p>
    <h1>{esc(book["title"])}</h1>
    <p class="subtitle">{esc(book["subtitle"])}</p>
    <p class="tagline">{esc(book["tagline"])}</p>
  </div>
  <p class="cover-meta">{rc.AUTHOR} · 2012–2026 · {esc(book["compiler_name"])}</p>
</header>
<section class="colophon">
  <h2>{esc(ui["permission"])}</h2>
  <div class="callout prose">{rc.permission(edition)}</div>
  {rc.takeaway(edition, "callout")}
</section>
<nav class="print-toc" aria-label="{esc(ui["sidebar_title"])}">
  <h2>{esc(ui["sidebar_title"])}</h2><ul>{print_toc(edition)}</ul>
</nav>
{volumes}
<div class="back-matter">{rc.takeaway(edition, "takeaway callout")}</div>"""
        path = build_dir / f"book-print-{lang}.html"
        rc.write_text(path, rc.template(
            "print.html", language=edition.language, title=esc(book["title"]), author=esc(book["author_name"]),
            description=esc(book["subtitle"]), styles=styles, body=body,
        ))
        print_files[lang] = path
        print(f"Wrote {path}")
    return print_files


def toc_page_numbers(pdf, pdfinfo):
    result = subprocess.run([pdfinfo, "-dests", "-"], input=pdf, capture_output=True, check=True)
    destinations = re.findall(
        r'^\s*(\d+)\s+\[.*?\] "(vol-[\d-]+|part-[\d-]+|entry-\d+)"',
        result.stdout.decode("utf-8"), re.MULTILINE,
    )
    return {identifier: page for page, identifier in destinations}



def render_pdfs(print_files, docs_dir):
    from playwright.sync_api import sync_playwright

    pdf_dir = docs_dir / "pdf"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdfinfo = shutil.which("pdfinfo")
    options = {"prefer_css_page_size": True, "print_background": True, "outline": True, "tagged": True}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=rc.chromium_args())
        try:
            page = browser.new_page()
            page.route(re.compile(r"^https?://"), lambda route: route.abort())
            for lang, html_path in print_files.items():
                page.goto(html_path.resolve().as_uri(), wait_until="load")
                page.evaluate("document.fonts.ready")
                if lang == "zh":
                    loaded = page.evaluate("""() => [400, 500].every(weight =>
                        [...document.fonts].some(font => font.family === "TsangerJinKai02" &&
                            font.weight === String(weight) && font.status === "loaded"))""")
                    if not loaded:
                        raise RuntimeError(f"Could not load both Kami font weights from {KAMI_FONTS}")
                if pdfinfo:
                    numbers = toc_page_numbers(page.pdf(**options), pdfinfo)
                    page.evaluate("""numbers => {
                        for (const link of document.querySelectorAll(".print-toc a")) {
                            link.querySelector(".toc-page").textContent = numbers[link.hash.slice(1)] || "";
                        }
                    }""", numbers)
                destination = pdf_dir / rc.pdf_filename(lang)
                page.pdf(path=destination, **options)
                print(f"Wrote {destination}")
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html-only", action="store_true", help="Skip Playwright and PDF rendering")
    parser.add_argument("--root", type=Path, default=rc.ROOT, help="Project data root")
    parser.add_argument("--build-dir", type=Path)
    parser.add_argument("--docs-dir", type=Path)
    args = parser.parse_args()
    print_files = build_html(args.root, args.build_dir or args.root / "build")
    if not args.html_only:
        docs_dir = args.docs_dir or args.root / "docs"
        render_pdfs(print_files, docs_dir)
        if __package__:
            from .build_site import build
        else:
            from build_site import build
        build(args.root, docs_dir)


if __name__ == "__main__":
    main()
