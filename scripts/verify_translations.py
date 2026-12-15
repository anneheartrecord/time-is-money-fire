"""Check book translations for missing content, figures, and Chinese punctuation."""

import argparse
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

if __package__:
    from .reader_content import strip_reader_qa
    from .scrape_fc2 import MANIFEST_PATH, ROOT, read_json
else:
    from reader_content import strip_reader_qa
    from scrape_fc2 import MANIFEST_PATH, ROOT, read_json


DIGITS = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?"
PERCENT = r"%|per[ -]?cent\b|percentage points?\b|[个個]?百分点"
YEN = r"日[元圆圓]|円|yen\b|jpy\b"
SCALE = r"万亿|萬億|兆|億|亿|万|萬|man(?:[ -]*yen\b)?|thousand\b|million\b|billion\b|trillion\b"
FIGURE = re.compile(
    rf"(?P<prefix>百分之|[¥￥]|jpy[ \t]*)?"
    rf"(?P<number>{DIGITS})"
    rf"(?:[ \t]*[多餘余幾几]?[ \t]*(?P<scale>{SCALE}))?"
    rf"(?:[ \t]*(?P<unit>{PERCENT}|{YEN}))?",
    re.IGNORECASE,
)
EAST_ASIAN_COMPOUND = re.compile(
    rf"(?P<major>{DIGITS})[ \t]*[億亿][ \t]*(?P<minor>{DIGITS})[ \t]*[万萬](?:[ \t]*(?:{YEN}))?",
    re.IGNORECASE,
)
SCALES = {
    "億": 100_000_000, "亿": 100_000_000, "万": 10_000, "萬": 10_000,
    "man": 10_000, "thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000,
    "兆": 1_000_000_000_000, "万亿": 1_000_000_000_000, "萬億": 1_000_000_000_000,
    "trillion": 1_000_000_000_000,
}
CIRCLED_NUMBERS = re.compile(r"[\u2460-\u2473\u3251-\u325f\u32b1-\u32bf\u2776-\u277f]")
# Preserve decimals written with ASCII dots or full-width decimals with explicit amount units.
LIST_PREFIX = re.compile(
    r"(?m)^[ \t>*#-]*[０-９0-9]+"
    r"(?:\.(?![０-９0-9])|\)|．(?![０-９0-9]+[ \t]*(?:万|萬|億|亿|兆|円|日[元圆圓]|[%％倍])))[ \t]*"
)
LINK = re.compile(r"!?\[([^\]\n]*)\]\((?:[^()\n]|\([^()\n]*\))*\)")
URL = re.compile(r"https?://[^\s<>\[\]，。！？；：、]+")
FORBIDDEN = ("「", "」", "——")

MONTH_VALUES = {
    month: value for value, month in enumerate(
        "january february march april may june july august september october november december".split(), 1
    )
}
ENGLISH_MONTH = re.compile(
    rf"\b(?:{'|'.join(month for month in MONTH_VALUES if month != 'may')}|(?-i:May))\b",
    re.IGNORECASE,
)
SMALL_NUMBER_VALUES = {
    word: value for value, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen".split()
    )
}
TENS_VALUES = {
    word: value * 10 for value, word in enumerate(
        "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2
    )
} | {
    word: value * 10 for value, word in enumerate(
        "twenties thirties forties fifties sixties seventies eighties nineties".split(), 2
    )
}
ONE_TO_NINE = "|".join(list(SMALL_NUMBER_VALUES)[1:10])
UNDER_HUNDRED = (
    rf"(?:{'|'.join(TENS_VALUES)})(?:[ -](?:{ONE_TO_NINE}))?"
    rf"|{'|'.join(SMALL_NUMBER_VALUES)}"
)
ENGLISH_NUMBER = re.compile(
    rf"\b(?:(?P<hundreds>{ONE_TO_NINE})[ -]hundred(?:[ -](?:and[ \t]+)?(?P<remainder>{UNDER_HUNDRED}))?"
    rf"|(?P<small>{UNDER_HUNDRED}))\b",
    re.IGNORECASE,
)
CHINESE_DIGITS = "零一二三四五六七八九"
CHINESE_TENS = re.compile(
    rf"(?P<tens>[{CHINESE_DIGITS[1:]}])?十(?P<ones>[{CHINESE_DIGITS[1:]}])?"
    rf"(?P<next_ones>[{CHINESE_DIGITS[1:]}])?"
)
HALF_YEAR = re.compile(
    r"(?<![0-9.])(?P<years>[0-9]+)[ \t]*年[ \t]*半(?!退)"
    r"|\b(?:(?P<english_years>[0-9]+)[ \t-]+and[ \t-]+a[ \t-]+half[ \t-]+years?\b|(?:a|1|first) year and a half\b)",
    re.IGNORECASE,
)
AFTERNOON = re.compile(
    r"\b(?P<english>1[0-2]|[1-9])(?P<minutes>:[0-5][0-9])?[ \t]*p\.?m\.?(?![a-z])"
    r"|(?:下午|午後|晚上|夜)[ \t]*(?P<east_asian>1[0-2]|[1-9])[ \t]*[点點時时]",
    re.IGNORECASE,
)
SALARY_YEAR = re.compile(
    rf"(?m)^[ \t>*#-]*(?:(?P<short_year>[0-9]{{2}})[ \t]*年|(?P<full_year>[0-9]{{4}})(?:[ \t]*年)?)"
    rf"(?:[ \t]*\([^)\n]*\))?(?:[ \t]*:[ \t]*|[ \t\u3000]+)"
    rf"(?=[+−-]?{DIGITS}[ \t]*(?:{SCALE}|{YEN}|{PERCENT}))",
    re.IGNORECASE,
)
SCALED_RANGE = re.compile(
    rf"(?P<low>{DIGITS})[ \t]*(?P<separator>~|-|〜|至|到|\bto\b)[ \t]*"
    rf"(?P<high>{DIGITS})[ \t]*(?P<scale>{SCALE})(?P<unit>[ \t]*(?:{YEN}))?",
    re.IGNORECASE,
)
PERCENT_RANGE = re.compile(
    rf"(?P<low>{DIGITS})[ \t]*(?P<separator>~|-|〜|至|到|\bto\b)[ \t]*"
    rf"(?P<high>{DIGITS})[ \t]*(?P<unit>{PERCENT})",
    re.IGNORECASE,
)
SCALED_SUM = re.compile(
    rf"(?P<terms>{DIGITS}(?:[ \t]*\+[ \t]*{DIGITS})+)[ \t]*="
    rf"[ \t]*(?P<total>{DIGITS})[ \t]*(?P<scale>{SCALE})(?P<unit>[ \t]*(?:{YEN}))?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Figure:
    literal: str
    value: Decimal
    unit: str
    significant: bool


def decimal_value(number):
    return Decimal(number.replace(",", "").replace("、", ""))


def english_number_value(match):
    value = 100 * SMALL_NUMBER_VALUES[match["hundreds"].lower()] if match["hundreds"] else 0
    for word in re.split(r"[ -]", (match["remainder"] or match["small"] or "").lower()):
        value += TENS_VALUES.get(word, 0) + SMALL_NUMBER_VALUES.get(word, 0)
    return str(value)


def chinese_tens_value(match):
    tens = 10 * CHINESE_DIGITS.index(match["tens"] or "一")
    value = tens + CHINESE_DIGITS.index(match["ones"] or "零")
    if match["next_ones"]:
        return f"{value} {tens + CHINESE_DIGITS.index(match['next_ones'])}"
    return str(value)


def scaled_range(match):
    if decimal_value(match["low"]) > decimal_value(match["high"]):
        return match[0]
    suffix = match["scale"] + (match["unit"] or "")
    return f"{match['low']} {suffix} {match['separator']} {match['high']} {suffix}"


def scaled_sum(match):
    terms = [term.strip() for term in match["terms"].split("+")]
    if sum(map(decimal_value, terms)) != decimal_value(match["total"]):
        return match[0]
    suffix = match["scale"] + (match["unit"] or "")
    return " + ".join(f"{term} {suffix}" for term in [*terms, match["total"]])


def figures(markdown, *, normalize_words=False):
    text = LINK.sub(r"\1", markdown)
    text = URL.sub(" ", text)
    text = LIST_PREFIX.sub("", CIRCLED_NUMBERS.sub(" ", text))
    text = unicodedata.normalize("NFKC", text).replace("**", "").replace("__", "")
    text = text.translate(str.maketrans("‐‑–−", "----"))
    if normalize_words:
        text = ENGLISH_MONTH.sub(lambda match: str(MONTH_VALUES[match[0].lower()]), text)
        text = ENGLISH_NUMBER.sub(english_number_value, text)
        text = re.sub(r"\b(?:a|1) tenth\b", "1/10", text, flags=re.IGNORECASE)
        text = re.sub(
            r"([二三四五六七八])([三四五六七八九])十",
            lambda m: f"{CHINESE_DIGITS.index(m[1]) * 10} {CHINESE_DIGITS.index(m[2]) * 10}",
            text,
        )
        text = CHINESE_TENS.sub(chinese_tens_value, text)
    text = AFTERNOON.sub(
        lambda match: f"{int(match['english'] or match['east_asian']) % 12 + 12}{match['minutes'] or ''}",
        text,
    )
    text = HALF_YEAR.sub(lambda match: f"{match['years'] or match['english_years'] or '1'}.5年", text)
    text = SCALED_RANGE.sub(scaled_range, text)
    text = PERCENT_RANGE.sub(
        lambda m: (
            m[0] if decimal_value(m["low"]) > decimal_value(m["high"])
            else f"{m['low']}{m['unit']} {m['separator']} {m['high']}{m['unit']}"
        ),
        text,
    )
    text = SCALED_SUM.sub(scaled_sum, text)

    for match in SALARY_YEAR.finditer(text):
        year = match["short_year"] or match["full_year"]
        suffix = decimal_value(year[-2:])
        yield Figure(year, suffix, "short_year", bool(match["short_year"]) and suffix >= 10)
    text = SALARY_YEAR.sub(
        lambda match: match[0][match.end("short_year") - match.start():] if match["short_year"] else match[0],
        text,
    )

    for match in EAST_ASIAN_COMPOUND.finditer(text):
        value = decimal_value(match["major"]) * 100_000_000 + decimal_value(match["minor"]) * 10_000
        yield Figure(match[0], value, "yen", True)
    text = EAST_ASIAN_COMPOUND.sub(" ", text)

    for match in FIGURE.finditer(text):
        raw = match["number"]
        value = decimal_value(raw)
        prefix = (match["prefix"] or "").strip().lower()
        scale = (match["scale"] or "").lower()
        unit_text = match["unit"] or ""
        unit = "number"
        if prefix == "百分之" or re.fullmatch(PERCENT, unit_text, flags=re.IGNORECASE):
            unit = "percent"
        elif prefix or unit_text or scale.startswith("man"):
            unit = "yen"
        elif scale:
            unit = "scaled"
        significant = value >= 10 or "." in raw or unit == "percent"
        if scale:
            value *= SCALES["man" if scale.startswith("man") else scale]
        yield Figure(match[0], value, unit, significant)


def missing_figures(source, translation):
    available = {(figure.value, figure.unit) for figure in figures(translation, normalize_words=True)}
    equivalents = {
        "percent": {"percent"},
        "yen": {"yen", "scaled", "number"},
        "scaled": {"yen", "scaled", "number"},
        "number": {"number", "scaled", "yen"},
        "short_year": {"short_year"},
    }
    missing = {}
    for figure in figures(source):
        if figure.significant and not any(
            (figure.value, unit) in available for unit in equivalents[figure.unit]
        ):
            missing.setdefault((figure.value, figure.unit), figure.literal)
    return list(missing.values())


def load_entry(content_dir, language, entry_id):
    path = content_dir / language / "entries" / f"{entry_id}.json"
    try:
        entry = read_json(path)
    except FileNotFoundError:
        return None, f"{language} missing file"
    except (OSError, ValueError) as error:
        return None, f"{language} invalid JSON: {error}"
    if not isinstance(entry, dict):
        return None, f"{language} expected a JSON object"
    empty = [
        key for key in ("title", "summary", "body_md")
        if not isinstance(entry.get(key), str) or not entry[key].strip()
    ]
    return entry, f"{language} empty or invalid fields: {', '.join(empty)}" if empty else None


def verify(manifest, content_dir):
    for chapter in manifest:
        entry_id = chapter["id"]
        bodies = {}
        for language in ("ja", "zh", "en"):
            entry, error = load_entry(content_dir, language, entry_id)
            if error:
                yield f"ID {entry_id} {error}"
            if entry and isinstance(entry.get("body_md"), str) and entry["body_md"].strip():
                bodies[language] = strip_reader_qa(entry["body_md"])

        forbidden = [mark for mark in FORBIDDEN if mark in bodies.get("zh", "")]
        if forbidden:
            yield f"ID {entry_id} zh forbidden punctuation: {' '.join(forbidden)}"
        if "ja" not in bodies:
            continue
        source = bodies["ja"]
        for language, minimum in (("zh", 0.35), ("en", 0.5)):
            if language not in bodies:
                continue
            body = bodies[language]
            ratio = len(body) / len(source)
            if len(source) >= 100 and ratio < minimum:
                yield f"ID {entry_id} {language} body length ratio {ratio:.1%} below {minimum:.0%}"
            if missing := missing_figures(source, body):
                yield f"ID {entry_id} {language} missing figures: {', '.join(missing)}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    parser.add_argument("--content-dir", type=Path, default=ROOT / "content")
    args = parser.parse_args()
    try:
        manifest = read_json(args.manifest)
        errors = list(verify(manifest, args.content_dir))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Translation verification failed: {error}\n")
    for error in errors:
        print(error)
    if errors:
        print(f"Translation verification failed with {len(errors)} diagnostics.")
        return 1
    print(f"Verified Japanese, Chinese, and English for {len(manifest)} entries.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
