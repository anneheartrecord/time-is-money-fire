# Translation Batch 06 (Entries: 12, 2072, 2491, 2599, 3050, 5056, 3264, 5136, 4410, 5948, 5615)

Working directory: `/Users/abc/Anneheartrecord/sideProjects/time-is-money-fire`
CRITICAL: Do NOT make any network requests. Translate ONLY your assigned 11 entries listed below.

## Instructions
1. Read `data/book/glossary.json` for canonical Japanese -> Chinese / English terminology.
2. Read each assigned Japanese entry JSON in `content/ja/entries/<id>.json`:
- content/ja/entries/12.json -> content/zh/entries/12.json AND content/en/entries/12.json
- content/ja/entries/2072.json -> content/zh/entries/2072.json AND content/en/entries/2072.json
- content/ja/entries/2491.json -> content/zh/entries/2491.json AND content/en/entries/2491.json
- content/ja/entries/2599.json -> content/zh/entries/2599.json AND content/en/entries/2599.json
- content/ja/entries/3050.json -> content/zh/entries/3050.json AND content/en/entries/3050.json
- content/ja/entries/5056.json -> content/zh/entries/5056.json AND content/en/entries/5056.json
- content/ja/entries/3264.json -> content/zh/entries/3264.json AND content/en/entries/3264.json
- content/ja/entries/5136.json -> content/zh/entries/5136.json AND content/en/entries/5136.json
- content/ja/entries/4410.json -> content/zh/entries/4410.json AND content/en/entries/4410.json
- content/ja/entries/5948.json -> content/zh/entries/5948.json AND content/en/entries/5948.json
- content/ja/entries/5615.json -> content/zh/entries/5615.json AND content/en/entries/5615.json
3. For each ID, write:
   - `content/zh/entries/<id>.json`
   - `content/en/entries/<id>.json`
   Each JSON must preserve keys `id`, `date`, `year_month`, `category`, `url` verbatim, and provide translated `title`, `summary` (1-2 concise sentences), and `body_md`.
4. **Faithfulness & Completeness**:
   - Translate the **ENTIRE** `body_md` completely without summarizing, skipping, or truncating paragraphs!
   - If `body_md` ends with `### 著者コメント返信`, translate that section too as `### 作者评论区答疑` (in `zh`) and `### Author's Comment Replies` (in `en`).
   - Preserve every single number, yen figure (e.g. `万日元` in ZH; `万円` or `10,000 yen` / `million yen` in EN), percentage, and date accurately.
5. **Chinese (`zh`) Style & Formatting Rules (Mandatory)**:
   - Natural, authentic first-person Chinese prose (retaining the author's candid, practical, self-deprecating salaryman/FIRE tone, never stiff translationese).
   - Full-width Chinese punctuation ONLY (`，。：；！？《》“”` — never half-width `, . : ; ! ? " ' ( )` outside URLs, code, or numbers).
   - NEVER use `「」` corner brackets (use plain text or `**加粗**` or `“”` for strict speech quotes) and NEVER use `——` em-dashes.
   - Any sentence ending with `：` that introduces a list MUST have a blank line before the first list item, and a blank line between list items.
   - Leave a half-width space outside `**bold**` when adjacent to Chinese text/punctuation, and NEVER put spaces inside `**...**`.
6. When done, run `python3 -c "import json; [json.load(open(f'content/{l}/entries/{i}.json')) for l in ('zh','en') for i in [12, 2072, 2491, 2599, 3050, 5056, 3264, 5136, 4410, 5948, 5615]]"` to confirm all 22 JSON files are valid.
