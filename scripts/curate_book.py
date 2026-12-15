"""Select the seven book volumes from the local FC2 archive index."""

import argparse
import re
import unicodedata
from collections import Counter
from pathlib import Path

if __package__:
    from .scrape_fc2 import MANIFEST_PATH, RAW_DIR, atomic_write_json, read_json, report_month, year_month
else:
    from scrape_fc2 import MANIFEST_PATH, RAW_DIR, atomic_write_json, read_json, report_month, year_month


PINS = (
    (1, 4, 4678),
    (3, 9, 12),
    (2558, 2568, 2579, 2580, 2582, 2583, 2586, 2590, 2596, 2599, 2603, 2609, 2613),
    (3854, 5056, 4755, 3443, 4913),
    (2796, 2812, 2826, 2830, 3243, 3264, 3838, 4009, 4936, 5260),
    (4120, 4191, 4714, 5943, 5948, 5949),
)
EXPANSION_PINS = (
    (2959, 2961, 2962, 4128),
    (8, 16, 290, 291, 293, 724, 731, 1131, 1183, 1347, 1495, 1599, 1645, 1681, 1913, 1968, 2058, 2220),
    (2400, 2432, 2435, 2445, 2472, 2512, 2515, 2520, 2529, 2546, 2617, 2621, 2623, 2665, 2689, 2715),
    (2876, 2895, 2913, 2972, 3131, 3225, 3417, 3454, 3999, 4006, 4068, 4084, 4295, 4530, 5035, 5477, 5601, 5844),
    (2719, 2874, 3013, 3017, 3188, 3310, 3537, 3856, 3884, 3993, 4187, 4188, 4556, 4600, 4723, 5112, 5155, 5682, 5830, 5884),
    (4119, 4278, 4314, 4348, 4493, 4592, 4898, 5051, 5172, 5474, 5556, 5667),
)
VOLUME_SIZES = (7, 36, 34, 38, 42, 29, 14)
APPENDIX_YEARS = tuple(range(2012, 2026))
ACCUMULATION = {"仕事", "社労士", "節約", "目標", "給与"}
RETIREMENT = {"早期セミリタイア", "資産管理", "仕事", "資産状況"}
MONEY = {"お金についての考え方", "投資", "資産管理", "個別株"}
POST_FIRE = {"副業", "Q＆A", "札幌", "仙台", "大阪", "神戸"}
SECOND_HALF = {"資産管理", "読書感想文", "早期セミリタイア", "お金についての考え方"}
TRIVIAL = re.compile(r"^(?:今日|本日|昨日)の(?:晩ご[飯は]ん?|夕[食飯]|ご[飯は]ん?|朝食|昼食)|ただでお菓子")
ROUTINE_INVESTMENT = re.compile(r"積立投資$|^無リスク資産投資[（(]|^\d{4}年決算$")
RETIREMENT_CUES = re.compile(r"セミリタイア|退職|辞め|辞職|資金|目標額|生活費|無リスク")
SECOND_HALF_CUES = re.compile(r"ゼロで死ぬ|die with zero|リタイア|支出|年金", re.IGNORECASE)
SECOND_HALF_FOCUS = re.compile(r"ゼロで死ぬ|die with zero|完全リタイア|支出|年金|取り崩し", re.IGNORECASE)
MONTHLY_ASSET_TITLE = re.compile(r"(?:資産状況.*12月|12月.*資産状況)")


def score(entry):
    # Early archive cards often have no comment count or excerpt.
    return (entry["comment_count"], entry["id"])


def posted_year(entry):
    month = year_month(entry["date"])
    return int(month[:4]) if month else 0


def title_text(entry):
    return unicodedata.normalize("NFKC", entry["title"])


def matches_topic(pattern, entry):
    return bool(pattern.search(title_text(entry) + " " + entry.get("excerpt", "")))


def appendix_entries(entries):
    december = {}
    for entry in entries:
        if entry["category"] != "資産状況":
            continue
        month = report_month(entry, include_year_end=True)
        if month and month.endswith("-12"):
            december.setdefault(int(month[:4]), []).append(entry)
    missing = set(APPENDIX_YEARS) - december.keys()
    if missing:
        raise ValueError(f"Missing December asset reports for {', '.join(map(str, sorted(missing)))}")
    return [
        max(december[year], key=lambda entry: (bool(MONTHLY_ASSET_TITLE.search(title_text(entry))), score(entry)))
        for year in APPENDIX_YEARS
    ]


def curate(entries):
    by_id = {entry["id"]: entry for entry in entries}
    pinned = [entry_id for volume in PINS for entry_id in volume]
    expansion = [entry_id for volume in EXPANSION_PINS for entry_id in volume]
    missing = sorted((set(pinned) | set(expansion)) - by_id.keys())
    if missing:
        raise ValueError(f"Pinned IDs missing from archive index: {', '.join(map(str, missing))}")
    appendix = appendix_entries(by_id.values())
    reserved = pinned + expansion + [entry["id"] for entry in appendix]
    if len(set(reserved)) != len(reserved):
        raise ValueError("Duplicate ID among pinned entries and appendix milestones")
    used = set(reserved)
    volumes = [[by_id[entry_id] for entry_id in ids] for ids in PINS] + [appendix]

    def candidates(categories, first_year, last_year):
        return [
            entry for entry in by_id.values()
            if entry["id"] not in used and entry["category"] in categories
            and first_year <= posted_year(entry) <= last_year
            and len(title_text(entry).strip()) >= 5 and not TRIVIAL.search(title_text(entry))
        ]

    def add(volume_id, pool, *, diversity=None, rank=score, limit=None):
        volume = volumes[volume_id]
        target = VOLUME_SIZES[volume_id] - (len(EXPANSION_PINS[volume_id]) if volume_id < len(EXPANSION_PINS) else 0)
        count = target - len(volume) if limit is None else limit
        if len(pool) < count:
            raise ValueError(f"vol-{volume_id} needs {count} more candidates, found {len(pool)}")
        tallies = Counter()
        for _ in range(count):
            entry = max(pool, key=lambda item: (-tallies[diversity(item)], rank(item)) if diversity else rank(item))
            pool.remove(entry)
            used.add(entry["id"])
            volume.append(entry)
            if diversity:
                tallies[diversity(entry)] += 1

    # Reserve one late-accumulation asset report in each of the Year 8 candidate years.
    for year in (2016, 2017):
        add(1, candidates({"資産状況"}, year, year), limit=1)
    add(1, candidates(ACCUMULATION, 2012, 2017), diversity=posted_year, rank=lambda entry: (
        entry["comment_count"],
        -sum(chapter["category"] == entry["category"] for chapter in volumes[1]),
        entry["id"],
    ))
    add(2, candidates(RETIREMENT, 2017, 2017), rank=lambda entry: (
        matches_topic(RETIREMENT_CUES, entry), score(entry),
    ))
    add(3, [
        entry for entry in candidates(MONEY, 2013, 2026)
        if not ROUTINE_INVESTMENT.search(title_text(entry))
    ], diversity=posted_year)
    add(4, candidates(POST_FIRE, 2018, 2026), diversity=lambda entry: entry["category"])
    add(5, candidates(SECOND_HALF, 2022, 2026), rank=lambda entry: (
        matches_topic(SECOND_HALF_FOCUS, entry), matches_topic(SECOND_HALF_CUES, entry), score(entry),
    ))
    for volume_id, extra_ids in enumerate(EXPANSION_PINS):
        volumes[volume_id].extend(by_id[entry_id] for entry_id in extra_ids)

    # Keep the prologue in its requested reading order. Arrange the other volumes chronologically.
    def chronology(entry):
        date = entry["date"]
        return (date[:10].replace("/", "-"), entry["id"])

    return [
        {
            "id": entry["id"], "volume_id": f"vol-{volume_id}", "order": order,
            **{key: entry[key] for key in ("title", "date", "category", "comment_count", "url")},
        }
        for volume_id, volume in enumerate(volumes)
        for order, entry in enumerate(sorted(volume, key=chronology) if volume_id else volume, start=1)
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=RAW_DIR / "index.json")
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    args = parser.parse_args()
    try:
        manifest = curate(read_json(args.index))
        atomic_write_json(args.manifest, manifest)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Book curation failed: {error}\n")
    print(f"Curated {len(manifest)} unique entries across {len(VOLUME_SIZES)} volumes.")


if __name__ == "__main__":
    main()
