"""Shared, offline content rendering for the web reader and print edition."""

import html
import json
import math
import posixpath
import re
import sys
import unicodedata
from pathlib import Path
from string import Template
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
LANGUAGES = {"zh": ("zh-Hans", "中"), "ja": ("ja", "日"), "en": ("en", "EN")}
AUTHOR = "金村圭介（キム）"
FC2 = "https://kimyonggyu.blog.fc2.com/"
READER_QA = r"(?m)^### (?:作者评论区答疑|著者コメント返信|Author['’]s Comment Replies)[ \t]*$"


def strip_reader_qa(text):
    qa = re.search(READER_QA, text)
    return (text[:qa.start()] if qa else text).rstrip()

UI_FIELDS = (
    "language_label", "theme", "search", "no_matches", "load_error", "pdf_pending",
    "pdf_pages", "prologue", "volumes", "chapters", "missing", "permission",
    "compiler", "years", "categories", "keyword", "pagination", "results",
    "chart_hint", "chart_coverage", "chart_unit", "milestones", "chart_browse",
    "ledger_note", "skip", "ytd_income", "ytd_expense", "yoy", "unknown", "close"
)
EXTRA_UI = {
    "zh": (
        "语言", "切换主题", "书内搜索", "没有找到匹配的条目。", "索引加载失败，请刷新后重试。",
        "PDF 尚未生成", "{count} 页", "导读", "全书七卷", "章节", "当前语言的正文尚未收录，可阅读 FC2 原帖。",
        "版权与作者授权", "编译", "年份", "分类", "关键词", "分页",
        "共 {count} 篇 · 第 {page} / {pages} 页",
        "将鼠标移到数据点上，或用键盘聚焦数据点查看详情。点击可打开原帖。",
        "曲线覆盖本地账本已收录的月份，缺失月份留空。早期里程碑来自导读。",
        "万日元", "财富里程碑", "按月查看",
        "金额以万日元计。破折号表示账本暂无数据。部分年份只收录了原帖链接。",
        "跳到正文", "年内收入", "年内支出", "资产同比", "日期未详", "关闭",
    ),
    "ja": (
        "言語", "配色を切り替え", "書籍内検索", "一致する記事がありません。", "索引を読み込めませんでした。再読み込みしてください。",
        "PDF は準備中です", "{count} ページ", "序文", "全7巻", "収録記事", "この言語の本文は準備中です。FC2 の元記事をご覧いただけます。",
        "著作権と著者の許諾", "編集", "年", "カテゴリー", "キーワード", "ページ選択",
        "{count} 件 · {page} / {pages} ページ",
        "点にマウスを合わせるかフォーカスすると詳細が表示されます。クリックすると元記事を開きます。",
        "グラフは台帳に収録された月のデータを表示します。初期の節目は序文に基づきます。",
        "万円", "資産形成の節目", "月別データ",
        "金額は万円。ダッシュは台帳にデータがない項目です。元記事へのリンクのみ掲載した年もあります。",
        "本文へ移動", "年初来収入", "年初来支出", "資産前年比", "日付不明", "閉じる",
    ),
    "en": (
        "Language", "Toggle color theme", "Search the book", "No matching entries.", "The index could not load. Reload to try again.",
        "PDF coming soon", "{count} pages", "Prologue", "The Seven Volumes", "Chapters",
        "This chapter is pending in the selected language. The FC2 original is available.",
        "Copyright and Author Permission", "Compiled by", "Year", "Category", "Keyword", "Pagination",
        "{count} posts · Page {page} of {pages}",
        "Hover over or focus a point for details. Select it to open the original post.",
        "The lines cover months available in the local ledger. Early milestones come from the prologue.",
        "10,000 JPY", "Wealth Milestones", "Browse by month",
        "Amounts are in 10,000 JPY. A dash indicates missing ledger data. Some years have a source link only.",
        "Skip to content", "YTD income", "YTD expenses", "YoY change", "Date unknown", "Close",
    ),
}


def chromium_args():
    # The macOS workspace sandbox blocks Chromium's multiprocess Mach rendezvous.
    return ["--single-process", "--disable-gpu"] if sys.platform == "darwin" else []


def esc(value):
    return html.escape(str(value), quote=True)


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if default is None:
            raise
        return default


def json_text(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def write_text(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def template(name, **values):
    return Template((SRC / name).read_text(encoding="utf-8")).substitute(values)


def relative(from_page, target):
    link = posixpath.relpath(target, posixpath.dirname(from_page) or ".")
    return link if link.startswith("../") else "./" + link


def post_url(entry_id):
    return f"{FC2}blog-entry-{int(entry_id)}.html"


def canonical_date(value):
    return (value or "")[:10].replace("/", "-")


def pdf_filename(lang):
    return f"time-is-money-{lang}.pdf"


def pdf_page_count(data):
    # Chromium emits one uncompressed /Page object per page.
    return len(re.findall(rb"/Type\s*/Page\b", data))


def safe_href(value, base=""):
    if base:
        value = urljoin(base, value)
    try:
        parts = urlsplit(value)
    except ValueError:
        return ""
    if parts.scheme in ("http", "https", "mailto"):
        return value
    if not parts.scheme and not value.startswith(("/", "\\")):
        return value
    return ""


INLINE = re.compile(
    r"`([^`]+)`|(!?)\[([^\]]+)\]\(((?:[^()\s]|\([^()]*\))+)\)"
    r"|\*\*(.+?)\*\*|__(.+?)__|\*([^*]+)\*|(?<!\w)_([^_]+)_(?!\w)|(<br[ \t]*/?>)"
)
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
LIST = re.compile(r"^\s*([-+*]|\d+[.)])\s+(\S.*)$")
SUBHEAD = re.compile(r"\*\*((?:(?!\*\*).){1,40})\*\*")


def inline(text, base):
    parts = []
    start = 0
    for match in INLINE.finditer(text):
        parts.append(esc(text[start:match.start()]))
        code, _, label, url, bold, alt_bold, italic, alt_italic, line_break = match.groups()
        if code is not None:
            parts.append(f"<code>{esc(code)}</code>")
        elif line_break:
            parts.append("<br>")
        elif label is not None:
            href = safe_href(url, base)
            display = inline(label, base)
            # Source images remain links so rendering stays offline.
            parts.append(f'<a href="{esc(href)}">{display}</a>' if href else display)
        else:
            tag = "strong" if bold or alt_bold else "em"
            parts.append(f"<{tag}>{inline(bold or alt_bold or italic or alt_italic, base)}</{tag}>")
        start = match.end()
    return "".join(parts) + esc(text[start:])


def markdown(text, prefix, base="", min_level=2):
    """Render the book's Markdown subset and collect heading links."""
    headings = []
    used = set()

    def cells(line):
        return [cell.strip().replace(r"\|", "|") for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]

    def table_start(lines, i):
        return "|" in lines[i] and i + 1 < len(lines) and all(
            re.fullmatch(r":?-{3,}:?", cell) for cell in cells(lines[i + 1])
        )

    def is_block(lines, i):
        line = lines[i].strip()
        return (
            not line or HEADING.match(line) or LIST.match(line)
            or line.startswith((">", "```", "~~~"))
            or re.fullmatch(r"[-*_]{3,}", line) or table_start(lines, i)
        )

    def blocks(lines):
        result = []
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            i += 1
            if not line:
                continue
            if heading := HEADING.match(line):
                marks, label = heading.groups()
                title = re.sub(r"[*_`]", "", label)
                slug = re.sub(r"[^\w-]+", "-", unicodedata.normalize("NFKC", title).lower()).strip("-") or "section"
                anchor = f"{prefix}-{slug}"
                suffix = 2
                while anchor in used:
                    anchor = f"{prefix}-{slug}-{suffix}"
                    suffix += 1
                used.add(anchor)
                level = max(min_level, len(marks))
                headings.append((anchor, title))
                result.append(f'<h{level} id="{esc(anchor)}">{inline(label, base)}</h{level}>')
            elif line.startswith(("```", "~~~")):
                code = []
                while i < len(lines) and not lines[i].lstrip().startswith(line[:3]):
                    code.append(lines[i])
                    i += 1
                i += 1
                result.append(f"<pre><code>{esc(chr(10).join(code))}</code></pre>")
            elif re.fullmatch(r"[-*_]{3,}", line):
                result.append("<hr>")
            elif line.startswith(">"):
                quote = [line[1:].lstrip()]
                while i < len(lines) and lines[i].lstrip().startswith(">"):
                    quote.append(lines[i].lstrip()[1:].lstrip())
                    i += 1
                result.append(f"<blockquote>{blocks(quote)}</blockquote>")
            elif match := LIST.match(line):
                ordered = match[1][0].isdigit()
                tag = "ol" if ordered else "ul"
                start = f' start="{match[1][:-1]}"' if ordered and match[1][:-1] != "1" else ""
                items = []
                while match and match[1][0].isdigit() == ordered:
                    items.append(f"<li>{inline(match[2], base)}</li>")
                    if i == len(lines) or not (match := LIST.match(lines[i])) or match[1][0].isdigit() != ordered:
                        break
                    i += 1
                result.append(f"<{tag}{start}>{''.join(items)}</{tag}>")
            elif table_start(lines, i - 1):
                headers = cells(line)
                i += 1
                rows = []
                while i < len(lines) and "|" in lines[i] and lines[i].strip():
                    row = (cells(lines[i]) + [""] * len(headers))[:len(headers)]
                    rows.append([inline(cell, base) for cell in row])
                    i += 1
                result.append(render_table([inline(cell, base) for cell in headers], rows))
            else:
                paragraph = [line]
                while i < len(lines) and not is_block(lines, i):
                    paragraph.append(lines[i].strip())
                    i += 1
                text = " ".join(paragraph)
                if (subhead := SUBHEAD.fullmatch(text)) and subhead[1].strip():
                    result.append(f'<p class="subhead"><strong>{inline(subhead[1], base)}</strong></p>')
                else:
                    result.append(f"<p>{inline(text, base)}</p>")
        return "\n".join(result)

    return blocks(text.splitlines()), headings


def render_table(headers, rows, css_class=""):
    head = "".join(f'<th scope="col">{header}</th>' for header in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    table_class = ' class="financial"' if css_class else ""
    return f'<div class="table-scroll {css_class}"><table{table_class}><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


class Edition:
    def __init__(self, root, lang, manifest, structure):
        editorial = read_json(root / "content" / "editorial" / f"{lang}.json")
        self.lang = lang
        self.language = LANGUAGES[lang][0]
        self.book = editorial["book"]
        self.ui = editorial["ui"] | dict(zip(UI_FIELDS, EXTRA_UI[lang], strict=True))
        self.prologue = editorial["prologue_md"]
        self.volumes = editorial["volumes"]
        self.category_map = {} if lang == "ja" else editorial.get("category_map", {})
        entries = {}
        missing = 0
        for source in manifest:
            entry = read_json(root / "content" / lang / "entries" / f"{source['id']}.json", {})
            body = strip_reader_qa(entry.get("body_md") or "")
            category = entry.get("category") or source["category"]
            missing += not bool(body.strip())
            entries[source["id"]] = source | {
                "title": entry.get("title") or source["title"],
                "summary": entry.get("summary") or "",
                "category": self.category_map.get(category, category),
                "date": canonical_date(entry.get("date") or source["date"]),
                "url": safe_href(source.get("url") or post_url(source["id"]), FC2),
                "body_md": body,
            }
        self.parts = {}
        self.chapters = []
        used = set()
        for volume in self.volumes:
            identifier = volume["id"]
            parts = self.parts[identifier] = []
            position = 0
            for raw_part in structure[identifier]["parts"]:
                chapters = []
                for entry_id in raw_part["entry_ids"]:
                    entry = entries[entry_id]
                    if entry_id in used or entry["volume_id"] != identifier:
                        raise ValueError(f"Misplaced or duplicate entry {entry_id} in {identifier}")
                    used.add(entry_id)
                    position += 1
                    chapters.append(entry | {"section": f'§ {identifier.split("-")[-1]}.{position}'})
                parts.append({
                    "id": raw_part["id"], "title": raw_part["title"][lang],
                    "bridge_md": raw_part["bridge_md"][lang], "chapters": chapters,
                })
                self.chapters.extend(chapters)
        if used != entries.keys():
            raise ValueError(f"Book structure omits entries: {sorted(entries.keys() - used)}")
        print(f"{lang}: {missing}/{len(manifest)} chapters missing text")

    def in_volume(self, volume_id):
        return [entry for entry in self.chapters if entry["volume_id"] == volume_id]


def takeaway(edition, css_class="takeaway"):
    ui = edition.ui
    return (f'<aside class="{css_class}"><h3>{esc(ui["star_card_title"])}</h3>'
            f'<p>{esc(ui["star_card_body"])}</p>'
            f'<a href="{esc(edition.book["repo_url"])}">{esc(ui["star_card_cta"])}</a></aside>')


def prologue_content(edition, monthly, interactive=False):
    base, ui = edition.book["source_blog_url"], edition.ui
    summary, preface = re.split(r"(?m)^---[ \t]*$", edition.prologue, maxsplit=1)
    summary, _ = markdown(summary, "summary", base, min_level=3)
    preface, _ = markdown(preface, "preface", base, min_level=3)
    chart, milestones = wealth_chart(edition, monthly, interactive=interactive)
    return (f'<section class="exec-summary prose" id="summary">{summary}</section>'
            f'<section class="editorial-preface prose" id="preface">{preface}</section>'
            f'<section class="wealth-panorama" id="wealth"><h2>{esc(ui["chart_title"])}</h2>'
            f'{chart}{milestones}</section>')


def volume_intro(edition, volume):
    intro, _ = markdown(volume["intro_md"], f'{volume["id"]}-intro', edition.book["source_blog_url"], min_level=3)
    return f'<div class="lead prose">{intro}</div>'


def book_section(edition, entry):
    anchor = f'entry-{entry["id"]}'
    raw = strip_reader_qa(entry["body_md"])
    body, _ = markdown(raw, anchor, entry["url"], min_level=4)
    if not body:
        body = f'<p class="missing-notice">{esc(edition.ui["missing"])}</p>'
    date = esc(entry["date"])
    return f"""
<article class="book-section" id="{anchor}">
  <header>
    <p class="eyebrow"><span class="section-number">{esc(entry["section"])}</span> · <time datetime="{date}">{date}</time> · {esc(entry["category"])}</p>
    <h3>{esc(entry["title"])}</h3>
    <a class="original-post" href="{esc(entry["url"])}">{esc(edition.ui["btn_original_post"])}</a>
  </header>
  <div class="prose">{body}</div>
</article>"""


def book_parts(edition, volume_id):
    parts = []
    for part in edition.parts[volume_id]:
        anchor = esc(part["id"])
        bridge, _ = markdown(part["bridge_md"], anchor, edition.book["source_blog_url"], min_level=4)
        chapters = "".join(book_section(edition, entry) for entry in part["chapters"])
        parts.append(f'<section class="thematic-part" id="{anchor}"><h2>{esc(part["title"])}</h2>'
                     f'<div class="part-bridge prose">{bridge}</div>{chapters}</section>')
    return "".join(parts)


def ledger_section(edition, annual):
    return (f'<section class="annual-ledger" id="annual"><h2>{esc(edition.ui["ledger_title"])}</h2>'
            f'{annual_table(edition, annual)}</section>')


def permission(edition):
    book = edition.book
    return (
        f'<blockquote class="permission"><p>{esc(book["permission_quote"])}</p>'
        f'<cite>{AUTHOR}</cite></blockquote><p>{esc(book["permission_notice"])}</p>'
        f'<p><a href="{esc(safe_href(book["source_blog_url"], FC2))}">{esc(book["source_blog_name"])}</a>'
        f' · <a href="{esc(safe_href(book["repo_url"]))}">GitHub</a>'
        f' · {esc(edition.ui["compiler"])} {esc(book["compiler_name"])}</p>'
    )


def ledger_data(root, raw_index):
    monthly = read_json(root / "data" / "ledger" / "monthly_ledger.json", [])
    annual = read_json(root / "data" / "ledger" / "annual_summary.json", [])
    archive_by_title = {
        unicodedata.normalize("NFKC", post["title"]): post for post in raw_index
    }
    annual_by_year = {int(row["year"]): row for row in annual}
    snapshots = []
    for year in range(2012, 2027):
        row = annual_by_year.get(year, {"year": year})
        if not row.get("source_url"):
            original = archive_by_title.get(f"資産状況({year}年12月)")
            if original:
                row = row | {"source_url": post_url(original["id"])}
        snapshots.append(row)
    return sorted(monthly, key=lambda row: row["year_month"]), snapshots


def number(value):
    return "—" if value is None else f"{value:,}"


def annual_table(edition, annual):
    ui = edition.ui
    columns = ("col_year", "col_month", "col_total", "col_after_tax", "col_return",
               "ytd_income", "ytd_expense", "yoy", "col_source")
    rows = []
    for row in annual:
        percent = lambda key: number(row[key]) + "%" if row.get(key) is not None else "—"
        url = safe_href(row["source_url"], FC2) if row.get("source_url") else ""
        rows.append([
            str(row["year"]), esc(row.get("year_month") or "—"), number(row.get("total_assets_man")),
            number(row.get("after_tax_assets_man")), percent("cumulative_return_pct"),
            number(row.get("ytd_income_man")), number(row.get("ytd_expense_man")), percent("yoy_change_pct"),
            f'<a href="{esc(url)}" aria-label="FC2 {row["year"]}">FC2</a>' if url else "—",
        ])
    return render_table([esc(ui[key]) for key in columns], rows, "ledger-table") + f'<p class="note">{esc(ui["ledger_note"])}</p>'


def month_offset(value):
    year, month = map(int, value.split("-"))
    return (year - 2012) * 12 + month - 1


def wealth_chart(edition, monthly, interactive=False):
    ui = edition.ui
    total, net = "total_assets_man", "after_tax_assets_man"
    series = [row for row in monthly if row.get(total) is not None or row.get(net) is not None]
    milestones = [
        ("chart_milestone_y8", 3569, next((r["year_month"] for r in series if r.get(total) == 3569), None),
         -10, -12, "end"),
        ("chart_milestone_retire", 4189, "2018-03", 0, -16, "middle"),
        ("chart_milestone_latest", 8567, "2026-11", -12, 20, "end"),
    ]
    left, right, top, bottom = 62, 714, 28, 258
    maximum = max([8567] + [row[key] for row in series for key in (total, net) if row.get(key) is not None])
    step = max(2000, math.ceil(maximum / 8000) * 1000)
    ceiling = math.ceil(maximum / step) * step

    def x(month):
        return left + (right - left) * month_offset(month) / 179

    def y(value):
        return bottom - (bottom - top) * value / ceiling

    def series_paths(key):
        segments = []
        previous = None
        for row in series:
            value, month = row.get(key), row["year_month"]
            offset = month_offset(month)
            if value is None:
                previous = None
                continue
            if previous != offset - 1:
                segments.append([])
            segments[-1].append((x(month), y(value)))
            previous = offset
        result = []
        for points in segments:
            path = "M" + " L".join(f"{cx:.2f} {cy:.2f}" for cx, cy in points)
            if key == total and len(points) > 1:
                area = f'{path} L{points[-1][0]:.2f} {bottom} L{points[0][0]:.2f} {bottom} Z'
                result.append(f'<path class="chart-area" d="{area}"/>')
            css_class = "chart-total" if key == total else "chart-net"
            if len(points) == 1:
                cx, cy = points[0]
                result.append(f'<circle class="{css_class}" cx="{cx:.2f}" cy="{cy:.2f}" r="2"/>')
            else:
                result.append(f'<path class="{css_class}" d="{path}"/>')
        return "".join(result)

    grid = []
    for value in range(0, ceiling + 1, step):
        cy = y(value)
        grid.append(f'<path class="chart-grid" d="M{left} {cy:.2f}H{right}"/>'
                    f'<text x="{left-8}" y="{cy+4:.2f}" text-anchor="end">{number(value)}</text>')
    for year in (2012, 2015, 2018, 2021, 2024, 2026):
        grid.append(f'<text x="{x(f"{year}-01"):.2f}" y="283" text-anchor="middle">{year}</text>')

    dots = []
    for _, value, month, dx, dy, anchor in milestones:
        if month:
            cx, cy = x(month), y(value)
            dots.append(f'<circle class="chart-milestone" cx="{cx:.2f}" cy="{cy:.2f}" r="4"/>'
                        f'<text class="chart-milestone-label" x="{cx + dx:.2f}" y="{cy + dy:.2f}" '
                        f'text-anchor="{anchor}">{number(value)}</text>')
        else:
            dots.append(f'<text class="chart-milestone-label" x="{left + 12}" y="{top + 20}">'
                        f'{number(value)} · {esc(ui["unknown"])}</text>')

    points, mobile_points = [], []
    if interactive:
        for row in series:
            month = row["year_month"]
            value = row.get(total) if row.get(total) is not None else row[net]
            label = f'{month} · {ui["chart_legend_total"]} {number(row.get(total))} · {ui["chart_legend_after_tax"]} {number(row.get(net))}'
            if row.get("cumulative_return_pct") is not None:
                label += f' · {ui["chart_legend_return"]} {number(row["cumulative_return_pct"])}%'
            url = safe_href(row["asset_url"], FC2) if row.get("asset_url") else ""
            point = (f'<circle class="chart-hit" cx="{x(month):.2f}" cy="{y(value):.2f}" r="8">'
                     f'<title>{esc(label)}</title></circle>')
            if url:
                points.append(f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer" '
                              f'class="chart-point" aria-label="{esc(label)}">{point}</a>')
                mobile_points.append(f'<li><a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(label)}</a></li>')
            else:
                points.append(point)

    mode = 'role="group"' if interactive else 'role="img"'
    svg = (f'<svg class="wealth-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 740 295" '
           f'{mode} aria-label="{esc(ui["chart_title"])}">'
           f'<text x="{left}" y="17">{esc(ui["chart_unit"])}</text>{"".join(grid)}'
           f'{series_paths(total)}{series_paths(net)}{"".join(dots)}{"".join(points)}</svg>')
    legend = (f'<div class="chart-legend"><span>{esc(ui["chart_legend_total"])}</span>'
              f'<span>{esc(ui["chart_legend_after_tax"])}</span></div>')
    hint = f'<p class="note">{esc(ui["chart_hint"])}</p>' if interactive else ""
    browse = (f'<details class="chart-browse"><summary>{esc(ui["chart_browse"])}</summary>'
              f'<ul>{"".join(mobile_points)}</ul></details>') if mobile_points else ""
    figure = (
        f'<figure id="wealth-chart">{legend}{svg}'
        f'<figcaption>{esc(ui["chart_coverage"])}{hint}</figcaption></figure>{browse}'
    )
    labels = [(esc(ui[key]), esc(month or ui["unknown"]), number(value)) for key, value, month, *_ in milestones]
    return figure, render_table([esc(ui["milestones"]), esc(ui["col_month"]), esc(ui["col_total"])], labels, "milestones-table")
