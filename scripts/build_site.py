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


def section_links(edition, volume_id):
    items = ((f'entry-{entry["id"]}', entry) for entry in edition.in_volume(volume_id))
    return "<ul>" + "".join(
        f'<li>{link("#" + anchor, f'{entry["section"]} · {entry["title"]}', f' data-section="{anchor}"')}</li>'
        for anchor, entry in items
    ) + "</ul>"


def volume_label(edition, volume):
    return edition.ui["nav_home"] if volume["id"] == "vol-0" else (
        "附录" if edition.lang == "zh" and volume["id"] == "vol-6" else volume["number"]
    )


def page(edition, name, title, content, volume_id=None, *, has_pdf=True):
    lang, ui, esc = edition.lang, edition.ui, rc.esc
    current = f"{lang}/{name}.html"
    local = lambda target: rc.relative(current, target)
    pdf = local(f"pdf/{rc.pdf_filename(lang)}")
    repo = edition.book["repo_url"]
    pdf_nav = link(pdf, "PDF", f' title="{esc(ui["nav_pdf"])}"') if has_pdf else '<span aria-disabled="true">PDF</span>'
    languages = "".join(
        link(local(f"{target}/{name}.html"), label,
             f' lang="{language}" hreflang="{language}" data-lang="{target}"'
             + (' aria-current="page"' if target == lang else ""))
        for target, (language, label) in rc.LANGUAGES.items()
    )
    header = f"""
<a class="skip-link" href="#main-content">{esc(ui["skip"])}</a>
<div class="reading-progress-bar" aria-hidden="true"></div>
<header class="topbar">
  <div class="topbar-inner">
    <button class="mobile-toc-button" id="toc-trigger" type="button" aria-haspopup="dialog" aria-controls="mobile-drawer">{esc(ui["toc_mobile_btn"])}</button>
    {link("./index.html", "Time is Money", ' class="brand"')}
    <div class="topnav">
      <button class="pill" id="search-trigger" type="button" aria-haspopup="dialog" aria-controls="book-search"
        aria-keyshortcuts="Meta+K Control+K" aria-label="{esc(ui["search"])}" title="{esc(ui["search"])}">{esc(ui["search_shortcut"])}</button>
      {pdf_nav}
      {link(repo, "★ Star", f' class="pill nav-star" aria-label="{esc(ui["nav_star"])}" title="{esc(ui["nav_star"])}"')}
      <nav class="languages" aria-label="{esc(ui["language_label"])}">{languages}</nav>
      <button class="theme-toggle" id="theme-toggle" type="button" aria-label="{esc(ui["theme"])}" title="{esc(ui["theme"])}" aria-pressed="false">
        <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M20 15a8 8 0 0 1-11-11A8.5 8.5 0 1 0 20 15Z"/></svg>
      </button>
    </div>
  </div>
</header>"""
    volumes = []
    for volume in edition.volumes:
        identifier = volume["id"]
        selected = volume_id == identifier
        path = "./index.html" if identifier == "vol-0" else f"./{identifier}.html"
        item = link(path, volume_label(edition, volume), ' aria-current="page"' if selected else "")
        if selected:
            parts = "".join(f'<li>{link("#" + part["id"], part["title"])}</li>'
                            for part in edition.parts[identifier])
            item += f'<ul class="spine-parts">{parts}</ul>'
        volumes.append(f"<li>{item}</li>")
    spine = (f'<nav aria-label="{esc(ui["sidebar_title"])}"><ul>{"".join(volumes)}</ul>'
             f'{link("./archive.html", ui["nav_archive"], " class=archive-link")}</nav>')
    sidebar = f'<aside class="sidebar"><p class="rail-heading">{esc(ui["sidebar_title"])}</p>{spine}</aside>'
    sections = (f'<nav class="section-links" aria-label="{esc(ui["toc_title"])}">'
                f'<p class="rail-heading">{esc(ui["toc_title"])}</p>{section_links(edition, volume_id)}</nav>') if volume_id else ""
    toc = f'<aside class="toc">{sections}</aside>' if sections else ""
    overlays = f"""
<dialog class="mobile-drawer" id="mobile-drawer" aria-label="{esc(ui["sidebar_title"])}">
  <header><h2>{esc(ui["sidebar_title"])}</h2><form method="dialog"><button aria-label="{esc(ui["close"])}">×</button></form></header>
  {spine}{sections}
</dialog>
<dialog class="search-dialog" id="book-search" aria-label="{esc(ui["search"])}">
  <div class="search-field">
    <label class="sr-only" for="search-input">{esc(ui["search"])}</label>
    <input type="search" id="search-input" placeholder="{esc(ui["nav_search_placeholder"])}"
      autocomplete="off" aria-controls="search-results" autofocus>
    <form method="dialog"><button aria-label="{esc(ui["close"])}">×</button></form>
  </div>
  <div class="search-results" id="search-results" hidden></div>
</dialog>"""
    config = rc.json_text({
        "search": local(f"{lang}/search-index"),
        "archive": local("assets/archive-index"),
        **({"categoryMap": edition.category_map} if name == "archive" else {}),
        "fc2": rc.FC2,
        "ui": {key: ui[key] for key in ("no_matches", "load_error", "results", "badge_in_book", "meta_comments")},
    }).replace("<", "\\u003c")
    return rc.template(
        "page.html", language=edition.language, title=esc(title), assets=local("assets"),
        header=header, sidebar=sidebar, content=content, toc=toc, overlays=overlays,
        footer=f'<footer class="site-footer">{esc(ui["footer_attribution"])}</footer>', config=config,
    )


def pdf_exists(edition, docs_dir):
    return (docs_dir / "pdf" / rc.pdf_filename(edition.lang)).is_file()


def pdf_button(edition, docs_dir):
    ui, esc = edition.ui, rc.esc
    path = docs_dir / "pdf" / rc.pdf_filename(edition.lang)
    if not path.is_file():
        return f'<span class="btn-ghost" aria-disabled="true">{esc(ui["pdf_pending"])}</span>'
    data = path.read_bytes()
    metadata = [f"{len(data) / 1_000_000:.2f} MB"]
    if count := rc.pdf_page_count(data):
        metadata.insert(0, ui["pdf_pages"].format(count=count))
    return (f'<a class="btn-ghost" href="../pdf/{path.name}" target="_blank" rel="noopener">'
            f'{esc(ui["btn_preview_pdf"])} <small>{" · ".join(map(esc, metadata))}</small></a>')


def pager(edition, index):
    links = []
    for other, key, direction in ((index - 1, "btn_prev_chapter", "prev"), (index + 1, "btn_next_chapter", "next")):
        if not 0 <= other < len(edition.volumes):
            continue
        volume = edition.volumes[other]
        path = "index" if other == 0 else volume["id"]
        label = rc.esc(volume_label(edition, volume))
        arrow_label = f"← {label}" if direction == "prev" else f"{label} →"
        links.append(f'<a href="./{path}.html" rel="{direction}"><small>{rc.esc(edition.ui[key])}</small>{arrow_label}</a>')
    return f'<nav class="pager" aria-label="{rc.esc(edition.ui["volumes"])}">{"".join(links)}</nav>'


def home(edition, docs_dir, monthly, name="index"):
    ui, book, esc = edition.ui, edition.book, rc.esc
    volume = edition.volumes[0]
    body = f"""
<header class="book-cover" id="top">
  <p class="eyebrow">2012–2026 · {rc.AUTHOR}</p>
  <h1>{esc(book["title"])}</h1>
  <p class="subtitle">{esc(book["subtitle"])}</p>
  <p class="tagline">{esc(book["tagline"])}</p>
  <div class="cover-actions">
    {link("./vol-1.html", ui["btn_start_reading"], ' class="btn-primary"')}
    {pdf_button(edition, docs_dir)}
    {link(book["repo_url"], ui["btn_star_repo"], ' class="btn-ghost"')}
  </div>
</header>
<section class="callout prose" id="permission">
  <h2>{esc(ui["permission"])}</h2>{rc.permission(edition)}
</section>
{rc.prologue_content(edition, monthly, interactive=True)}
{rc.volume_intro(edition, volume)}
{rc.book_parts(edition, "vol-0")}
{rc.takeaway(edition)}
{pager(edition, 0)}"""
    return page(edition, name, book["title"], body, "vol-0", has_pdf=pdf_exists(edition, docs_dir))


def volume_outline(edition, volume_id):
    groups = []
    for part in edition.parts[volume_id]:
        entries = "".join(f'<li>{link(f'#entry-{entry["id"]}', entry["section"], f' title="{rc.esc(entry["title"])}"')}</li>'
                          for entry in part["chapters"])
        groups.append(f'<div>{link("#" + part["id"], part["title"])}<ul>{entries}</ul></div>')
    return (f'<nav class="volume-outline" aria-label="{rc.esc(edition.ui["chapter_list_heading"])}">'
            f'{"".join(groups)}</nav>')


def volume_page(edition, volume, index, annual, has_pdf):
    identifier, esc = volume["id"], rc.esc
    body = f"""
<header class="volume-header" id="top">
  <p class="eyebrow">{esc(volume["number"])} · {esc(volume["period"])}</p>
  <h1>{esc(volume["title"])}</h1>
</header>
{rc.volume_intro(edition, volume)}
{volume_outline(edition, identifier)}
{rc.ledger_section(edition, annual) if identifier == "vol-6" else ""}
{rc.book_parts(edition, identifier)}
{rc.takeaway(edition)}
{pager(edition, index)}"""
    return page(edition, identifier, volume["title"], body, identifier, has_pdf=has_pdf)


def redirect(edition, href, title):
    return rc.template("entry-redirect.html", language=edition.language, href=rc.esc(href),
                       location=rc.json_text(href), title=rc.esc(title))


def archive_page(edition, has_pdf):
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
    return page(edition, "archive", ui["archive_title"], body, has_pdf=has_pdf)


def search_rows(edition):
    for volume in edition.volumes:
        yield [f'{volume["id"]}.html#top', volume["title"], volume["intro_md"]]
    for entry in edition.chapters:
        yield [f'{entry["volume_id"]}.html#entry-{entry["id"]}', entry["title"],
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
    for name in ("styles.css", "book.css", "theme.js", "app.js"):
        shutil.copyfile(rc.SRC / name, assets / name)
    rc.write_text(docs_dir / ".nojekyll", "")
    shutil.copyfile(rc.SRC / "redirect.html", docs_dir / "index.html")

    manifest = rc.read_json(root / "data" / "book" / "manifest.json")
    structure = rc.read_json(root / "data" / "book" / "structure.json")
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
        edition = rc.Edition(root, lang, manifest, structure)
        destination = docs_dir / lang
        rc.write_text(destination / "index.html", home(edition, docs_dir, monthly))
        has_pdf = pdf_exists(edition, docs_dir)
        rc.write_text(destination / "archive.html", archive_page(edition, has_pdf))
        rc.write_text(destination / "vol-0.html", home(edition, docs_dir, monthly, "vol-0"))
        for index, volume in enumerate(edition.volumes[1:], 1):
            rc.write_text(destination / f'{volume["id"]}.html', volume_page(edition, volume, index, annual, has_pdf))
        for entry in edition.chapters:
            name = f'entry-{entry["id"]}'
            href = f'./{entry["volume_id"]}.html#{name}'
            rc.write_text(destination / f"{name}.html", redirect(edition, href, entry["title"]))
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
