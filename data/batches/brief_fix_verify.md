# Task: Refine `scripts/verify_translations.py` & Fix Any Genuine Numeric Omissions

Working directory: `/Users/abc/Anneheartrecord/sideProjects/time-is-money-fire`
CRITICAL: Do NOT make any network requests.

## 1. Update `scripts/verify_translations.py`
Fix the following false-positive parser edge cases in `figures()` / `missing_figures()`:
1. **Before `unicodedata.normalize("NFKC", text)`**:
   - Replace circled numbers `[\u2460-\u2473\u3251-\u325f\u32b1-\u32bf\u2776-\u277f]` with `" "` so `②７５歳` does NOT concatenate into `275` and `①2018` does NOT become `12018`.
   - Strip numbered list prefixes at line starts (`(?m)^[ \t>*#-]*[０-９0-9]+[．.)][ \t]*`) BEFORE NFKC so `６７．１年間` becomes `１年間` instead of decimal `67.1`.
2. Remove bare leading-dot `|\.[0-9]+` from `DIGITS` so `No.1` / `No．１` does NOT parse as `.1`.
3. Add `兆`, `万亿`, `萬億`, `trillion\b` (`1_000_000_000_000`) to `SCALE` and `SCALES` (so `1020兆円` == `1020 万亿日元` == `1,020 trillion yen`).
4. In `translation` normalization (before extracting `available` figures in `missing_figures()`):
   - Normalize English month names (`January`..`December` -> `1`..`12`) so `November`/`December` match `11月`/`12月`.
   - Normalize English written numbers (`ten`, `eleven`, `twelve`, `thirteen`..`nineteen`, `twenty`..`ninety`, including hyphenated/space compounds like `twenty-five` -> `25`, `seventy million` -> `70 million`, `ten million` -> `10 million`, `two hundred` -> `200`, etc.).
   - Normalize Chinese decade/age numerals (`三十` -> `30`, `三十五六` -> `35 36`, `十五` -> `15`, `二十` -> `20`, etc.).
   - Normalize `半` in `15年半` / `15.5` if needed.

## 2. Run Verification & Fix Any Genuine Omissions
Run `python3 scripts/verify_translations.py`!
If ANY entry still reports a genuine missing figure (or any formatting/length issue), inspect `content/ja/entries/<id>.json` vs `zh`/`en` and fix the actual translation file(s), then re-run `python3 scripts/normalize_zh.py`.

## 3. Add Regression Tests in `scripts/test_step1.py`
Add unit tests for circled numbers (`②７５歳`), list prefixes (`６７．１年間`), `No.1`, `1020兆円`, and English written numbers (`Seventy million yen`, `November`).

Run:
1. `python3 -m unittest scripts/test_step1.py`
2. `python3 scripts/normalize_zh.py`
3. `python3 scripts/verify_translations.py`
All three MUST exit `0`.
