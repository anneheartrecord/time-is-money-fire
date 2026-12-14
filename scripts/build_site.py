"""Build the trilingual static reader from local files."""

import argparse
import shutil
from pathlib import Path

if __package__:
    from . import reader_content as rc
else:
    import reader_content as rc


def link(href, label, attributes=""):
    return f'<a href="{rc.esc(href)}"{attributes}>{rc.esc(label)}</a>'


def toc_list(items):
    return "<ul>" + "".join(f"<li>{link('#' + anchor, title)}</li>" for anchor, title in items) + "</ul>"


def page(edition, name, title, content, headings, volume_id=None):
    lang, ui = edition.lang, edition.ui
    current = f"{lang}/{name}.html"
    local = lambda target: rc.relative(current, target)
    esc = rc.esc
    nav = "".join(
        link(local(f"{lang}/{target}"), ui[key])
        for target, key in (("index.html", "nav_home"), ("archive.html", "nav_archive"), ("index.html#pdf", "nav_pdf"))
    )
    languages = "".join(
        link(local(f"{target}/{name}.html"), label,
             f' lang="{language}" hreflang="{language}" data-lang="{target}"'
             + (' aria-current="page"' if target == lang else ""))
        for target, (language, label) in rc.LANGUAGES.items()
    )
    header = f"""
<a class="skip-link" href="#main-content">{esc(ui["skip"])}</a>
<header class="topbar">
  <div class="topbar-inner">
    {link(local(f"{lang}/index.html"), "Time is Money", ' class="brand"')}
    <nav class="topnav">{nav}</nav>
    <div class="search" id="book-search">
      <label class="sr-only" for="search-input">{esc(ui["search"])}</label>
      <input type="search" id="search-input" placeholder="{esc(ui["nav_search_placeholder"])}"
        autocomplete="off" aria-controls="search-results" aria-expanded="false">
      <div class="search-results" id="search-results" hidden></div>
    </div>
    <button class="theme-toggle" id="theme-toggle" type="button" aria-label="{esc(ui["theme"])}" title="{esc(ui["theme"])}" aria-pressed="false">
      <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M20 15a8 8 0 0 1-11-11A8.5 8.5 0 1 0 20 15Z"/></svg>
    </button>
    <nav class="languages" aria-label="{esc(ui["language_label"])}">{languages}</nav>
  </div>
</header>"""
    volumes = "".join(
        "<li>" + link(local(f'{lang}/{volume["id"]}.html'),
                       f'{volume["number"]} · {volume["title"]}',
                       ' aria-current="page"' if volume_id == volume["id"] else "") + "</li>"
        for volume in edition.volumes
    )
    sidebar = (f'<aside class="sidebar"><details data-responsive><summary>{esc(ui["sidebar_title"])}</summary>'
               f'<nav aria-label="{esc(ui["sidebar_title"])}"><ul>{volumes}</ul></nav></details></aside>')
    toc = (f'<aside class="toc"><details data-responsive><summary>{esc(ui["toc_title"])}</summary>'
           f'<nav aria-label="{esc(ui["toc_title"])}">{toc_list(headings)}</nav></details></aside>') if headings else ""
    footer = f'<footer class="site-footer">{esc(ui["footer_attribution"])}</footer>'
    config = rc.json_text({
        "search": local(f"{lang}/search-index"),
        "archive": local("assets/archive-index"),
        **({"categoryMap": edition.category_map} if name == "archive" else {}),
        "fc2": rc.FC2,
        "ui": {key: ui[key] for key in ("no_matches", "load_error", "results", "badge_in_book", "meta_comments")},
    }).replace("<", "\\u003c")
    return rc.template(
        "page.html", language=edition.language, title=esc(title), assets=local("assets"),
        header=header, sidebar=sidebar, content=content, toc=toc, footer=footer, config=config,
    )


def pdf_cards(edition, docs_dir):
    ui = edition.ui
    path = docs_dir / "pdf" / rc.pdf_filename(edition.lang)
    url = rc.relative(f"{edition.lang}/index.html", f"pdf/{path.name}")
    actions = (
        (ui["nav_pdf"], " download"),
        (ui["btn_preview_pdf"], ' target="_blank" rel="noopener"'),
    )
    if path.is_file():
        data = path.read_bytes()
        size = f"{len(data) / 1_000_000:.2f} MB"
        count = rc.pdf_page_count(data)
        metadata = size + (f' · {ui["pdf_pages"].format(count=count)}' if count else "")
        cards = [link(url, label, attributes) for label, attributes in actions]
    else:
        metadata = ui["pdf_pending"]
        cards = [f'<span>{rc.esc(label)}</span>' for label, _ in actions]
    return '<div class="pdf-cards">' + "".join(
        f'<div class="pdf-card">{card}<small>{rc.esc(metadata)}</small></div>' for card in cards
    ) + "</div>"


def home(edition, docs_dir, monthly):
    ui, book = edition.ui, edition.book
    esc = rc.esc
    prologue, subheadings = rc.markdown(edition.prologue, "prologue", book["source_blog_url"], min_level=3)
    chart, milestone_table = rc.wealth_chart(edition, monthly, interactive=True)
    cards = "".join(
        f'<a class="volume-card" href="./{esc(volume["id"])}.html">'
        f'<span class="eyebrow">{esc(volume["number"])} · {esc(volume["period"])}</span>'
        f'<strong>{esc(volume["title"])}</strong></a>' for volume in edition.volumes
    )
    headings = [
        ("permission", ui["permission"]), ("pdf", ui["nav_pdf"]), ("wealth", ui["chart_title"]),
        ("prologue", ui["prologue"]), *subheadings, ("volumes", ui["volumes"]),
    ]
    body = f"""
<header class="hero">
  <p class="eyebrow">2012–2026 <span>·</span> {rc.AUTHOR}</p>
  <h1>{esc(book["title"])}</h1>
  <p class="subtitle">{esc(book["subtitle"])}</p>
  <p class="tagline">{esc(book["tagline"])}</p>
  {link("./vol-0.html", ui["btn_start_reading"], ' class="primary-button"')}
</header>
<section class="content-section" aria-labelledby="permission">
  <h2 id="permission">{esc(ui["permission"])}</h2>{rc.permission(edition)}
</section>
<section class="content-section" aria-labelledby="pdf">
  <h2 id="pdf">{esc(ui["nav_pdf"])}</h2>{pdf_cards(edition, docs_dir)}
</section>
<section class="content-section" aria-labelledby="wealth">
  <h2 id="wealth">{esc(ui["chart_title"])}</h2>{chart}{milestone_table}
</section>
<section class="content-section prose" aria-labelledby="prologue">
  <h2 id="prologue">{esc(ui["prologue"])}</h2>{prologue}
</section>
<section class="content-section" aria-labelledby="volumes">
  <h2 id="volumes">{esc(ui["volumes"])}</h2><div class="volume-grid">{cards}</div>
</section>"""
    return page(edition, "index", book["title"], body, headings)


def chapter_meta(entry, ui):
    date = rc.esc(entry["date"])
    return (f'<span>{rc.esc(ui["meta_date"])} <time datetime="{date}">{date}</time></span> · '
            f'<span>{rc.esc(ui["meta_category"])} {rc.esc(entry["category"])}</span> · '
            f'<span>{rc.esc(ui["meta_comments"])} {rc.esc(entry.get("comment_count", 0))}</span>')


def volume_page(edition, volume, annual):
    ui = edition.ui
    esc = rc.esc
    identifier = volume["id"]
    intro, headings = rc.markdown(volume["intro_md"], "intro", edition.book["source_blog_url"])
    chapters = "".join(
        f'<li><h3>{link(f"./entry-{entry["id"]}.html", entry["title"])}</h3>'
        f'<p class="metadata">{chapter_meta(entry, ui)}</p>'
        f'<p>{esc(entry["summary"] or (ui["missing"] if not entry["body_md"].strip() else ""))}</p></li>'
        for entry in edition.in_volume(identifier)
    )
    ledger = ""
    if identifier == "vol-6":
        ledger = (f'<section class="content-section" aria-labelledby="annual"><h2 id="annual">{esc(ui["ledger_title"])}</h2>'
                  f'{rc.annual_table(edition, annual)}</section>')
        headings.append(("annual", ui["ledger_title"]))
    headings += [("chapters", ui["chapters"])]
    body = f"""
<header class="page-heading">
  <p class="eyebrow">{esc(volume["number"])} · {esc(volume["period"])}</p>
  <h1>{esc(volume["title"])}</h1>
</header>
<div class="prose volume-intro">{intro}</div>
{ledger}
<section class="content-section" aria-labelledby="chapters">
  <h2 id="chapters">{esc(ui["chapters"])}</h2><ol class="chapter-list">{chapters}</ol>
</section>"""
    return page(edition, identifier, volume["title"], body, headings, identifier)


def entry_page(edition, entry, previous, following):
    ui, esc = edition.ui, rc.esc
    identifier = f'entry-{entry["id"]}'
    back = link(f'./{entry["volume_id"]}.html', ui["btn_back_volume"])
    source = link(entry["url"], ui["btn_original_post"])
    body, headings = rc.markdown(entry["body_md"], identifier, entry["url"])
    if not body:
        body = f'<p class="missing-notice">{esc(ui["missing"])}</p>'
    chapter_nav = "".join(
        f'<div><small>{esc(ui[key])}</small>{link(f"./entry-{neighbor["id"]}.html", neighbor["title"], f" rel={relation}")}</div>'
        for neighbor, key, relation in ((previous, "btn_prev_chapter", "prev"), (following, "btn_next_chapter", "next"))
        if neighbor
    )
    content = f"""
<article>
<header class="page-heading">
  <p class="breadcrumb">{back}</p>
  <h1 id="chapter-title">{esc(entry["title"])}</h1>
  <p class="metadata">{chapter_meta(entry, ui)}</p>
  <p>{source}</p>
</header>
<div class="prose">{body}</div>
</article>
<nav class="chapter-nav">{chapter_nav}</nav>"""
    return page(edition, identifier, entry["title"], content,
                [("chapter-title", entry["title"]), *headings], entry["volume_id"])


def archive_page(edition):
    ui, esc = edition.ui, rc.esc
    years = "".join(f'<option value="{year}">{year}</option>' for year in range(2026, 2011, -1))
    body = f"""
<header class="page-heading">
  <h1 id="archive-title">{esc(ui["archive_title"])}</h1>
  <p>{esc(ui["archive_desc"])}</p>
</header>
<div class="archive-filters" id="archive-filters">
  <label>{esc(ui["years"])}<select id="archive-year"><option value="">{esc(ui["archive_filter_year"])}</option>{years}</select></label>
  <label>{esc(ui["categories"])}<select id="archive-category"><option value="">{esc(ui["archive_filter_cat"])}</option></select></label>
  <label>{esc(ui["keyword"])}<input type="search" id="archive-keyword" placeholder="{esc(ui["archive_search_placeholder"])}"></label>
  <label class="checkbox"><input type="checkbox" id="archive-book-only"> {esc(ui["archive_filter_book_only"])}</label>
</div>
<p id="archive-status" class="metadata" role="status"></p>
<ol id="archive-results" class="archive-list"></ol>
<nav class="pagination" aria-label="{esc(ui["pagination"])}" id="archive-pagination" hidden>
  <button type="button" id="archive-prev">{esc(ui["btn_prev_chapter"])}</button>
  <button type="button" id="archive-next">{esc(ui["btn_next_chapter"])}</button>
</nav>"""
    return page(edition, "archive", ui["archive_title"], body, [("archive-title", ui["archive_title"])])


def search_rows(edition):
    for volume in edition.volumes:
        yield [f'{volume["id"]}.html', volume["title"], volume["intro_md"]]
    for entry in edition.chapters:
        yield [f'entry-{entry["id"]}.html', entry["title"],
               " ".join((entry["category"], entry["summary"], entry["body_md"]))]


def write_index(path, rows, key):
    data = rc.json_text(rows)
    rc.write_text(path.with_suffix(".json"), data)
    # Local file URLs cannot fetch JSON in Chromium. Load the same data as a classic script there.
    rc.write_text(path.with_suffix(".js"), f'window.readerIndexes ||= {{}};\nwindow.readerIndexes.{key} = {data};\n')


def build(root, docs_dir):
    assets = docs_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    (docs_dir / "pdf").mkdir(exist_ok=True)
    for name in ("styles.css", "theme.js", "app.js"):
        shutil.copyfile(rc.SRC / name, assets / name)
    rc.write_text(docs_dir / ".nojekyll", "")
    shutil.copyfile(rc.SRC / "redirect.html", docs_dir / "index.html")

    manifest = rc.read_json(root / "data" / "book" / "manifest.json")
    raw = rc.read_json(root / "data" / "raw" / "index.json", [])
    monthly, annual = rc.ledger_data(root, raw)
    monthly_keys = ("year_month", "total_assets_man", "after_tax_assets_man", "cumulative_return_pct", "asset_url")
    rc.write_text(assets / "ledger.json", rc.json_text({
        "monthly": [{key: row.get(key) for key in monthly_keys} for row in monthly], "annual": annual,
    }))
    volume_by_post = {int(entry["id"]): entry["volume_id"] for entry in manifest}
    archive = [
        [int(post["id"]), rc.canonical_date(post.get("date")), post.get("category") or "",
         post["title"], post.get("comment_count") or 0, volume_by_post.get(int(post["id"]))]
        for post in raw
    ]
    write_index(assets / "archive-index", archive, "archive")

    for lang in rc.LANGUAGES:
        edition = rc.Edition(root, lang, manifest)
        destination = docs_dir / lang
        rc.write_text(destination / "index.html", home(edition, docs_dir, monthly))
        rc.write_text(destination / "archive.html", archive_page(edition))
        for volume in edition.volumes:
            rc.write_text(destination / f'{volume["id"]}.html', volume_page(edition, volume, annual))
        chapters = [None, *edition.chapters, None]
        for previous, entry, following in zip(chapters, chapters[1:], chapters[2:]):
            rc.write_text(destination / f'entry-{entry["id"]}.html', entry_page(edition, entry, previous, following))
        write_index(destination / "search-index", list(search_rows(edition)), "search")
    print(f"Built {len(raw):,} archive entries and {len(manifest)} chapter URLs per language in {docs_dir}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=rc.ROOT, help="Project data root")
    parser.add_argument("--docs-dir", type=Path, help="Override the docs output directory")
    args = parser.parse_args()
    build(args.root, args.docs_dir or args.root / "docs")


if __name__ == "__main__":
    main()
