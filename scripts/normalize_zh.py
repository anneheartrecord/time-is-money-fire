"""Normalize Chinese prose and Markdown in local JSON content."""

import argparse
import re
from pathlib import Path

if __package__:
    from .scrape_fc2 import ROOT, atomic_write_json, read_json
else:
    from scrape_fc2 import ROOT, atomic_write_json, read_json


PUNCTUATION = str.maketrans({
    ",": "，", ".": "。", ":": "：", ";": "；", "!": "！", "?": "？", "(": "（", ")": "）",
    "「": None, "」": None,
})
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
PROTECTED = re.compile(
    r"(?P<code>(?<!`)(?P<ticks>`+)(?!`)[\s\S]*?(?<!`)(?P=ticks)(?!`))"
    r"|(?<=\])\((?:\\.|[^()\\\n]|\([^()\n]*\))*\)"
    r"|https?://(?:[^\s<>()`*\[\]，。！？；：、（）「」“”]|\([^\s()]*\))+(?<![,.!?;:])"
    r"|(?m:^(?P<ordered_marker>[ \t]*\d+)\.(?=[ \t]))"
    r"|\bTL;DR\b"
    r"|(?P<number>\d+(?:[.:,，]\d+)*)(?P<yen_unit>万日元)?"
)
BOLD = re.compile(r"(?<![\\*])\*\*([^*\n]+)\*\*(?!\*)")
CHINESE_NEIGHBOR = re.compile(r"[\u3400-\u9fff\uf900-\ufaff，。！？；：、（）《》〈〉“”‘’…,.!?;:()]")
LIST_ITEM = re.compile(r"^(?P<indent>[ \t]*)(?:-|\d+[.])[ \t]+\S")
COLON_END = re.compile(r"：(\*\*|__)?[ \t]*$")


def normalize_prose(markdown):
    protected = []

    def preserve(match):
        if match["ordered_marker"] is not None:
            return match["ordered_marker"] + "\x01"
        value = match[0]
        if match["number"] is not None:
            value = match["number"].replace("，", ",")
            if match["yen_unit"]:
                value += " 万日元"
        index = len(protected)
        protected.append(value)
        return f"\x00{index}\x00"

    markdown = PROTECTED.sub(preserve, markdown)
    markdown = markdown.translate(PUNCTUATION).replace("——", "，")
    # List markers are structural punctuation and survive the prose conversion.
    markdown = re.sub(r"(?m)^([ \t]*\d+)\x01", r"\1.", markdown)

    def bold(match):
        start, end = match.span()
        left = " " if start and CHINESE_NEIGHBOR.fullmatch(markdown[start - 1]) else ""
        right = " " if end < len(markdown) and CHINESE_NEIGHBOR.fullmatch(markdown[end]) else ""
        return left + "**" + match[1].strip() + "**" + right

    markdown = BOLD.sub(bold, markdown)
    lines = []
    list_indents = set()
    previous = ""
    for line in markdown.splitlines(keepends=True):
        item = LIST_ITEM.match(line)
        if item:
            indent = len(item["indent"].expandtabs(4))
            if previous.strip() and (COLON_END.search(previous.rstrip("\r\n")) or indent in list_indents):
                lines.append("\r\n" if previous.endswith("\r\n") else "\n")
            list_indents = {level for level in list_indents if level <= indent}
            list_indents.add(indent)
        elif line.strip() and not line.startswith((" ", "\t")):
            list_indents.clear()
        lines.append(line)
        previous = line
    return re.sub(r"\x00(\d+)\x00", lambda match: protected[int(match[1])], "".join(lines))


def normalize_markdown(markdown):
    output = []
    prose = []
    fence = None
    for line in markdown.splitlines(keepends=True):
        match = FENCE.match(line)
        if fence:
            output.append(line)
            if (
                match and match[1][0] == fence[0] and len(match[1]) >= len(fence)
                and not match[2].strip()
            ):
                fence = None
        elif match and not (match[1][0] == "`" and "`" in match[2]):
            output.append(normalize_prose("".join(prose)))
            prose.clear()
            fence = match[1]
            output.append(line)
        else:
            prose.append(line)
    output.append(normalize_prose("".join(prose)))
    return "".join(output)


def normalize_json(value):
    if isinstance(value, str):
        return normalize_markdown(value)
    if isinstance(value, list):
        return [normalize_json(item) for item in value]
    if isinstance(value, dict):
        return {key: normalize_json(item) for key, item in value.items()}
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--content-dir", type=Path, default=ROOT / "content")
    args = parser.parse_args()
    paths = sorted((args.content_dir / "zh" / "entries").glob("*.json"))
    paths.append(args.content_dir / "editorial" / "zh.json")
    changed = 0
    for path in paths:
        original = read_json(path)
        normalized = normalize_json(original)
        if normalized != original:
            atomic_write_json(path, normalized)
            changed += 1
    print(f"Normalized {changed}/{len(paths)} Chinese JSON files.")


if __name__ == "__main__":
    main()
