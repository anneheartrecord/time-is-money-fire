# Task: Offline Engineering — Fix Scraper & Ledger, Build Book Curation, Exporter, Normalizer, and Translation QA

Working directory: `/Users/abc/Anneheartrecord/sideProjects/time-is-money-fire`
CRITICAL: Do NOT make ANY network requests (`fc2.com` is in cooldown). Everything in this task is 100% offline.

## 1. Update `scripts/scrape_fc2.py`
- Add CLI flags:
  - `--concurrency` (int, default `1`)
  - `--delay` (float, default `1.5` seconds sleep after each fetched entry)
  - `--tier` (`book`, `core`, `all`, default `book`)
  - `--manifest` (path, default `data/book/manifest.json`)
- `--tier book` selects ONLY entries needed for the book & full 15-year ledger:
  1. All entry IDs listed in `--manifest` (`data/book/manifest.json`),
  2. All `資産状況` entries in `data/raw/index.json`,
  3. Up to 1 December/year-end `収支` and 1 `給与` entry per year (2012–2026) from `data/raw/index.json`.
  Deduplicate and skip any ID whose `data/raw/posts/<id>.json` already exists and is valid.
- **Strict Circuit-Breaker**: When fetching posts, if any request gets HTTP `503` or `429` or `httpx.ConnectError` / `httpx.ReadError` / SSL error (after at most 1 retry only for a single `ReadTimeout` with 5s delay), **immediately stop the scrape loop** and `sys.exit(75)` with a clear message (`Circuit breaker triggered: ...`). Never spam retries on 503/429/TLS reset!

## 2. Fix `scripts/extract_ledger.py`
Fix two verified bugs:
- **Bug A (`資産状況` `前月比` mis-match)**: In `5949.json`, `前月比**－２２２万円**（リスク資産**－２２２万円**、その他**±０万円**）` caused `risk_assets_man` to match `-222`. Fix:
  - Before matching `risk_assets_man` and `safe_assets_man`, strip lines matching `^.*前月(?:末)?(?:比|差|から|より).*$` (and `^.*対前月.*$`).
  - Also never accept negative values (`< 0`) for `total_assets_man`, `after_tax_assets_man`, `risk_assets_man`, or `safe_assets_man`.
- **Bug B (`収支` monthly vs `（累計）` YTD)**: In `5948.json`, the monthly section has `**（収入）**\n\n**２２．４万円**（予算**＋１４．４万円**）`, `**（支出）**\n\n**２３．１万円**`, `**（収支）**\n\n**－０．７万円**`, followed by `**（累計）**\n...\n収入 **２９３．０万円**\n支出 **２８７．９万円**`.
  - Split `収支` text before `（累計）` / `累計は` / `累計\n` so `monthly_income_man` (`22.4`), `monthly_expense_man` (`23.1`), and `monthly_balance_man` (`-0.7`) are extracted ONLY from the monthly section, stripping parenthetical `（予算[^）)]*）`.
  - Extract `ytd_income_man` (`293.0`) and `ytd_expense_man` (`287.9`) from the cumulative section if present.
- Test against `data/raw/posts/5949.json` and `5948.json` (plus unit tests in `scripts/test_step1.py`).

## 3. Create `scripts/curate_book.py`
Operates directly on `data/raw/index.json` (which has all 5,383 posts) and writes `data/book/manifest.json`.
Select **106 curated entries** across 7 volumes (`vol-0`..`vol-6`) with NO duplicate IDs across volumes:
- `vol-0` (3 anchor posts): pin `[1, 4, 4678]` (`はじめまして`, `投資を始めたきっかけ`, `僕のセミリタイアスタンス`).
- `vol-1` (18 posts, 2012–2017 Salaried Accumulation): pin `[3, 9, 12]` + top 15 posts from 2012–2017 across `仕事`, `社労士`, `節約`, `目標`, `給与`, and Year-8 (~2016/2017) `資産状況` milestone posts (prioritizing higher `comment_count` and diverse years 2012..2017, excluding trivial/short titles like `今日の晩ご飯`).
- `vol-2` (18 posts, 2017–2018.04 Age-33 Semi-Retirement Leap): pin `[2558, 2568, 2579, 2580, 2582, 2583, 2586, 2590, 2596, 2599, 2603, 2609, 2613]` + 5 top 2017 pre-retirement preparation/threshold posts (`早期セミリタイア`, `資産管理`, `仕事`, `資産状況`).
- `vol-3` (20 posts, 2012–2026 Money Philosophy & Compounding Engine): pin `[3854, 5056, 4755, 3443, 4913]` + top 15 high-comment essays from `お金についての考え方`, `投資`, `資産管理`, `個別株` spread across 2013–2026.
- `vol-4` (22 posts, 2018–2026 Post-FIRE Daily Life, Gigs & Multi-City Living): pin `[2796, 2812, 2826, 2830, 3243, 3264, 3838, 4009, 4936, 5260]` + 12 representative `副業`, `Q＆A`, `札幌`, `仙台`, `大阪`, `神戸` posts (prioritizing highest `comment_count` and multi-city diversity).
- `vol-5` (17 posts, 2022–2026 Die With Zero & Second-Half Mindset): pin `[4120, 4191, 4714, 5943, 5948, 5949]` + 11 top 2022–2026 `資産管理`, `読書感想文`, `早期セミリタイア`, `お金についての考え方` posts (preferring posts mentioning `ゼロで死ぬ` / `リタイア` / `支出` / `年金` / high comment count).
- `vol-6` (8 milestone posts, Appendix 15-Year Financial Archive): 8 milestone year-end `資産状況` posts (2012-12, 2014-12, 2016-12, 2017-12, 2019-12, 2022-12, 2024-12, 2025-12 — selected dynamically from `index.json` by matching `資産状況` and Dec/year-end dates).
Verify every pinned ID exists in `data/raw/index.json`!
Each entry in `manifest.json`: `{id, volume_id, order, title, date, category, comment_count, url}`.

## 4. Create `scripts/export_ja_entries.py`
Reads `data/book/manifest.json` and `data/raw/posts/<id>.json` (for all entries currently cached on disk), writes `content/ja/entries/<id>.json` with `{id, date, year_month, category, url, title, summary, body_md}`.
If `comments` contains author replies (`comment.get("title") == "コメント返信"`), append a clean `### 著者コメント返信` section at the end of `body_md` so Kim-san's own Q&A replies are included!

## 5. Create `scripts/normalize_zh.py`
Deterministic Chinese Markdown formatter for `content/zh/entries/*.json` and `content/editorial/zh.json`:
- Convert half-width punctuation `, . : ; ! ? ( )` to full-width `， 。 ： ； ！ ？ （ ）` ONLY outside URLs (`https?://...`), inline code/fences, and numeric expressions (`12.3`, `2018.03`, `1/n`, `20:22`).
- Remove `「` and `」` (replace with empty or `**...**` if needed, or strip cleanly) and replace `——` with `，` or `。`.
- Ensure any sentence ending with `：` immediately followed by a Markdown list (`- ` or `1. `) has a blank line before the first list item, and blank lines between list items.
- Normalize `**bold**` spacing: no spaces inside `**...**`, and add a half-width space outside `**` when adjacent to Chinese text/punctuation if missing (except start/end of line).

## 6. Create `scripts/verify_translations.py`
Validates all entries in `data/book/manifest.json`:
- Checks `content/ja/entries/<id>.json`, `content/zh/entries/<id>.json`, `content/en/entries/<id>.json` all exist and have non-empty `title`, `summary`, `body_md`.
- Checks length ratio sanity (`len(zh.body_md) >= 0.35 * len(ja.body_md)` and `len(en.body_md) >= 0.5 * len(ja.body_md)` for `ja` >= 100 chars).
- Extracts all numbers (`>= 10` or decimals/percentages, normalized from full-width) from `ja.body_md` and checks that `zh.body_md` and `en.body_md` preserve them (allowing `万円` -> `万日元` or `10,000` / `million` / `man-yen` equivalents, and flagging obvious missing numbers).
- Checks `zh.body_md` has zero `「`, `」`, `——`.
- Exits `0` on pass, `1` with clear per-ID diagnostics on failure.

Add unit tests for Bug A, Bug B, `curate_book.py`, `normalize_zh.py`, and `verify_translations.py` in `scripts/test_step1.py`.
Run offline:
1. `python3 -m unittest scripts/test_step1.py`
2. `python3 scripts/extract_ledger.py`
3. `python3 scripts/curate_book.py`
4. `python3 scripts/export_ja_entries.py`
