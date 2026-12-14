# Translation Batch 05 (Entries: 9, 2067, 2474, 2596, 2829, 4913, 3243, 4936, 4220, 5722, 5241)

Working directory: `/Users/abc/Anneheartrecord/sideProjects/time-is-money-fire`
CRITICAL: Do NOT make any network requests. Translate ONLY your assigned 11 entries listed below.

## Instructions
1. Read `data/book/glossary.json` for canonical Japanese -> Chinese / English terminology.
2. Read each assigned Japanese entry JSON in `content/ja/entries/<id>.json`:
- content/ja/entries/9.json -> content/zh/entries/9.json AND content/en/entries/9.json
- content/ja/entries/2067.json -> content/zh/entries/2067.json AND content/en/entries/2067.json
- content/ja/entries/2474.json -> content/zh/entries/2474.json AND content/en/entries/2474.json
- content/ja/entries/2596.json -> content/zh/entries/2596.json AND content/en/entries/2596.json
- content/ja/entries/2829.json -> content/zh/entries/2829.json AND content/en/entries/2829.json
- content/ja/entries/4913.json -> content/zh/entries/4913.json AND content/en/entries/4913.json
- content/ja/entries/3243.json -> content/zh/entries/3243.json AND content/en/entries/3243.json
- content/ja/entries/4936.json -> content/zh/entries/4936.json AND content/en/entries/4936.json
- content/ja/entries/4220.json -> content/zh/entries/4220.json AND content/en/entries/4220.json
- content/ja/entries/5722.json -> content/zh/entries/5722.json AND content/en/entries/5722.json
- content/ja/entries/5241.json -> content/zh/entries/5241.json AND content/en/entries/5241.json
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
6. When done, run `python3 -c "import json; [json.load(open(f'content/{l}/entries/{i}.json')) for l in ('zh','en') for i in [9, 2067, 2474, 2596, 2829, 4913, 3243, 4936, 4220, 5722, 5241]]"` to confirm all 22 JSON files are valid.
