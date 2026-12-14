"""Extract monthly figures and annual snapshots from the scraped FC2 posts."""

import argparse
import re
import sys
from pathlib import Path

if __package__:
    from .scrape_fc2 import LEDGER_CATEGORIES, LEDGER_YEARS, RAW_DIR, ROOT, atomic_write_json, read_json, report_month
else:
    from scrape_fc2 import LEDGER_CATEGORIES, LEDGER_YEARS, RAW_DIR, ROOT, atomic_write_json, read_json, report_month


LEDGER_DIR = ROOT / "data" / "ledger"
TRANSLATION = str.maketrans(
    "０１２３４５６７８９，、．＋－−▲△％：／　",
    "0123456789,,.+----%:/ ",
)
NUMBER = r"[+-]?[ \t]*\d+(?:\.\d+)?"
AMOUNT = (
    rf"(?:(?P<oku>{NUMBER})\s*億"
    rf"(?:[ \t]*(?P<remainder>\d+(?:\.\d+)?)[ \t]*万)?[ \t]*円?(?![ \t]*\d)"
    rf"|(?P<value>{NUMBER})\s*(?P<unit>万(?:[ \t]*円)?|円)(?![\d人件口株]))"
)
PERCENT = rf"(?P<value>{NUMBER})\s*%"
# Allow Japanese particles, line breaks, and adjacent Markdown table cells.
SEPARATOR = r"[ \t\n:|,=]*(?:(?:は|が|で)[ \t\n:|,=]*)?"
ASSET_LABELS = {
    "total_assets_man": (
        r"総資産(?:額)?(?:[（(]税引き前[）)])?",
        r"(?<!リスク)(?<!安全)(?<!危険)資産(?:の)?(?:合計|総額|残高)",
    ),
    "after_tax_assets_man": (
        r"税引き?後(?:の)?(?:総資産(?:額)?|資産(?:額|合計|総額)?)?",
        r"(?:総資産|資産合計)\s*[（(]税引き?後[）)]",
    ),
    "risk_assets_man": (r"(?<!無)(?<!非)リスク資産(?:の)?(?:額|合計|総額)?",),
    "safe_assets_man": (
        r"(?:無(?:リスク|危険)|非リスク|安全)資産(?:の)?(?:額|合計|総額)?",
        r"現金(?:・預金|預金)?(?:の)?(?:額|合計|総額|残高)?",
    ),
    "monthly_diff_man": (r"前月(?:末)?(?:比|差|から)", r"前月(?:末)?より", r"対前月(?:比|差)?"),
}
RETURN_LABELS = {
    "cumulative_return_pct": (
        r"累積(?:の)?(?:リターン|収益率|騰落率|成績)?", r"通算(?:の)?(?:リターン|収益率|騰落率)?",
    ),
    "ytd_return_pct": (
        r"(?:年初来|年初(?:から|比)|年初来比|今年|本年)(?:の)?(?:リターン|収益率|騰落率|成績)?",
        r"YTD",
    ),
}
BUDGET_LABELS = {
    "monthly_income_man": (
        r"(?:今月|月間|当月)(?:の)?(?:収入|収益)(?:合計)?", r"(?:総収入|収入(?:の)?(?:合計|総額)|収入計)",
        r"収入",
    ),
    "monthly_expense_man": (
        r"(?:今月|月間|当月)(?:の)?(?:支出|出費)(?:合計)?", r"(?:総支出|支出(?:の)?(?:合計|総額)|支出計)",
        r"支出", r"出費",
    ),
}
BALANCE_LABELS = (r"(?:今月|月間|当月)(?:の)?収支(?:合計)?", r"収支(?:の)?(?:合計|総額)", r"収支")
MONTHLY_COMPARISON = re.compile(r"^.*(?:前月(?:末)?(?:比|差|から|より)|対前月).*$", re.MULTILINE)
CUMULATIVE = re.compile(r"[（(]\s*累計\s*[）)]|累計(?:は|[ \t]*\r?\n)")
BUDGET_COMPARISON = re.compile(r"[（(][ \t]*予算[^）)\n]*[）)]")
BUDGET_HEADING = re.compile(r"^[ \t]*[（(][ \t]*(収入|支出|出費|収支)[ \t]*[）)][ \t]*$", re.MULTILINE)
NET_PAY_LABEL = r"(?:給与|給料)(?:の)?(?:手取り|手取)(?:額)?"
PAY_LABEL = r"(?:給与|給料)(?:の)?(?:支給額|額|収入|所得|合計)?"
SALARY_LABELS = (NET_PAY_LABEL, r"手取り(?:給与|給料)?(?:額)?", PAY_LABEL, r"(?:総支給額|月給)")
METRIC_FIELDS = (
    "total_assets_man", "after_tax_assets_man", "risk_assets_man", "safe_assets_man",
    "cumulative_return_pct", "ytd_return_pct", "monthly_diff_man",
    "monthly_income_man", "monthly_expense_man", "monthly_balance_man",
    "ytd_income_man", "ytd_expense_man", "salary_man",
)
SOURCE_FIELDS = ("asset_entry_id", "asset_url", "asset_title", "budget_entry_id", "budget_url")


def normalize_text(text):
    """Normalize Japanese number glyphs and remove numeric grouping commas."""
    text = text.translate(TRANSLATION)
    return re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", text)


def number_value(text):
    value = float(text.replace(" ", "").replace("\t", ""))
    return int(value) if value.is_integer() else value


def labeled_pattern(label, value_pattern):
    return rf"(?:{label})(?:\s*[（(]\s*税引き前\s*[）)])?{SEPARATOR}[（(]?\s*{value_pattern}"


def labeled_value(text, labels, value_pattern):
    for label in labels:
        match = re.search(labeled_pattern(label, value_pattern), text, flags=re.IGNORECASE)
        if match:
            return match
    return None


def amount_value(match):
    if match["oku"] is not None:
        oku = number_value(match["oku"])
        remainder = number_value(match["remainder"] or "0")
        value = round(oku * 10_000 + (-remainder if match["oku"].startswith("-") else remainder), 4)
    else:
        value = number_value(match["value"])
        if match["unit"] == "円":
            value = round(value / 10_000, 4)
    return value


def labeled_amount(text, labels, *, signed_change=False, nonnegative=False):
    for label in labels:
        for match in re.finditer(labeled_pattern(label, AMOUNT), text, flags=re.IGNORECASE):
            value = amount_value(match)
            if signed_change and re.match(r"[ \t]*(?:の)?(?:減|マイナス)", text[match.end():]):
                return -abs(value)
            if not nonnegative or value >= 0:
                return value
    return None


def labeled_percent(text, labels):
    match = labeled_value(text, labels, PERCENT)
    return number_value(match["value"]) if match else None


def parse_metrics(body_md, category):
    text = normalize_text(body_md)
    text = re.sub(r"\[([^\]\n]*)\]\([^\)\n]*\)", r"\1", text)
    text = re.sub(r"\*\*|__|<br\s*/?>", lambda match: "\n" if match[0].startswith("<") else "", text)
    if category == "資産状況":
        # The phrase 税引き後の総資産 also contains the gross-assets label.
        gross_text = text
        for label in ASSET_LABELS["after_tax_assets_man"]:
            gross_text = re.sub(labeled_pattern(label, AMOUNT), "", gross_text)
        holdings_text = MONTHLY_COMPARISON.sub("", text)
        asset_texts = {
            "total_assets_man": gross_text,
            "after_tax_assets_man": text,
            "risk_assets_man": holdings_text,
            "safe_assets_man": holdings_text,
            "monthly_diff_man": text,
        }
        metrics = {
            key: labeled_amount(
                asset_texts[key],
                labels,
                signed_change=key == "monthly_diff_man",
                nonnegative=key != "monthly_diff_man",
            )
            for key, labels in ASSET_LABELS.items()
        }
        metrics.update({key: labeled_percent(text, labels) for key, labels in RETURN_LABELS.items()})
        return metrics
    if category == "収支":
        text = BUDGET_HEADING.sub(r"\1", BUDGET_COMPARISON.sub("", text))
        monthly, *cumulative = CUMULATIVE.split(text, maxsplit=1)
        metrics = {key: labeled_amount(monthly, labels) for key, labels in BUDGET_LABELS.items()}
        metrics["monthly_balance_man"] = labeled_amount(monthly, BALANCE_LABELS)
        metrics["salary_man"] = labeled_amount(monthly, (NET_PAY_LABEL, PAY_LABEL))
        if cumulative:
            metrics.update({
                key.replace("monthly_", "ytd_"): labeled_amount(cumulative[0], labels)
                for key, labels in BUDGET_LABELS.items()
            })
        return metrics
    if category == "給与":
        return {"salary_man": labeled_amount(text, SALARY_LABELS)}
    return {}


def load_posts(posts_dir):
    for path in sorted(posts_dir.glob("*.json")):
        try:
            post = read_json(path)
        except (OSError, ValueError) as error:
            print(f"Skipping {path.name}: {error}", file=sys.stderr)
            continue
        if (
            isinstance(post, dict) and post.get("category") in LEDGER_CATEGORIES
            and isinstance(post.get("body_md"), str) and post["body_md"].strip()
        ):
            yield post


def monthly_records(posts):
    grouped = {}
    for post in posts:
        month = report_month(post)
        if month is None:
            continue
        category = post["category"]
        metrics = parse_metrics(post["body_md"], category)
        # Entry IDs increase with publication order. Prefer an entry with figures
        # over an announcement and keep fields from a single source per category.
        rank = (any(value is not None for value in metrics.values()), post["id"])
        slots = grouped.setdefault(month, {})
        if category not in slots or rank > slots[category][0]:
            slots[category] = (rank, post, metrics)

    records = []
    for month, slots in sorted(grouped.items()):
        record = dict.fromkeys((*METRIC_FIELDS, *SOURCE_FIELDS))
        record = {"year_month": month, **record}
        if "資産状況" in slots:
            _, asset, metrics = slots["資産状況"]
            record.update(metrics, asset_entry_id=asset["id"], asset_url=asset["url"], asset_title=asset["title"])
        if "収支" in slots:
            _, budget, metrics = slots["収支"]
            record.update(metrics, budget_entry_id=budget["id"], budget_url=budget["url"])
        if "給与" in slots:
            _, _, metrics = slots["給与"]
            if metrics["salary_man"] is not None:
                record.update(metrics)
        records.append(record)
    return records


def milestone_note(total, previous_peak):
    if total is None:
        return None
    if previous_peak is None:
        return "初めて確認できる年次総資産"
    # Mark the first annual snapshot observed above each 1,000-man threshold.
    threshold = int(total // 1000) * 1000
    if threshold >= 1000 and previous_peak < threshold:
        return f"年次総資産が初めて{threshold:,}万円以上"
    return None


def annual_records(monthly):
    latest = {}
    assets = {}
    for record in sorted(monthly, key=lambda row: row["year_month"]):
        year = int(record["year_month"][:4])
        latest[year] = record
        if record["total_assets_man"] is not None:
            assets[year] = record

    summaries = []
    prior_total = None
    peak = None
    for year in LEDGER_YEARS:
        snapshot = assets.get(year) or latest.get(year) or {}
        total = snapshot.get("total_assets_man")
        change = ratio = None
        if total is not None and prior_total is not None:
            change = round(total - prior_total, 4)
            if prior_total != 0:
                ratio = round(change / prior_total * 100, 2)
        summaries.append({
            "year": year,
            "year_month": snapshot.get("year_month"),
            **{key: snapshot.get(key) for key in METRIC_FIELDS},
            "yoy_change_man": change,
            "yoy_change_pct": ratio,
            "milestone_note": milestone_note(total, peak),
            "source_url": snapshot.get("asset_url") or snapshot.get("budget_url"),
        })
        prior_total = total
        if total is not None:
            peak = max(peak, total) if peak is not None else total
    return summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--posts-dir", type=Path, default=RAW_DIR / "posts")
    parser.add_argument("--output-dir", type=Path, default=LEDGER_DIR)
    args = parser.parse_args()

    records = monthly_records(load_posts(args.posts_dir))
    if not records:
        parser.exit(1, f"No dated ledger posts found in {args.posts_dir}\n")
    atomic_write_json(args.output_dir / "monthly_ledger.json", records)
    atomic_write_json(args.output_dir / "annual_summary.json", annual_records(records))
    print(f"Parsed {len(records)} months.")
    by_month = {record["year_month"]: record for record in records}
    for month in ("2018-03", "2026-11"):
        record = by_month.get(month)
        if record is None:
            print(f"{month}: no ledger post")
        else:
            print(f"{month}: " + ", ".join(f"{key}={record[key]}" for key in METRIC_FIELDS))


if __name__ == "__main__":
    main()
