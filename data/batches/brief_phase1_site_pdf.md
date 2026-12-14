# Task: Build Trilingual Static Reader (`scripts/build_site.py`), Print PDF Builder (`scripts/build_pdfs.py`), and Automated Verifier (`scripts/verify_site_and_pdfs.py`)

Working directory: `/Users/abc/Anneheartrecord/sideProjects/time-is-money-fire`
CRITICAL: Do NOT make any live network requests (`fc2.com` is untouched) and do NOT launch Google Chrome inside Codex (Chrome/Playwright PDF & browser verification will be run outside Codex's sandbox). Test pure-Python `build_site.py` and HTML generation offline.

## 1. `scripts/build_site.py` + `src/` templates, CSS, JS
Generates the complete static trilingual site into `docs/` (for GitHub Pages `main:/docs` at `https://anneheartrecord.github.io/time-is-money-fire/`):
- **CRITICAL URL RULE**: NEVER use root-relative paths like `/assets/...`, `/zh/...`, or `/pdf/...`! Always compute relative paths (`./`, `../`) based on file depth so the site works identically at `/`, `/time-is-money-fire/`, and `file://`.
- Output structure:
  - `docs/.nojekyll` (empty file)
  - `docs/index.html` (smart language redirector using `localStorage` wrapped in `try/catch` + `navigator.language`, defaulting to `zh/index.html`, with clean clickable links to `zh/index.html`, `ja/index.html`, `en/index.html`)
  - `docs/assets/styles.css`, `docs/assets/app.js`, `docs/assets/ledger.json` (copied/trimmed from `data/ledger/monthly_ledger.json` & `annual_summary.json`), `docs/assets/archive-index.json` (lightweight index from `data/raw/index.json`: `[id, date, category, title, comment_count, in_book_vol]` so 5,383 entries stay compact ~400KB!)
  - For each `lang` in `["zh", "ja", "en"]`:
    - `docs/{lang}/index.html`: Cover hero, author permission & non-commercial attribution quote (`金村圭介（キム）`), PDF download & preview cards (showing actual file size in MB & page count if `docs/pdf/time-is-money-{lang}.pdf` exists, else graceful label), interactive 15-Year Wealth SVG Chart, Prologue (`prologue_md` with `### TL;DR`), and 7-Volume overview cards.
    - `docs/{lang}/vol-{0..6}.html`: Volume introduction (`intro_md`), chapter list with dates/categories/summaries; `vol-6.html` also renders the full **15-Year Annual Financial Snapshots Table** with clickable FC2 source links.
    - `docs/{lang}/entry-{id}.html`: Full chapter page for every entry in `data/book/manifest.json` (if a translation file is not yet present on disk, render a graceful fallback notice or skip cleanly — make sure `build_site.py` never crashes on partial data during tests, and logs missing count). Includes publish date, category, comment count, prev/next chapter links, back-to-volume link, original FC2 link, and right-side sticky TOC of headings.
    - `docs/{lang}/archive.html`: Interactive **5,383-Post Full Archive Explorer** (`docs/assets/archive-index.json`) with client-side year filter (2012–2026), category filter, "In Book Only" checkbox, keyword search, pagination (100 rows/page), linking to `entry-{id}.html` when in book or directly to `https://kimyonggyu.blog.fc2.com/blog-entry-{id}.html`.
    - `docs/{lang}/search-index.json`: Client-side search index for curated chapters + volume intros.
- **Design & UX Requirements**:
  - Warm parchment `#FAF7F0` background, `#1B4965` ink-blue accent, `#B85D3B` vermilion milestone accent, dark mode (`[data-theme="dark"]` + `prefers-color-scheme`) toggleable in top bar.
  - Serif typography per locale (`zh`: Songti SC / Noto Serif SC / serif; `ja`: Hiragino Mincho ProN / YuMincho / Noto Serif JP / serif; `en`: Charter / Georgia / serif).
  - Top bar: Book short title, nav links (`首页与序卷` / `全站 5,383 篇总目录` / `下载 PDF` localized), search input, theme toggle, and `简体中文 | 日本語 | English` switcher that maps the current page (`index.html`, `archive.html`, `vol-X.html`, `entry-ID.html`) to the exact same page in the target language!
  - Left collapsible 7-volume sidebar + right sticky section TOC (collapses cleanly on mobile `< 960px` with zero horizontal overflow).
  - Pure vanilla JS/SVG **Interactive 15-Year Wealth Chart**: plots `total_assets_man` (area/line) and `after_tax_assets_man` (dashed line) across `monthly_ledger.json`, marks key milestones (`3,569`, `4,189`, `8,567`), supports hover tooltip + click-to-open FC2 monthly post, and translates all labels/axes/tooltips into the active language.
  - Clean Markdown-to-HTML converter (headings with `id` anchors, paragraphs, bold, italic, blockquotes, lists, Markdown tables, links).

## 2. `scripts/build_pdfs.py`
- Builds merged print HTML (`build/book-print-{lang}.html`) for `zh`, `ja`, `en` containing:
  1. Editorial Cover Page (`title`, `subtitle`, `tagline`, author `金村圭介（キム）`, 2012–2026)
  2. Copyright, Author Permission Quote & Non-Commercial Open-Source Colophon Page
  3. Structured Table of Contents (Volumes & Chapters)
  4. Prologue (`prologue_md`) + **Static High-Res Vector SVG 15-Year Wealth Chart** (baked directly into HTML so it prints crisply at any zoom!) + Key Milestones Table
  5. Volumes I–V (`vol-1`..`vol-5`): each starts on a new page (`break-before: page`), Volume Divider + Volume Intro + all chapters (each chapter header shows date, category, and clickable FC2 source URL)
  6. Appendix (`vol-6`): Volume Intro + Complete 15-Year Annual Financial Ledger Table + milestone year-end chapters.
- Print CSS (`@page` A4, `break-inside: avoid` on tables/callouts/figures, `h1, h2, h3 { break-after: avoid; }`, clean running margins).
- Renders `docs/pdf/time-is-money-{lang}.pdf` via `playwright.sync_api` launching `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome` headless with `page.pdf(path=..., format="A4", print_background=True, display_header_footer=True, header_template=..., footer_template=..., margin={"top": "20mm", "bottom": "20mm", "left": "18mm", "right": "18mm"}, outline=True, tagged=True)`.
- Add `--html-only` flag so offline tests can verify HTML generation without launching Chrome.

## 3. `scripts/verify_site_and_pdfs.py`
- Starts a local Python `http.server` serving `docs/` under `/time-is-money-fire/` subpath!
- Uses Playwright + `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome` at `1280x800` and `375x812`:
  - Visits `zh/index.html`, `ja/index.html`, `en/index.html`, `zh/archive.html`, `zh/vol-1.html`, and an `entry-*.html` page;
  - Tests language switcher click (`zh` -> `en` -> `ja`), search input, and archive filter;
  - Asserts `0` console errors, `0` page errors, `0` HTTP `>= 400` responses, and `document.documentElement.scrollWidth <= window.innerWidth` on every tested page & viewport;
  - Saves screenshots to `docs/assets/preview-desktop.png`, `docs/assets/preview-chart.png`, and `docs/assets/preview-mobile.png`.
- Validates `docs/pdf/time-is-money-{zh,ja,en}.pdf`:
  - Verifies files exist, start with `%PDF-`, size between `300 KB` and `45 MB`, contain `/Outlines` (PDF bookmarks), and have no unreplaced `{{` tokens in `build/book-print-{lang}.html`.

## 4. Offline Tests (`scripts/test_site_build.py`)
Write `unittest` tests verifying:
- `build_site.py` runs cleanly on a temp fixture / current repo state, generates `docs/index.html`, `docs/{zh,ja,en}/{index,archive,vol-0}.html`, `docs/assets/archive-index.json`;
- Zero root-relative `href="/` or `src="/` in generated HTML;
- `build_pdfs.py --html-only` generates `build/book-print-{zh,ja,en}.html` containing embedded SVG chart, permission notice, and zero unreplaced `{{` placeholders.

Run `python3 -m unittest scripts/test_site_build.py` offline to verify before finishing.
