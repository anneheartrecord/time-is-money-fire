# Task: Apply Subagent Audit Optimizations (P0/P1/P2)

Working directory: `/Users/abc/Anneheartrecord/sideProjects/time-is-money-fire`
CRITICAL: Do NOT make any network requests and do NOT launch Google Chrome.

## 1. P0 — Fix SVG 15-Year Wealth Chart Milestone Label Collisions
Files: `scripts/reader_content.py`, `src/styles.css`, `src/print.css`
- In `scripts/reader_content.py` (`wealth_chart()`):
  - Give the 3 milestone labels non-overlapping explicit offsets away from the ascending curve and top peak:
    - Year-8 (`3,569`): place at `(cx - 10, cy - 12)` with `text-anchor="end"` (open space above-left of the curve).
    - Semi-Retirement (`4,189`): place at `(cx, cy - 16)` with `text-anchor="middle"`.
    - Latest (`8,567`): place at `(cx - 12, cy + 20)` with `text-anchor="end"` (safely below-left of the peak so it never touches the curve or top border).
- In `src/styles.css` and `src/print.css`:
  - Add `paint-order: stroke; stroke: var(--surface); stroke-width: 4px; stroke-linejoin: round;` to `.chart-milestone-label` in `src/styles.css` (and `stroke: #fff;` in `src/print.css`).
  - In `src/styles.css` under `@media (max-width: 560px)`, reduce `.wealth-svg text` and `.wealth-svg .chart-milestone-label` font-size from `20px`/`19px` to `15px`/`15px` so labels never crowd `万日元` or `10,000`.

## 2. P1 — Support `category_map` in `scripts/reader_content.py`
- In `scripts/reader_content.py`, `Edition.__init__()` (and wherever chapter `category` or archive `category` labels are rendered in `zh` / `en`), look up `editorial.get("category_map", {}).get(cat, cat)` so Chinese and English editions display localized category names (e.g. `資産状況` -> `资产状况` / `Asset Updates`) while keeping `ja` verbatim.

## 3. P1 — Fix `<br>` Escaping & Strip Ad-Slot Artifacts
- In `scripts/reader_content.py` (`markdown()`):
  - Treat standalone `<br>` / `<br/>` / `<br />` in paragraphs or inline text as actual `<br>` line breaks (or split into paragraph/line breaks) instead of escaping them via `esc()` into literal `<br>` text!
- Inspect `content/{ja,zh,en}/entries/{2072,2100,2469}.json` and remove leftover FC2 ad-slot placeholder lines (`Ads by google`, `谷歌广告`, `グーグルアドセンス`, etc.) cleanly without touching any real prose.

## 4. P1/P2 — Fix Numeric Commas, `TL;DR` Protection, and `万日元` Spacing
- In `scripts/normalize_zh.py`:
  - Fix `(?<=\d)，(?=\d)` -> `,` (numbers use half-width thousands separators `5,422`, never full-width `5，422`).
  - Protect `TL;DR` from semicolon conversion (`;` -> `；`).
  - Standardize `(?<=\d)万日元` -> ` 万日元` (uniform space between digits and `万日元`).
  - Run `python3 scripts/normalize_zh.py` across all `content/zh/` files.

## 5. P2 — Fix PDF Cover Orphan Line & Subheading Orphan Breaks
- In `src/print.css`:
  - Set `.cover h1:lang(zh) { font-size: 30pt; }` so the Chinese cover title wraps cleanly in 2 balanced lines without an orphan `录` on line 3.
  - Add `.subhead { break-after: avoid; font-weight: 700; margin: 1.1em 0 .4em; }`.
- In `scripts/reader_content.py` (`markdown()`):
  - When a standalone paragraph consists solely of `**...**` (no surrounding text, length <= 40 chars), emit `<p class="subhead"><strong>...</strong></p>` so PDFs never leave orphaned bold subheadings at page bottoms.

## 6. Offline Verification
Run:
- `python3 -m unittest scripts/test_step1.py scripts/test_site_build.py`
- `python3 scripts/normalize_zh.py`
- `python3 scripts/verify_translations.py`
- `python3 scripts/build_site.py`
- `python3 scripts/build_pdfs.py --html-only`
All must pass cleanly with 0 errors.
