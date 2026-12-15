# Task: Redesign Web Reader & Print PDFs to Kami Book System (Continuous Volume Reading + 1:1 Web-to-PDF Alignment + GitHub Star CTAs)

Working directory: `/Users/abc/Anneheartrecord/sideProjects/time-is-money-fire`
Reference design files to read first:
- `/Users/abc/.gemini/config/skills/kami/assets/templates/long-doc.html`
- `/Users/abc/Anneheartrecord/sideProjects/personal-site/src/pages/blog/[...slug].astro`
- `data/book/structure.json` (NEW: thematic chapters & entry ordering per volume)
- `content/editorial/{zh,ja,en}.json` (UPDATED: new Compiler Preface + `star_card_*` / `nav_star` / `toc_mobile_btn` / `search_shortcut` UI strings)

CRITICAL CONSTRAINTS:
- Do NOT make any live network requests and do NOT launch Google Chrome inside Codex.
- NEVER use root-relative paths (`/assets/...`, `/zh/...`, `/pdf/...`) — all links & assets MUST be relative (`./`, `../`).

---

## 1. Continuous Book Architecture (Zero Aggregator Clicks!)
In v1, `vol-1.html`..`vol-6.html` only showed a list of links to `entry-<id>.html`. **Replace that completely**:
- **`docs/{lang}/index.html` (and `vol-0.html` redirects or renders identically)**:
  1. **Book Cover Sheet** (`.book-cover`): quiet eyebrow (`2012–2026 · 金村圭介（キム）`), refined `h1` (`text-wrap: balance`, near-black `#141413`), subtitle, tagline, and 3 clean pill buttons:
     - `.btn-primary`: `btn_start_reading` -> `./vol-1.html`
     - `.btn-ghost`: `btn_preview_pdf` -> `../pdf/time-is-money-{lang}.pdf` (with page count & MB badge)
     - `.btn-ghost`: `btn_star_repo` -> `https://github.com/anneheartrecord/time-is-money-fire`
  2. **Author Permission & Non-Commercial Notice** (`.callout` with `2pt solid var(--brand)` left bar, no heavy 4-sided card!).
  3. **TL;DR (`.exec-summary` card) + Compiler's Preface (`编译者序`)**: rendered from `prologue_md` (split cleanly on `---` so `### TL;DR` renders inside `.exec-summary` and `### 编译者序` renders as clean editorial prose!).
  4. **15-Year Wealth Panorama**: Interactive SVG Wealth Chart + borderless `table.financial` Milestone Summary (`3,569` / `4,189` / `8,567`, `tabular-nums`, hairline rows, no heavy tinted header box!).
  5. **Prologue Chapters (`vol-0` from `data/book/structure.json`)**: All 3 opening chapters (`§ 0.1`..`§ 0.3`) rendered in full inline!
  6. **GitHub `★ Star` Takeaway Card (`.takeaway`)** + **Quiet Borderless Pager** (`下一卷: 第一卷 →`).
- **`docs/{lang}/vol-{1..6}.html` (Continuous Volume Book Page)**:
  - Clicking a volume in the left spine opens the **entire volume as one continuous book page**:
    1. Volume Header (`eyebrow`, `h1` in `--near-black`, `.lead` volume intro).
    2. Compact inline **Chapter & Section Quick-Jump Strip** (`.volume-outline` with thematic chapter headings & `§` links).
    3. For `vol-6.html` (Appendix): the complete **15-Year Annual Financial Ledger Table** (`table.financial`, `tabular-nums`, clickable FC2 source links) right before `part-6-1`.
    4. **Every Thematic Chapter (`part` in `structure.json`)** rendered as `<section class="thematic-part" id="part-...">` with `h2` (`border-left: 2.5pt solid var(--brand); padding-left: 10px`) + editorial bridge paragraph (`bridge_md`), followed immediately by **ALL its `§ V.N` chapters' FULL, unabridged `body_md`** rendered continuously (`<article class="book-section" id="entry-{id}">`)!
       - Each `book-section` header has: quiet `§ 1.1 · 2012-01-16 · 资产管理` eyebrow + `h3` chapter title + quiet right-aligned `FC2 原帖 ↗` link (no noisy comment-count clutter).
       - Reader Q&A / Author Comment Replies (`### 作者评论区答疑` / `### 著者コメント返信` / `### Author's Comment Replies`) render in a subtle `.reader-qa` block.
    5. End of Volume: **GitHub `★ Star` Takeaway Card (`.takeaway`)** + **Quiet Borderless Kami Prev/Next Volume Pager** (`.pager`, 2-column borderless links with top hairline, `Previous Volume` / `Next Volume`, zero bordered boxes!).
- **`docs/{lang}/entry-{id}.html`**:
  - Keep generating lightweight HTML redirect stubs (`<meta http-equiv="refresh" content="0; url=./vol-{N}.html#entry-{id}">` + `<script>location.replace("./vol-{N}.html#entry-{id}")</script>` + clickable fallback link) so any bookmark or external link lands directly at `#entry-{id}` inside the continuous volume!
- **Search Index (`docs/{lang}/search-index.json`)**:
  - Point every chapter's `href` to `vol-{N}.html#entry-{id}` (and volume intros to `vol-{N}.html#top`) so `⌘K` search jumps straight into the continuous volume!

---

## 2. Kami + `personal-site` Design System (`src/styles.css`, `src/page.html`, `src/app.js`)
Align Web and PDF visually 1:1 using Kami's palette & typography:
- **Palette**:
  - Light mode: `--desk: #efede4` (outer page backdrop), `--paper: #faf9f5` (center book sheet), `--ivory: #f5f4ed` (callout/exec-summary tint), `--ink: #141413`, `--dark-warm: #3d3d3a`, `--olive: #504e49`, `--stone: #6b6a64`, `--brand: #1B365D`, `--brand-light: #2D5A8A`, `--brand-tint: #E4ECF5`, `--rust: #9b472a` (used ONLY for chart milestone pins & subtle eyebrow accents), `--border: #e5e3d8`, `--border-soft: #eae8de`.
  - Dark mode (`[data-theme="dark"]` & `prefers-color-scheme: dark`): `--desk: #0f0f0e`, `--paper: #171716`, `--ivory: #20201e`, `--ink: #ece9df`, `--dark-warm: #d4d0c5`, `--olive: #a8a59a`, `--stone: #7d7b73`, `--brand: #8ab4dc`, `--brand-light: #a6c9ea`, `--brand-tint: #1e2a38`, `--rust: #e08e70`, `--border: #2c2b28`, `--border-soft: #252421`.
  - **CRITICAL**: ALL `h1`, `h2`, `h3`, `h4` headings use `var(--ink)` (`#141413` in light, `#ece9df` in dark) and `font-weight: 500` — NEVER paint headings bright blue! Only `.brand` accent rails, primary CTA pill, links hover, and chart lines use `--brand`.
- **Fonts**:
  - Load `TsangerJinKai02` W04 (`400`) & W05 (`500`) via `@font-face` (`https://cdn.jsdelivr.net/gh/tw93/Kami@main/assets/fonts/TsangerJinKai02-W04.ttf` / `W05.ttf`, `font-display: swap`) + non-blocking jsDelivr `@fontsource-variable/source-serif-4` & `@fontsource/noto-serif-sc` in `src/page.html` `<head>`.
  - Stacks (Latin serif first so digits/English share baseline!):
    - `:lang(zh)` -> `Charter, "Source Serif 4 Variable", "TsangerJinKai02", "Source Han Serif SC", "Noto Serif SC", "Songti SC", Georgia, serif`
    - `:lang(ja)` -> `Charter, "YuMincho", "Yu Mincho", "Hiragino Mincho ProN", "Noto Serif JP", Georgia, serif`
    - `:lang(en)` -> `Charter, "Source Serif 4 Variable", Georgia, Palatino, serif`
  - `font-variant-numeric: lining-nums tabular-nums` on numbers, tables, dates, and `.wealth-svg`.
- **Top Chrome**:
  - Fixed `2px` top **Reading Progress Bar** (`.reading-progress-bar` in `var(--brand)`, updated on scroll via `requestAnimationFrame`).
  - Frosted-glass sticky Top Bar (`52px`, `backdrop-filter: blur(10px)`):
    - Left: Mobile `目录` button (`< 960px` only) + Brand `Time is Money`
    - Right: `⌘K` Search trigger pill button (opens centered command-palette Search Modal!), `PDF` link, `★ Star` GitHub pill link (`https://github.com/anneheartrecord/time-is-money-fire`), segmented `中 | 日 | EN` switcher, and Theme toggle icon.
- **3-Column Desktop Book Shell (`max-width: 1380px`)**:
  - **Left Book Spine (`220px`, sticky, NO `<details>` triangle!)**: Lists `封面与序卷`, `第一卷`..`第五卷`, `附录`, divider, `全站 5,383 篇总目录`. Active volume gets `border-left: 2px solid var(--brand)` and expands its `第一章 / 第二章 / 第三章` thematic links underneath!
  - **Center Book Sheet (`max-width: 820px`, `background: var(--paper)`, `border: 1px solid var(--border)`, `box-shadow: 0 2px 24px rgba(20,20,19,.04)`, `padding: 3.25rem 4rem` desktop / `1.5rem 1.25rem` mobile)**: Inner `.prose` constrained to `66ch` for crisp editorial measure.
  - **Right Section Rail (`200px`, sticky on `>= 1240px`, NO `<details>` triangle!)**: Quiet `11px` uppercase `--stone` heading (`本卷篇章`), `1px` hairline left border listing all `§` sections in the current volume; scroll-spy `.is-active` highlights current `§` with `border-left: 2px solid var(--brand)` and `--ink` weight `500`.
- **Mobile (`< 960px`)**:
  - **NO stacked `<details>` boxes above the hero/content!**
  - Clicking `目录` in the top bar opens a smooth slide-over TOC drawer (`.mobile-drawer` + backdrop) showing the 7 Volumes + current Volume's `§` sections, closing automatically on link click or `Escape`.
- **SVG Chart Polish**:
  - Keep our non-overlapping milestone coordinates (`3,569` above-left, `4,189` above-middle, `8,567` below-left) and `paint-order: stroke`, using `--brand` (`#1B365D`) for total assets and `--stone` (`#6b6a64`) dashed for after-tax net worth.

---

## 3. Print PDF 1:1 Alignment (`src/print.css`, `src/print.html`, `scripts/build_pdfs.py`)
Make `docs/pdf/time-is-money-{zh,ja,en}.pdf` look like the exact print twin of the web reader (matching Kami `long-doc.html`):
- `@page { size: A4; margin: 20mm 22mm 22mm 22mm; background: #f5f4ed; }` (`@page :first` clears running headers/footers).
- In `build_pdfs.py`, embed `@font-face` for `TsangerJinKai02` pointing to local `file:///Users/abc/.gemini/config/skills/kami/assets/fonts/TsangerJinKai02-W04.ttf` (400) and `W05.ttf` (500) so `zh` PDF uses Kami's exact serif typeface offline!
- **Cover Page**: Kami `.cover` layout (`min-height: 245mm; display: flex; flex-direction: column; justify-content: space-between;`), eyebrow with `9pt × 1.5pt` `#1B365D` accent dash, `30pt` near-black `#141413` title, olive subtitle, bottom metadata block (`金村圭介（キム） · 2012–2026 · Anneheartrecord`).
- **Page 2 Colophon**: Permission quote + non-commercial statement + dedicated `.callout` box inviting readers to Star the GitHub repo (`https://github.com/anneheartrecord/time-is-money-fire`).
- **TOC & Body**: Dotted-leader Kami TOC listing Volumes -> Thematic Chapters -> `§` sections; Prologue (`.exec-summary` TL;DR + Compiler's Preface + SVG Wealth Chart + Milestone Table); Volumes I–V organized by Thematic Chapters (`h2` with `2.5pt solid #1B365D` left rail) -> `§` sections (`h3` + date + FC2 link + prose); Appendix `vol-6`; and a final **Back-Matter GitHub `★ Star` Callout** at the end of the book.

---

## 4. Tests & Verification (`scripts/verify_site_and_pdfs.py`, `scripts/test_site_build.py`)
Update both scripts:
- `test_site_build.py`: verify `vol-1.html` contains ALL 18 chapters inline, `entry-3.html` is a redirect stub to `vol-1.html#entry-3`, `index.html` contains Compiler's Preface & GitHub Star link, zero root-relative paths, and `build_pdfs.py --html-only` includes `TsangerJinKai02`, `Compiler's Preface` / `编译者序`, and GitHub Star URL.
- `verify_site_and_pdfs.py`:
  - Serves `docs/` under `/time-is-money-fire/` at `1440x900` (desktop) and `390x844` (mobile) across `zh`, `ja`, `en`.
  - Verifies `vol-1.html` renders all 18 chapter sections continuously, tests `⌘K` search modal, tests mobile TOC drawer open/close, tests language switcher (`zh` <-> `ja` <-> `en`), verifies GitHub Star links, asserts 0 console/page errors, 0 HTTP `>= 400`, 0 horizontal overflow (`scrollWidth <= innerWidth`).
  - Captures `docs/assets/preview-desktop.png`, `docs/assets/preview-volume.png` (scroll to `vol-1.html` Chapter 1), `docs/assets/preview-chart.png`, and `docs/assets/preview-mobile.png`.
  - Validates all 3 PDFs (`%PDF-`, `< 45 MB`, `/Outlines` bookmarks).

Run offline: `python3 -m unittest scripts/test_step1.py scripts/test_site_build.py` and `python3 scripts/build_site.py` and `python3 scripts/build_pdfs.py --html-only` and `node --check docs/assets/app.js`.
