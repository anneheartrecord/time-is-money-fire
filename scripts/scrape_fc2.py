"""Download the FC2 archive and convert posts to Markdown."""

import argparse
import asyncio
import json
import math
import os
import re
import ssl
import sys
import tempfile
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

import httpx


ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
MANIFEST_PATH = ROOT / "data" / "book" / "manifest.json"
BASE_URL = "https://kimyonggyu.blog.fc2.com/"
BLOG_HOST = urlsplit(BASE_URL).netloc
ARCHIVE_URL = urljoin(BASE_URL, "archives.html")
HEADERS = {
    "Accept-Encoding": "gzip, deflate",
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
}
ANCHOR_IDS = (1223, 4120, 5949, 5943)
LEDGER_CATEGORIES = {"資産状況", "収支", "給与"}
LEDGER_YEARS = range(2012, 2027)
YEAR_END = re.compile(r"年末|年次|年収|決算|年間(?:収支|給与)")
REPORT_MONTH = re.compile(r"(?<!\d)(?:(\d{4})年\s*)?(\d{1,2})月")
NUMERIC_REPORT_MONTH = re.compile(r"(?<!\d)\d{4}[/.-]\s*\d{1,2}(?!\d)")
CORE_CATEGORIES = {
    "早期セミリタイア", "お金についての考え方", "資産管理", "投資", "節約", "目標",
    "仕事", "副業", "Q＆A", "読書感想文", "社労士", "個別株",
}
VOID_TAGS = set("area base br col embed hr img input link meta param source track wbr".split())
HIDDEN_TAGS = {"script", "style", "ins", "template"}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


@dataclass
class Element:
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)
    parent: "Element | None" = field(default=None, repr=False)

    @property
    def classes(self):
        return set((self.attrs.get("class") or "").split())

    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child, Element):
                yield from child.walk()

    def find(self, predicate):
        return next((node for node in self.walk() if predicate(node)), None)

    def text(self):
        if self.tag in HIDDEN_TAGS:
            return ""
        if self.tag == "br":
            return " "
        return "".join(child if isinstance(child, str) else child.text() for child in self.children)


class DocumentParser(HTMLParser):
    """Build the small tree needed by the archive and post selectors."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Element("")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        # These tags can close implicitly in HTML, including early archive pages.
        if tag in {"li", "p", "tr", "td", "th"}:
            close_tags = {"td", "th"} if tag in {"td", "th"} else {tag}
            if self.stack[-1].tag in close_tags:
                self.stack.pop()
        self.add_element(tag, attrs, push=tag not in VOID_TAGS)

    def handle_startendtag(self, tag, attrs):
        self.add_element(tag, attrs, push=False)

    def add_element(self, tag, attrs, *, push):
        parent = self.stack[-1]
        node = Element(tag, dict(attrs), parent=parent)
        parent.children.append(node)
        if push:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def parse_html(source):
    parser = DocumentParser()
    parser.feed(source)
    parser.close()
    return parser.root


def clean_text(node):
    return " ".join(node.text().split()) if node is not None else ""


def https_url(href, base=BASE_URL):
    url = urljoin(base, href)
    return "https://" + url[7:] if url.startswith("http://") else url


def year_month(date):
    match = re.search(r"(?<!\d)(\d{4})[年/.-]\s*(\d{1,2})(?!\d)", date)
    if match and 1 <= int(match[2]) <= 12:
        return f"{int(match[1]):04d}-{int(match[2]):02d}"
    return None


def report_month(post, *, include_year_end=False):
    posted = year_month(unicodedata.normalize("NFKC", post.get("year_month") or post.get("date") or ""))
    title = unicodedata.normalize("NFKC", post.get("title") or "")
    matches = [match for match in REPORT_MONTH.finditer(title) if 1 <= int(match[2]) <= 12]
    explicit = next((match for match in matches if match[1]), None)
    if explicit:
        return f"{int(explicit[1]):04d}-{int(explicit[2]):02d}"
    numeric = NUMERIC_REPORT_MONTH.search(title)
    if numeric and (month := year_month(numeric[0])):
        return month
    annual = include_year_end and YEAR_END.search(title)
    if annual and (year := re.search(r"(\d{4})年", title)):
        return f"{int(year[1]):04d}-12"
    if posted and (matches or annual):
        year, posting_month = map(int, posted.split("-"))
        month = int(matches[0][2]) if matches else 12
        if posting_month == 1 and month == 12:
            year -= 1
        return f"{year:04d}-{month:02d}"
    return posted


def parse_comment_count(node):
    count = re.search(r"\d[\d,]*", clean_text(node))
    return int(count[0].replace(",", "")) if count else None


def parse_archive(source, page_number):
    root = parse_html(source)
    entries = []
    entry = None
    next_url = None
    for node in root.walk():
        if node.tag == "h3" and "list-title" in node.classes:
            entry = None
            match = re.match(r"(\d+)\s*[:：]", clean_text(node))
            link = node.find(lambda item: item.tag == "a" and item.attrs.get("href"))
            if match and link is not None:
                entry = {
                    "id": int(match[1]), "url": https_url(link.attrs["href"]),
                    "title": clean_text(link), "excerpt": "", "comment_count": 0,
                    "date": "", "category": "",
                }
                entries.append(entry)
                wrapper = node.parent
                while wrapper is not None and "list-entry" not in wrapper.classes:
                    wrapper = wrapper.parent
                if wrapper is not None:
                    entry["excerpt"] = clean_text(wrapper.find(lambda item: item.tag == "p"))
        if "next-a" in node.classes:
            link = node.find(lambda item: item.tag == "a" and item.attrs.get("href"))
            if link is not None:
                url = https_url(link.attrs["href"], ARCHIVE_URL)
                parts = urlsplit(url)
                if (
                    parts.netloc == BLOG_HOST
                    and parts.path == "/archives.html"
                    and parse_qs(parts.query).get("p") == [str(page_number + 1)]
                ):
                    next_url = url
        if entry is None:
            continue
        if "list-entry" in node.classes and not node.find(
            lambda item: item.tag == "h3" and "list-title" in item.classes
        ):
            entry["excerpt"] = clean_text(node.find(lambda item: item.tag == "p"))
        if "number-of-cmtb" in node.classes:
            count = parse_comment_count(node)
            if count is not None:
                entry["comment_count"] = count
        if "list-entry-date" in node.classes:
            entry["date"] = clean_text(node)
        if "list-entry-category" in node.classes:
            entry["category"] = clean_text(node.find(lambda item: item.tag == "a") or node)
    return entries, next_url


def blog_links(root):
    for node in root.walk():
        if node.tag == "a" and node.attrs.get("href"):
            url = https_url(node.attrs["href"])
            parts = urlsplit(url)
            if parts.scheme == "https" and parts.netloc == BLOG_HOST:
                yield node, url, parts.path


def parse_monthly_archive(source, month):
    root = parse_html(source)
    page_pattern = re.compile(rf"/blog-date-{month}-\d+\.html")
    page_paths = {
        path for _, _, path in blog_links(root) if page_pattern.fullmatch(path)
    }
    grid = root.find(lambda node: node.tag == "div" and node.attrs.get("id") == "grid-container")
    if grid is None:
        return [], page_paths

    entries = []
    for card in grid.walk():
        if card.tag != "section" or "grid-item" not in card.classes:
            continue
        heading = card.find(lambda node: node.tag == "h2" and "grid-title" in node.classes)
        if heading is None:
            continue
        for link, url, path in blog_links(heading):
            post = re.fullmatch(r"/blog-entry-(\d+)\.html", path)
            if post:
                break
        else:
            continue

        time = card.find(lambda node: node.tag == "time" and "grid-datetime" in node.classes)
        category = next(
            (node for node, _, path in blog_links(card)
             if re.fullmatch(r"/blog-category-\d+\.html", path)),
            None,
        )
        excerpt = card.find(lambda node: node.tag == "p")
        comments = card.find(lambda node: "number-of-cmtb" in node.classes) or card.find(
            lambda node: node.tag == "a" and (node.attrs.get("href") or "").endswith("#comment-top")
        )
        entries.append({
            "id": int(post[1]), "url": url, "title": clean_text(link),
            "date": (time.attrs.get("datetime") or "") if time is not None else "",
            "category": clean_text(category), "excerpt": clean_text(excerpt),
            "comment_count": parse_comment_count(comments) or 0,
        })
    return entries, page_paths


def is_footer(node):
    return (
        (node.tag == "div" and "fc2_footer" in node.classes)
        or (node.tag == "dl" and "relate_dl" in node.classes)
        or (node.tag == "div" and (node.attrs.get("id") or "").startswith("fc2button-clap"))
    )


def trim_footer(node):
    """Cut the body at the first footer marker, including one nested in a wrapper."""
    for index, child in enumerate(node.children):
        if not isinstance(child, Element) or child.tag in HIDDEN_TAGS:
            continue
        if is_footer(child):
            del node.children[index:]
            return True
        if trim_footer(child):
            del node.children[index + 1:]
            return True
    return False


def clean_markdown(markdown):
    markdown = re.sub(r"[ \t]+(?=\n)", "", markdown)
    markdown = re.sub(r"\n[ \t]+\n", "\n\n", markdown)
    return re.sub(r"\n{4,}", "\n\n\n", markdown).strip()


def markdown_table(node, base_url):
    rows = []

    def collect(element):
        for child in element.children:
            if not isinstance(child, Element):
                continue
            if child.tag in {"thead", "tbody", "tfoot"}:
                collect(child)
            elif child.tag == "tr":
                cells = [
                    re.sub(r"\s*\n\s*", "<br>", render(cell, base_url).strip()).replace("|", r"\|")
                    for cell in child.children
                    if isinstance(cell, Element) and cell.tag in {"td", "th"}
                ]
                if cells:
                    rows.append(cells)

    collect(node)
    if not rows:
        return ""
    width = max(map(len, rows))
    rows.insert(1, ["---"] * width)
    lines = ["| " + " | ".join(row + [""] * (width - len(row))) + " |" for row in rows]
    return "\n\n" + "\n".join(lines) + "\n\n"


def render(node, base_url):
    if isinstance(node, str):
        return re.sub(r"\s+", " ", node)
    tag = node.tag
    if tag in HIDDEN_TAGS:
        return ""
    if tag in {"br", "wbr"}:
        return "\n" if tag == "br" else ""
    if tag == "table":
        return markdown_table(node, base_url)
    if tag == "pre":
        return f"\n\n```\n{node.text().strip()}\n```\n\n"
    content = "".join(render(child, base_url) for child in node.children)
    stripped = content.strip()
    if tag in {"strong", "b", "a"} and stripped:
        if tag == "a":
            href = node.attrs.get("href") or ""
            if not href or urlsplit(href).scheme.lower() not in {"", "http", "https", "mailto"}:
                return content
            href = https_url(href, base_url).replace(" ", "%20").replace("(", "%28").replace(")", "%29")
            marked = f"[{stripped}]({href})"
        else:
            marked = f"**{stripped}**"
        return content.replace(stripped, marked, 1)
    if tag in HEADINGS and stripped:
        return "\n\n" + "#" * int(tag[1]) + " " + stripped + "\n\n"
    if tag in {"p", "div", "section", "ul", "ol"} and stripped:
        return f"\n\n{stripped}\n\n"
    if tag == "li" and stripped:
        lines = clean_markdown(content).splitlines()
        return "\n- " + "\n  ".join(lines) + "\n"
    if tag == "blockquote" and stripped:
        return "\n\n" + "\n".join(f"> {line}" for line in clean_markdown(content).splitlines()) + "\n\n"
    if tag == "hr":
        return "\n\n---\n\n"
    return content if stripped else (" " if content and tag not in {"p", "div"} else "")


def html_to_markdown(source, base_url=BASE_URL):
    root = parse_html(source)
    trim_footer(root)
    return clean_markdown(render(root, base_url))


COMMENT_FIELDS = {
    "author": {"author", "name", "poster", "user"},
    "title": {"title", "subject", "ttl"},
    "body": {"body", "text", "content", "contents", "message", "description", "entry"},
    "date": {"date", "datetime", "time"},
}


def comment_field(node, key):
    names = {name.replace("_", "-").lower() for name in node.classes}
    identifier = node.attrs.get("id")
    if identifier:
        names.add(identifier.replace("_", "-").lower())
    aliases = COMMENT_FIELDS[key]
    return any(
        name in aliases or (
            name.startswith(("comment-", "cmt-"))
            and name.split("-", 1)[1] in aliases
        )
        for name in names
    )


def parse_comments(root, base_url):
    article = root.find(lambda node: node.tag == "article" and node.attrs.get("id") == "comment-top")
    if article is None:
        return []
    candidates = [node for node in article.walk() if comment_field(node, "body")]
    candidate_ids = {id(node) for node in candidates}
    bodies = [
        node for node in candidates
        if not any(id(child) in candidate_ids for child in node.walk() if child is not node)
    ]
    body_ids = {id(node) for node in bodies}
    comments = []
    for body in bodies:
        wrapper = body.parent
        selected = {}
        while wrapper is not None:
            if sum(id(node) in body_ids for node in wrapper.walk()) > 1:
                break
            for key in ("author", "title", "date"):
                if key not in selected:
                    field_node = wrapper.find(
                        lambda node: comment_field(node, key) or (
                            key == "date" and node.tag == "time"
                        )
                    )
                    if field_node is not None:
                        selected[key] = field_node
            if wrapper is article or len(selected) == 3:
                break
            wrapper = wrapper.parent
        markdown = clean_markdown(render(body, base_url))
        if markdown:
            comments.append({
                "author": clean_text(selected.get("author")),
                "title": clean_text(selected.get("title")),
                "body": markdown,
                "date": clean_text(selected.get("date")),
            })
    return comments


def parse_post(source, entry):
    root = parse_html(source)

    def by_id(tag, identifier):
        return root.find(lambda node: node.tag == tag and node.attrs.get("id") == identifier)

    title = clean_text(by_id("h1", "entry-title")) or entry["title"]
    date = clean_text(by_id("time", "entry-datetime")) or entry["date"]
    category = by_id("div", "entry-category")
    category = clean_text(category.find(lambda node: node.tag == "a") or category) if category else ""
    comments = parse_comments(root, entry["url"])
    body = by_id("div", "inner-contents")
    if body is not None:
        trim_footer(body)
    return {
        "id": entry["id"], "url": entry["url"], "title": title, "date": date,
        "year_month": year_month(date) or year_month(entry["date"]),
        "category": category or entry["category"], "comment_count": entry["comment_count"],
        "body_md": clean_markdown(render(body, entry["url"])) if body is not None else "",
        "comments": comments, "scraped_at": datetime.now(timezone.utc).isoformat(),
    }


def select_book_entries(by_id, manifest):
    selected = {}
    for chapter in manifest:
        entry_id = chapter["id"]
        if entry_id not in by_id:
            raise ValueError(f"Manifest entry {entry_id} is missing from the archive index")
        selected[entry_id] = by_id[entry_id]

    year_end = {}
    for entry in by_id.values():
        category = entry["category"]
        if category == "資産状況":
            selected[entry["id"]] = entry
        elif category in {"収支", "給与"} and (month := report_month(entry, include_year_end=True)):
            year, report_month_number = map(int, month.split("-"))
            title = unicodedata.normalize("NFKC", entry["title"])
            annual = bool(YEAR_END.search(title))
            if year not in LEDGER_YEARS:
                continue
            if category == "収支" and (report_month_number != 12 or "予算" in title):
                continue
            # Prefer December reports with both monthly figures and year-to-date totals.
            rank = (report_month_number, annual if category == "給与" else not annual, entry["id"])
            key = (year, category)
            if key not in year_end or rank > year_end[key][0]:
                year_end[key] = (rank, entry)
    for _, entry in year_end.values():
        selected[entry["id"]] = entry
    return list(selected.values())


def select_entries(entries, tier, manifest=None):
    by_id = {entry["id"]: entry for entry in entries}
    if tier == "book":
        return select_book_entries(by_id, manifest if manifest is not None else read_json(MANIFEST_PATH))
    first = [by_id[entry_id] for entry_id in ANCHOR_IDS if entry_id in by_id]
    newest = sorted(by_id.values(), key=lambda entry: entry["id"], reverse=True)
    first.extend(
        entry for entry in newest
        if entry["id"] not in ANCHOR_IDS and entry["category"] in LEDGER_CATEGORIES
    )
    seen = {entry["id"] for entry in first}
    core = sorted(
        (entry for entry in newest if entry["id"] not in seen and entry["category"] in CORE_CATEGORIES),
        key=lambda entry: (entry["comment_count"], entry["id"]), reverse=True,
    )
    buckets = {year: [] for year in range(2012, 2027)}
    for entry in core:
        month = year_month(entry["date"])
        if month and int(month[:4]) in buckets:
            buckets[int(month[:4])].append(entry)
    # Reserve the highest-comment posts from each year before filling by comment count.
    reserved = [
        entry for rank in range(35) for bucket in buckets.values() for entry in bucket[rank:rank + 1]
    ]
    reserved_ids = {entry["id"] for entry in reserved}
    second = reserved + [entry for entry in core if entry["id"] not in reserved_ids]
    if tier == "core":
        return first + second[:600]
    seen.update(entry["id"] for entry in second)
    return first + second + [entry for entry in newest if entry["id"] not in seen]


def atomic_write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp",
            delete=False,
        ) as output:
            temporary = Path(output.name)
            json.dump(data, output, ensure_ascii=False, indent=2)
            output.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_json(path):
    with path.open(encoding="utf-8") as source:
        return json.load(source)


def is_cached(path):
    try:
        data = read_json(path)
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict):
        return False
    body = data.get("body_md")
    return str(data.get("id")) == path.stem and isinstance(body, str) and bool(body.strip())


class CircuitBreaker(RuntimeError):
    pass


async def fetch(client, semaphore, url, stopped=None):
    for attempt in range(2):
        async with semaphore:
            if stopped is not None and stopped.is_set():
                raise asyncio.CancelledError
            try:
                response = await client.get(url)
                response.raise_for_status()
                return response.text
            except httpx.ReadTimeout as error:
                if attempt == 0:
                    reason = None
                else:
                    reason = f"ReadTimeout after one retry: {error}"
            except httpx.HTTPStatusError as error:
                status = error.response.status_code
                if status not in {503, 429}:
                    raise
                reason = f"HTTP {status}"
            except (httpx.ConnectError, httpx.ReadError, ssl.SSLError) as error:
                reason = f"{type(error).__name__}: {error}"
            if reason is not None:
                if stopped is not None:
                    stopped.set()
                raise CircuitBreaker(f"{reason} for {url}")
        await asyncio.sleep(5)


async def fetch_month(client, semaphore, month):
    page_paths = [f"/blog-date-{month}.html"]
    seen = set(page_paths)
    entries = []
    for path in page_paths:
        source = await fetch(client, semaphore, urljoin(BASE_URL, path))
        page_entries, linked_paths = parse_monthly_archive(source, month)
        entries.extend(page_entries)
        pending_paths = linked_paths - seen
        page_paths.extend(sorted(pending_paths))
        seen.update(pending_paths)
    return entries


async def build_index(client, semaphore, path):
    entries = {}
    archive_months = set()
    for page in range(1, 4):
        url = f"{ARCHIVE_URL}?p={page}"
        page_entries, _ = parse_archive(await fetch(client, semaphore, url), page)
        if not page_entries:
            raise ValueError(f"Archive page {page} contains no entries")
        for entry in page_entries:
            entries.setdefault(entry["id"], entry)
            month = year_month(entry["date"])
            if month:
                archive_months.add(month.replace("-", ""))

    homepage = parse_html(await fetch(client, semaphore, BASE_URL))
    months = {
        match[1] for _, _, link_path in blog_links(homepage)
        if (match := re.fullmatch(r"/blog-date-(\d{6})\.html", link_path))
    }
    # The oldest month in the main archive can be only partially covered.
    cutoff = min(archive_months, default="999999")
    months_to_fetch = sorted(month for month in months if month <= cutoff)
    monthly_entries = await asyncio.gather(
        *(fetch_month(client, semaphore, month) for month in months_to_fetch)
    )
    for month_entries in monthly_entries:
        for entry in month_entries:
            entries.setdefault(entry["id"], entry)

    index = sorted(entries.values(), key=lambda entry: entry["id"], reverse=True)
    atomic_write_json(path, index)
    print(f"Indexed {len(index)} posts from 3 archive pages and {len(months_to_fetch)} monthly archives.", flush=True)
    return index


async def scrape_posts(client, semaphore, entries, posts_dir, *, concurrency=1, delay=1.5):
    entries = list({entry["id"]: entry for entry in entries}.values())
    pending = [
        (entry, posts_dir / f"{entry['id']}.json")
        for entry in entries
        if not is_cached(posts_dir / f"{entry['id']}.json")
    ]
    print(f"Selected {len(entries)} posts. Cached {len(entries) - len(pending)}. Fetching {len(pending)}.", flush=True)
    completed = failed = 0
    stopped = asyncio.Event()
    pending_entries = iter(pending)

    async def scrape_one(entry, path):
        nonlocal completed, failed
        try:
            post = parse_post(await fetch(client, semaphore, entry["url"], stopped), entry)
            if not post["body_md"]:
                raise ValueError("post body is empty")
            atomic_write_json(path, post)
        except (httpx.HTTPError, OSError, ValueError) as error:
            failed += 1
            print(f"Post {entry['id']} failed: {error}", flush=True)
        completed += 1
        if completed % 50 == 0:
            print(f"Processed {completed}/{len(pending)} posts ({failed} failed).", flush=True)

    async def worker():
        while not stopped.is_set() and (item := next(pending_entries, None)) is not None:
            await scrape_one(*item)
            await asyncio.sleep(delay)

    workers = [asyncio.create_task(worker()) for _ in range(min(concurrency, len(pending)))]
    try:
        # A worker waiting to retry also checks the shared stop signal before sending.
        await asyncio.gather(*workers)
    finally:
        for task in workers:
            task.cancel()
        await asyncio.gather(*workers, return_exceptions=True)
    print(f"Saved {completed - failed} posts. Failed {failed}.", flush=True)
    return 1 if failed else 0


async def run(args):
    index_path = RAW_DIR / "index.json"
    semaphore = asyncio.Semaphore(args.concurrency)
    manifest = read_json(args.manifest) if args.tier == "book" and not args.index_only else None
    async with httpx.AsyncClient(
        headers=HEADERS, limits=httpx.Limits(max_connections=args.concurrency),
        timeout=35.0, follow_redirects=True,
    ) as client:
        if args.index_only or not index_path.exists():
            entries = await build_index(client, semaphore, index_path)
        else:
            entries = read_json(index_path)
        if args.index_only:
            return 0
        return await scrape_posts(
            client, semaphore, select_entries(entries, args.tier, manifest), RAW_DIR / "posts",
            concurrency=args.concurrency, delay=args.delay,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index-only", action="store_true", help="refresh the archive index only")
    parser.add_argument("--tier", choices=("book", "core", "all"), default="book")
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--delay", type=float, default=1.5, help="seconds to wait after each post")
    args = parser.parse_args()
    if args.concurrency < 1:
        parser.error("--concurrency must be at least 1")
    if not math.isfinite(args.delay) or args.delay < 0:
        parser.error("--delay must be finite and nonnegative")
    try:
        return asyncio.run(run(args))
    except CircuitBreaker as error:
        print(f"Circuit breaker triggered: {error}", file=sys.stderr)
        sys.exit(75)
    except (httpx.HTTPError, OSError, ValueError) as error:
        parser.exit(1, f"Scrape failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
