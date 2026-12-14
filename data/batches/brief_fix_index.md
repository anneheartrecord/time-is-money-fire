# Task: Update `scripts/scrape_fc2.py` to Index Pre-2018/10 Posts via Monthly Archives

## Fact Discovered
FC2's `archives.html` caps at `p=3` (3,000 entries, covering `2026/12` back to `2018/10` ID `2796`). Pages `p=4+` return 0 entries.
To index ALL ~5,445 posts (2012/01 to 2018/10), we must also crawl monthly archive pages `https://kimyonggyu.blog.fc2.com/blog-date-YYYYMM.html`!

## Required Changes to `scripts/scrape_fc2.py`
1. In `fetch_index()`:
   - Still fetch `archives.html?p=1..3` (gives 3,000 recent entries with full metadata).
   - Also fetch `https://kimyonggyu.blog.fc2.com/` (homepage) to extract all `blog-date-(\d{6})\.html` monthly archive links (180 months: `201201`..`202612`).
   - For every month whose `YYYY-MM` is NOT already fully covered (specifically all months `<= 201810`, or simply any month before the oldest `archives.html` entry month `201810` inclusive), fetch `https://kimyonggyu.blog.fc2.com/blog-date-{ym}.html` (with `asyncio.Semaphore(8)`).
   - Parse ONLY inside `<div id="grid-container">...` (so sidebar pinned links like `1223` and `4120` are NOT mis-parsed as belonging to that month!).
   - Each card is `<section class="grid-item">`:
     - `<time class="grid-datetime" datetime="([^"]+)">` -> `date`
     - `<h2 class="grid-title"><a href="([^"]+blog-entry-(\d+)\.html)">(.*?)</a>` -> `id`, `url`, `title`
     - Optional category link `blog-category-\d+\.html[^>]*>([^<]+)<` inside the `grid-item` -> `category`
     - Optional excerpt `<p>...</p>` or comment count if present.
   - If a monthly page has pagination links `blog-date-{ym}-\d+\.html`, fetch those too.
   - Merge entries by `id` (preferring `archives.html` record if already present, since it has comment_count & category), sort descending by `id`, and save to `data/raw/index.json`.
2. Add a unit test in `scripts/test_step1.py` verifying `<div id="grid-container"><section class="grid-item">` parsing and ignoring sidebar links outside `grid-container`.
3. Run `python3 -m unittest scripts/test_step1.py` offline to verify all tests pass. Do NOT make any live network requests.
