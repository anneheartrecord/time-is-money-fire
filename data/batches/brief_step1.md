# Task: Implement FC2 Blog Scraper (`scripts/scrape_fc2.py`) and 15-Year Financial Ledger Extractor (`scripts/extract_ledger.py`)

Working directory: `/Users/abc/Anneheartrecord/sideProjects/time-is-money-fire`
Python environment: Python 3.14 (`httpx` and `requests` are installed; `bs4`/`lxml` are NOT installed, so use Python stdlib `html.parser` / `re` / `html.unescape`).

## 1. `scripts/scrape_fc2.py`
Build a clean, resumable, polite FC2 blog scraper for `https://kimyonggyu.blog.fc2.com/`.

### Critical Network & DOM Facts (Verified)
- **MUST send `Accept-Encoding: gzip, deflate`** and a standard browser `User-Agent`. Uncompressed `archives.html?p=N` is ~1MB and times out; with gzip it is ~9.6KB and downloads in ~1.3s.
- Individual entry pages have ~3.1s server TTFB even with keep-alive. Use `httpx.AsyncClient(headers=..., limits=httpx.Limits(max_connections=16, max_keepalive_connections=16), timeout=35.0, follow_redirects=True)` with `asyncio.Semaphore(12)` and 3 retries with exponential backoff.
- **Stage A (`--index-only` or runs automatically if `data/raw/index.json` missing)**:
  - Fetch `https://kimyonggyu.blog.fc2.com/archives.html`, then `?p=2`, `?p=3`, ... while `archives.html?p=<next>` exists in `.next-a` link.
  - Parse each entry block in `<h3 class="list-title">`:
    `<span>(\d+):\s*<a href="([^"]+)">(.*?)</a></span>`
    plus `.list-entry p` (excerpt), `.number-of-cmtb` (comment_count), `.list-entry-date` (date string e.g. `2026/12/14 (Mon) 19:45`), `.list-entry-category` (category name).
  - Normalize `http://` to `https://` in URLs.
  - Deduplicate by `id` (int) and save sorted (newest or oldest, deterministic) to `data/raw/index.json`.
- **Stage B (`--tier core` or `--tier all`)**:
  - Priority ordering:
    1. Anchor IDs (`1223`, `4120`, `5949`, `5943`) + all posts in ledger categories (`資産状況`, `収支`, `給与`).
    2. Core FIRE & life-arc categories (`早期セミリタイア`, `お金についての考え方`, `資産管理`, `投資`, `節約`, `目標`, `仕事`, `副業`, `Q＆A`, `読書感想文`, `社労士`, `個別株`), sorted to give balanced coverage across all years (2012–2026) + highest `comment_count`.
    3. All remaining posts in `index.json`.
  - When `--tier core` is passed: fetch all of Priority 1 (~465 posts) + top 600 of Priority 2 (ensuring >= 35 posts per year 2012–2026 where available).
  - When `--tier all` is passed: fetch every entry in `index.json` in priority order.
  - Skip any entry where `data/raw/posts/<id>.json` already exists and is valid JSON with non-empty `body_md`.
  - Write atomically (`.tmp` then `os.replace`). Print concise progress every 50 posts.
  - DOM extraction for each `blog-entry-<id>.html`:
    - `title`: `<h1 id="entry-title">` text (fallback to index title)
    - `datetime`: `<time id="entry-datetime">` text (fallback to index date)
    - `category`: `<div id="entry-category">` text (fallback to index category)
    - `body_html`: slice `<div id="inner-contents"[^>]*>` up to `<div class="fc2_footer"` or `<dl class="relate_dl"` or `<div id="fc2button-clap`. Strip `<script>...</script>`, `<style>...</style>`, `<ins ...>...</ins>`.
    - Convert `body_html` to clean Japanese Markdown `body_md` (preserve headings, paragraphs, `<br>` -> newline, `<ul>/<ol>/<li>` -> `- `, `<blockquote>` -> `> `, `<a>` -> `[text](href)`, `<table>` -> markdown table, `<strong>/<b>` -> `**...**`). Collapse 3+ blank lines to 2.
    - `comments`: parse `<article id="comment-top">` comments if present into `[{"author": ..., "title": ..., "body": ..., "date": ...}]`.
    - Save JSON: `{id, url, title, date, year_month, category, comment_count, body_md, comments, scraped_at}`.

## 2. `scripts/extract_ledger.py`
Parse all scraped `資産状況`, `収支`, and `給与` posts in `data/raw/posts/` into:
- `data/ledger/monthly_ledger.json`: list of monthly records sorted by `year_month` (`YYYY-MM`):
  `{year_month, total_assets_man, after_tax_assets_man, risk_assets_man, safe_assets_man, cumulative_return_pct, ytd_return_pct, monthly_diff_man, monthly_income_man, monthly_expense_man, salary_man, asset_entry_id, asset_url, asset_title, budget_entry_id, budget_url}`
- `data/ledger/annual_summary.json`: summary per year `2012`..`2026` taking the December (or latest available) snapshot for each year, plus YoY change, key milestone note, and source URL.
- Implement robust full-width normalization (`０-９` -> `0-9`, `，`/`、` -> ``, `．` -> `.`, `＋` -> `+`, `－`/`−`/`▲`/`△` -> `-`).
- Handle variations in the author's 15-year format (e.g. `総資産は\n８，５６７万円`, `資産合計：...`, `税引き後\n８，００２万円`, `リスク資産のリターンは、累積\n＋２５７．７％`, `無リスク資産` / `安全資産` / `現金`, `支出合計` / `収入合計`). Keep fields `null` when not stated in a given month rather than guessing.
- Print a verification summary at the end showing total months parsed, 2018-03 values, and 2026-11 values.

## 3. Tests (`scripts/test_step1.py`)
Write unit tests using `unittest` covering:
- Full-width number normalization (positive, negative `－２２２万円`, `▲１５．３％`, decimal `＋２５７．７％`)
- HTML-to-Markdown extraction stripping AdSense & `fc2_footer`
- Ledger extraction on a fixture matching `blog-entry-5949` (`8567` total, `8002` after-tax, `-222` diff, `+257.7%` cumulative return).

Run `python3 -m unittest scripts/test_step1.py` offline to verify everything works cleanly before finishing. Do NOT make any live network requests.
