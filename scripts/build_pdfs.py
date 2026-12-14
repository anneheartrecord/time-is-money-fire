"""Build print-ready HTML and optionally render PDFs using local Chrome."""

import argparse
from pathlib import Path

if __package__:
    from . import reader_content as rc
else:
    import reader_content as rc


def print_toc(edition):
    items = []
    for volume in edition.volumes:
        identifier = volume["id"]
        chapters = "".join(
            f'<li><a href="#entry-{entry["id"]}">{rc.esc(entry["title"])}</a></li>'
            for entry in edition.in_volume(identifier)
        )
        items.append(f'<li><a href="#{identifier}">{rc.esc(volume["number"])} · '
                     f'{rc.esc(volume["title"])}</a><ul>{chapters}</ul></li>')
    return "".join(items)


def print_chapter(edition, entry):
    esc, ui = rc.esc, edition.ui
    anchor = f'entry-{entry["id"]}'
    body, _ = rc.markdown(entry["body_md"], anchor, entry["url"], min_level=4)
    if not body:
        body = f'<p class="missing-notice">{esc(ui["missing"])}</p>'
    return f"""
<article class="chapter" id="{anchor}">
  <header>
    <h3>{esc(entry["title"])}</h3>
    <p class="chapter-meta"><time datetime="{esc(entry["date"])}">{esc(entry["date"])}</time> · {esc(entry["category"])}<br>
      <a class="source-url" href="{esc(entry["url"])}">{esc(entry["url"])}</a>
    </p>
  </header>
  {body}
</article>"""


def print_volume(edition, volume, chart, milestones, annual):
    esc, ui = rc.esc, edition.ui
    identifier = volume["id"]
    intro, _ = rc.markdown(volume["intro_md"], f"{identifier}-intro", edition.book["source_blog_url"], min_level=3)
    special = ""
    if identifier == "vol-0":
        prologue, _ = rc.markdown(edition.prologue, "print-prologue", edition.book["source_blog_url"], min_level=3)
        special = (f'<section><h3>{esc(ui["prologue"])}</h3>{prologue}</section>'
                   f'<section><h3>{esc(ui["chart_title"])}</h3>{chart}{milestones}</section>')
    elif identifier == "vol-6":
        special = f'<section><h3>{esc(ui["ledger_title"])}</h3>{rc.annual_table(edition, annual)}</section>'
    chapters = "".join(print_chapter(edition, entry) for entry in edition.in_volume(identifier))
    return f"""
<section class="volume" id="{identifier}">
  <header class="volume-divider">
    <p class="kicker">{esc(volume["number"])} · {esc(volume["period"])}</p>
    <h2>{esc(volume["title"])}</h2>
  </header>
  {intro}{special}{chapters}
</section>"""


def build_html(root, build_dir):
    raw = rc.read_json(root / "data" / "raw" / "index.json", [])
    monthly, annual = rc.ledger_data(root, raw)
    manifest = rc.read_json(root / "data" / "book" / "manifest.json")
    styles = (rc.SRC / "print.css").read_text(encoding="utf-8")
    print_files = {}
    esc = rc.esc
    for lang in rc.LANGUAGES:
        edition = rc.Edition(root, lang, manifest)
        book, ui = edition.book, edition.ui
        chart, milestones = rc.wealth_chart(edition, monthly)
        volumes = "".join(print_volume(edition, volume, chart, milestones, annual) for volume in edition.volumes)
        body = f"""
<header class="cover">
  <p class="kicker">2012–2026</p>
  <h1>{esc(book["title"])}</h1>
  <p class="subtitle">{esc(book["subtitle"])}</p>
  <p>{esc(book["tagline"])}</p>
  <p class="author">{rc.AUTHOR} · {esc(book["author_name"]) if lang == "en" else "Time is Money"}</p>
</header>
<section class="colophon"><h2>{esc(ui["permission"])}</h2>{rc.permission(edition)}</section>
<nav class="print-toc" aria-label="{esc(ui["sidebar_title"])}">
  <h2>{esc(ui["sidebar_title"])}</h2><ul>{print_toc(edition)}</ul>
</nav>
{volumes}"""
        path = build_dir / f"book-print-{lang}.html"
        rc.write_text(path, rc.template("print.html", language=edition.language, title=esc(book["title"]), styles=styles, body=body))
        print_files[lang] = path
        print(f"Wrote {path}")
    return print_files


def render_pdfs(print_files, docs_dir):
    from playwright.sync_api import sync_playwright

    pdf_dir = docs_dir / "pdf"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    header = ('<div style="width:100%;padding:0 18mm;font:8px Georgia;color:#57646b">'
              'Time is Money</div>')
    footer = ('<div style="width:100%;text-align:center;font:8px Georgia;color:#57646b">'
              '<span class="pageNumber"></span> / <span class="totalPages"></span></div>')
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=rc.CHROME, headless=True)
        try:
            page = browser.new_page()
            page.route("http*://**", lambda route: route.abort())
            for lang, html_path in print_files.items():
                page.goto(html_path.resolve().as_uri(), wait_until="load")
                page.evaluate("document.fonts.ready")
                destination = pdf_dir / rc.pdf_filename(lang)
                page.pdf(
                    path=destination, format="A4", print_background=True, display_header_footer=True,
                    header_template=header, footer_template=footer,
                    margin={"top": "20mm", "bottom": "20mm", "left": "18mm", "right": "18mm"},
                    outline=True, tagged=True,
                )
                print(f"Wrote {destination}")
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html-only", action="store_true", help="Skip Playwright and Chrome")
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
