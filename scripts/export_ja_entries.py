"""Export Japanese book entries from the local post cache."""

import argparse
import re
from pathlib import Path

if __package__:
    from .scrape_fc2 import MANIFEST_PATH, RAW_DIR, ROOT, atomic_write_json, read_json, year_month
else:
    from scrape_fc2 import MANIFEST_PATH, RAW_DIR, ROOT, atomic_write_json, read_json, year_month


def make_summary(body):
    text = re.sub(r"!?\[([^\]]*)\]\([^\n)]*\)", r"\1", body)
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "|", "```", "---")):
            continue
        line = re.sub(r"^[-*+]\s+|\*\*|__", "", line).strip()
        if line:
            sentence = re.split(r"(?<=[。！？])", line, maxsplit=1)[0]
            return sentence if len(sentence) <= 140 else sentence[:139].rstrip() + "…"
    return ""


def export_entry(chapter, post, *, include_replies=True):
    body = post["body_md"].strip()
    date = post.get("date") or chapter["date"]
    title = post.get("title") or chapter["title"]
    summary = post.get("summary") or make_summary(body) or title
    if include_replies:
        replies = [
            comment["body"].strip()
            for comment in post.get("comments", [])
            if comment.get("title") == "コメント返信" and (comment.get("body") or "").strip()
        ]
        if replies:
            body += "\n\n### 著者コメント返信\n\n" + "\n\n---\n\n".join(replies)
    return {
        "id": chapter["id"], "date": date,
        "year_month": post.get("year_month") or year_month(date),
        "category": post.get("category") or chapter["category"],
        "url": post.get("url") or chapter["url"], "title": title,
        "summary": summary, "body_md": body,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    parser.add_argument("--posts-dir", type=Path, default=RAW_DIR / "posts")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "content" / "ja" / "entries")
    parser.add_argument("--no-replies", action="store_true", help="omit author comment replies")
    parser.add_argument("--only-missing", action="store_true", help="skip entries that already exist")
    args = parser.parse_args()
    manifest = read_json(args.manifest)
    exported = invalid = 0
    for chapter in manifest:
        path = args.posts_dir / f"{chapter['id']}.json"
        output_path = args.output_dir / path.name
        if args.only_missing and output_path.is_file():
            exported += 1
            continue
        try:
            post = read_json(path)
            if (
                not isinstance(post, dict) or post.get("id") != chapter["id"]
                or not isinstance(post.get("body_md"), str) or not post["body_md"].strip()
            ):
                raise ValueError("invalid ID or empty body")
            result = export_entry(chapter, post, include_replies=not args.no_replies)
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as error:
            invalid += 1
            print(f"Skipping invalid cache {path.name}: {error}")
            continue
        atomic_write_json(output_path, result)
        exported += 1
    print(f"Exported {exported}/{len(manifest)} Japanese entries. Missing cache: {len(manifest) - exported - invalid}. Invalid: {invalid}.")
    return 1 if invalid else 0


if __name__ == "__main__":
    raise SystemExit(main())
