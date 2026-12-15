"""Offline regression tests for archive scraping and ledger extraction."""

import contextlib
import io
import ssl
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import call, patch

import httpx

from scripts import curate_book, export_ja_entries, normalize_zh, verify_translations
from scripts import extract_ledger as ledger
from scripts import scrape_fc2 as scraper


ASSET_ENTRY = {
    "id": 5949,
    "url": scraper.BASE_URL + "blog-entry-5949.html",
    "title": "2026年11月末の資産状況",
    "date": "2026/12/01 (Tue) 19:45",
    "category": "資産状況",
    "comment_count": 2,
}
ASSET_HTML = """
<h1 id="entry-title">２０２６年１１月末の資産状況</h1>
<time id="entry-datetime">2026/12/01 (Tue) 19:45</time>
<div id="entry-category"><a href="/blog-category-3.html">資産状況</a></div>
<div id="inner-contents">
  <p>総資産は<br><strong>８，５６７万円</strong>（前月比－２２２万円）</p>
  <p>税引き後<br>８，００２万円</p>
  <script>window.adsbygoogle.push({});</script>
  <ins class="adsbygoogle">AdSense ad</ins>
  <p>リスク資産のリターンは、累積<br>＋２５７．７％</p>
  <div class="entry-wrapper">
    <div class="fc2_footer extra"><p>広告フッター</p></div>
    <p>フッターより後</p>
  </div>
  <p>本文の外</p>
</div>
<article id="comment-top">
  <div class="comment">
    <h4 class="comment_title">お疲れさま</h4>
    <p class="comment_body">いつも<br>ありがとうございます。</p>
    <span class="comment_name">読者</span><time>2026/12/02 09:00</time>
  </div>
  <div class="comment">
    <h4 class="comment-title">質問</h4>
    <div class="comment-entry"><p class="comment-text">次はどうしますか？</p></div>
    <span class="comment-author">次の読者</span><span class="comment-date">2026/12/03 10:00</span>
  </div>
</article>
"""


def archive_entry(entry_id, date="2026/12/14 (Mon) 19:45"):
    return f"""
      <div class="archive-row">
        <h3 class="list-title"><span>{entry_id}: <a href="http://kimyonggyu.blog.fc2.com/blog-entry-{entry_id}.html">資産 &amp; 収支</a></span></h3>
        <div class="list-entry"><p>抜粋<br>その続き</p></div>
        <span class="number-of-cmtb">コメント 1,234</span>
        <span class="list-entry-date">{date}</span>
        <span class="list-entry-category">カテゴリ <a href="/blog-category-3.html">資産状況</a></span>
      </div>
    """


def monthly_card(entry_id, date="2018-10-01T19:45:00+09:00", details=""):
    return f"""
        <section class="grid-item">
          <time class="grid-datetime" datetime="{date}">公開日</time>
          <h2 class="grid-title"><a href="/blog-entry-{entry_id}.html">記事 &amp; 収支</a></h2>
          {details}
        </section>
    """


class NumberTests(unittest.TestCase):
    def test_normalize_full_width_numbers(self):
        cases = {
            "８，５６７万円": "8567万円",
            "８、５６７万円": "8567万円",
            "－２２２万円": "-222万円",
            "▲１５．３％": "-15.3%",
            "△１５．３％": "-15.3%",
            "−１５．３％": "-15.3%",
            "＋２５７．７％": "+257.7%",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(ledger.normalize_text(source), expected)


class HtmlTests(unittest.TestCase):
    def test_entry_body_and_comments(self):
        post = scraper.parse_post(ASSET_HTML, ASSET_ENTRY)
        self.assertEqual(post["year_month"], "2026-12")
        self.assertEqual(post["category"], "資産状況")
        self.assertIn("総資産は\n**８，５６７万円**", post["body_md"])
        for hidden in ("adsbygoogle", "AdSense", "広告フッター", "フッターより後", "本文の外"):
            self.assertNotIn(hidden, post["body_md"])
        self.assertEqual(post["comments"], [
            {
                "author": "読者", "title": "お疲れさま",
                "body": "いつも\nありがとうございます。", "date": "2026/12/02 09:00",
            },
            {
                "author": "次の読者", "title": "質問",
                "body": "次はどうしますか？", "date": "2026/12/03 10:00",
            },
        ])

    def test_markdown_structure(self):
        markdown = scraper.html_to_markdown("""
            <h2>見出し</h2><p>一行目<br>二行目 <a href="/details">詳細</a></p>
            <ol><li>第一</li><li>第二</li></ol>
            <blockquote><p>引用<br>続き</p></blockquote>
            <table><tr><th>項目</th><th>金額</th></tr>
            <tr><td>収入</td><td>１００万円</td></tr></table>
            <style>.hidden { color: red; }</style>
            <dl class="relate_dl"><dt>関連記事</dt></dl><p>ここで切る</p>
        """)
        self.assertIn("## 見出し", markdown)
        self.assertIn("一行目\n二行目 [詳細](https://kimyonggyu.blog.fc2.com/details)", markdown)
        self.assertIn("- 第一\n\n- 第二", markdown)
        self.assertIn("> 引用\n> 続き", markdown)
        self.assertIn("| 項目 | 金額 |\n| --- | --- |\n| 収入 | １００万円 |", markdown)
        self.assertNotIn("color", markdown)
        self.assertNotIn("関連記事", markdown)
        self.assertNotIn("ここで切る", markdown)
        self.assertNotIn("\n\n\n\n", markdown)

    def test_wrapped_archive_excerpt(self):
        entries, next_url = scraper.parse_archive("""
            <div class="list-entry">
              <h3 class="list-title"><span>123: <a href="/blog-entry-123.html">記事</a></span></h3>
              <p>抜粋</p>
            </div>
            <a class="next-a" href="?p=3">次へ</a>
        """, 1)
        self.assertEqual(entries[0]["excerpt"], "抜粋")
        self.assertIsNone(next_url)

    def test_monthly_archive_only_parses_grid_cards(self):
        date = "2018-10-01T19:45:00+09:00"
        details = """
            <p>抜粋<br>その続き</p>
            <a href="/blog-category-3.html">資産状況</a>
            <a href="/blog-entry-2795.html#comment-top">コメント 14</a>
        """
        entries, pages = scraper.parse_monthly_archive(f"""
            <aside>{monthly_card(1223)}</aside>
            <div id="grid-container">
              <div class="wrapper">{monthly_card(2795, date, details)}</div>
              {monthly_card(2794)}
              <a href="/blog-entry-123.html">関連記事</a>
            </div>
            <aside>{monthly_card(4120)}</aside>
            <nav><a href="blog-date-201810-1.html">次へ</a></nav>
            <a href="/blog-date-201809-1.html">別の月</a>
        """, "201810")
        self.assertEqual(entries, [
            {
                "id": 2795, "url": scraper.BASE_URL + "blog-entry-2795.html",
                "title": "記事 & 収支", "date": date, "category": "資産状況",
                "excerpt": "抜粋 その続き", "comment_count": 14,
            },
            {
                "id": 2794, "url": scraper.BASE_URL + "blog-entry-2794.html",
                "title": "記事 & 収支", "date": date, "category": "",
                "excerpt": "", "comment_count": 0,
            },
        ])
        self.assertEqual(pages, {"/blog-date-201810-1.html"})


class ScraperTests(unittest.IsolatedAsyncioTestCase):
    async def test_read_timeout_is_retried_once(self):
        responses = iter((False, True))

        def respond(request):
            if not next(responses):
                raise httpx.ReadTimeout("timed out", request=request)
            return httpx.Response(200, text="完了")

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            with patch("scripts.scrape_fc2.asyncio.sleep") as sleep:
                result = await scraper.fetch(client, scraper.asyncio.Semaphore(12), ASSET_ENTRY["url"])
        self.assertEqual(result, "完了")
        self.assertEqual(sleep.await_args_list, [call(5)])

    async def test_circuit_breaker_cancels_inflight_work_and_skips_remainder(self):
        entries = [{**ASSET_ENTRY, "id": i, "url": scraper.BASE_URL + str(i)} for i in range(5)]
        for failure in (503, 429, httpx.ConnectError, httpx.ReadError, ssl.SSLError, httpx.ReadTimeout):
            with self.subTest(failure=failure):
                requests = []
                in_flight = scraper.asyncio.Event()
                cancelled = scraper.asyncio.Event()

                async def respond(request):
                    requests.append(request.url.path)
                    if request.url.path == "/1":
                        in_flight.set()
                        try:
                            await scraper.asyncio.Future()
                        finally:
                            cancelled.set()
                    await in_flight.wait()
                    if isinstance(failure, int):
                        return httpx.Response(failure)
                    raise failure("test failure")

                async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                    with (
                        tempfile.TemporaryDirectory() as directory,
                        contextlib.redirect_stdout(io.StringIO()),
                        patch("scripts.scrape_fc2.asyncio.sleep") as sleep,
                    ):
                        with self.assertRaises(scraper.CircuitBreaker):
                            await scraper.scrape_posts(
                                client, scraper.asyncio.Semaphore(2), entries, Path(directory),
                                concurrency=2,
                            )
                        self.assertEqual(sleep.await_args_list, [call(5)] if failure is httpx.ReadTimeout else [])
                self.assertEqual(requests, ["/0", "/1", "/0"] if failure is httpx.ReadTimeout else ["/0", "/1"])
                self.assertTrue(cancelled.is_set())

    def test_circuit_breaker_cli_exits_75(self):
        with (
            patch("sys.argv", ["scrape_fc2.py"]),
            patch("scripts.scrape_fc2.run", side_effect=scraper.CircuitBreaker("HTTP 503")),
            contextlib.redirect_stderr(io.StringIO()) as stderr,
        ):
            with self.assertRaises(SystemExit) as exit_code:
                scraper.main()
        self.assertEqual(exit_code.exception.code, 75)
        self.assertIn("Circuit breaker triggered: HTTP 503", stderr.getvalue())

    def test_book_tier_is_manifest_plus_ledger_samples(self):
        def entry(i, category, title, date):
            return {"id": i, "category": category, "title": title, "date": date}

        entries = [
            entry(1, "仕事", "Book chapter", "2025/05/01"),
            entry(2, "資産状況", "February assets", "2025/02/01"),
            entry(3, "収支", "収支（２０２４年１２月）", "2025/01/01"),
            entry(4, "収支", "２０２４年決算", "2024/12/31"),
            entry(5, "収支", "２０２４年予算", "2024/12/31"),
            entry(6, "収支", "収支（２０２４年１１月）", "2024/12/01"),
            entry(7, "給与", "給与（２０２４年１２月）", "2024/12/20"),
            entry(8, "給与", "給与（２０２４年１１月）", "2024/11/20"),
            entry(9, "日記", "Excluded", "2025/05/01"),
            entry(10, "収支", "２０２５年決算", "2026/01/02"),
        ]
        result = scraper.select_entries(entries, "book", [{"id": 1}, {"id": 2}, {"id": 1}])
        self.assertCountEqual([entry["id"] for entry in result], [1, 2, 3, 7, 10])

    async def test_index_pagination_and_resume_offline(self):
        requests = []
        archive_path = "/archives.html"
        october = "/blog-date-201810.html"
        october_page_two = "/blog-date-201810-1.html"
        october_page_three = "/blog-date-201810-2.html"
        january = "/blog-date-201201.html"
        pages = {
            (archive_path, "1"): archive_entry(5949),
            (archive_path, "2"): archive_entry(5949) + archive_entry(4000, "2021/02/14"),
            (archive_path, "3"): archive_entry(2796, "2018/10/06 (Sat) 19:31") + """
                <div class="next-a"><a href="archives.html?p=4">次へ</a></div>
            """,
            ("/", None): f"""
                <a href="{january}">2012/01</a>
                <a href="{october}">2018/10</a>
                <a href="{october}">2018/10</a>
                <a href="/blog-date-201811.html">2018/11</a>
                <a href="/blog-date-202612.html">2026/12</a>
            """,
            (october, None): f"""
                <div id="grid-container">{monthly_card(2796)}{monthly_card(2795)}</div>
                <a href="{october_page_two}">次へ</a>
            """,
            (october_page_two, None): f"""
                <div id="grid-container">{monthly_card(2794)}</div>
                <a href="{october}">最初</a>
                <a href="{october_page_three}">次へ</a>
            """,
            (october_page_three, None): f"""
                <div id="grid-container">{monthly_card(2793)}</div>
                <a href="{october_page_two}">前へ</a>
            """,
            (january, None): f"""
                <div id="grid-container">{monthly_card(100, "2012-01-10")}</div>
            """,
            ("/blog-entry-5949.html", None): ASSET_HTML,
        }

        def respond(request):
            key = request.url.path, request.url.params.get("p")
            requests.append(key)
            self.assertEqual(request.headers["Accept-Encoding"], "gzip, deflate")
            self.assertIn("Mozilla/5.0", request.headers["User-Agent"])
            return httpx.Response(200, text=pages[key])

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(respond), headers=scraper.HEADERS,
        ) as client:
            with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
                raw = Path(directory)
                semaphore = scraper.asyncio.Semaphore(12)
                entries = await scraper.build_index(client, semaphore, raw / "index.json")
                self.assertEqual([entry["id"] for entry in entries], [5949, 4000, 2796, 2795, 2794, 2793, 100])
                self.assertEqual(scraper.read_json(raw / "index.json"), entries)
                self.assertEqual(entries[0]["url"], ASSET_ENTRY["url"])
                self.assertEqual(entries[0]["title"], "資産 & 収支")
                self.assertEqual(entries[0]["date"], "2026/12/14 (Mon) 19:45")
                self.assertEqual(entries[0]["category"], "資産状況")
                self.assertEqual(entries[0]["comment_count"], 1234)
                self.assertEqual(entries[0]["excerpt"], "抜粋 その続き")
                self.assertEqual(entries[2]["date"], "2018/10/06 (Sat) 19:31")
                self.assertEqual(entries[2]["category"], "資産状況")
                self.assertEqual(entries[2]["comment_count"], 1234)
                posts_dir = raw / "posts"
                posts_dir.mkdir()
                (posts_dir / "5949.json").write_text("{incomplete", encoding="utf-8")
                for _ in range(2):
                    result = await scraper.scrape_posts(client, semaphore, entries[:1], posts_dir, delay=0)
                    self.assertEqual(result, 0)
                self.assertTrue(scraper.is_cached(posts_dir / "5949.json"))
                self.assertCountEqual(requests, list(pages))

    def test_core_priorities_and_year_quota(self):
        entries = [ASSET_ENTRY, {**ASSET_ENTRY, "id": 22}, {
            **ASSET_ENTRY, "id": 23, "category": "その他",
        }]
        for year in range(2012, 2027):
            for offset in range(50):
                entries.append({
                    "id": year * 100 + offset, "category": "投資", "date": f"{year}/03/11",
                    "comment_count": (year - 2012) * 100 + offset,
                })
        core = scraper.select_entries(entries, "core")
        self.assertEqual([entry["id"] for entry in core[:2]], [5949, 22])
        self.assertEqual(len(core), 602)
        counts = Counter(entry["date"][:4] for entry in core[2:])
        self.assertTrue(all(counts[str(year)] >= 35 for year in range(2012, 2027)))
        all_entries = scraper.select_entries(entries, "all")
        self.assertEqual(len(all_entries), len(entries))
        self.assertEqual(all_entries[-1]["id"], 23)


class LedgerTests(unittest.TestCase):
    def test_real_asset_post_filters_monthly_comparisons(self):
        post = scraper.read_json(scraper.RAW_DIR / "posts" / "5949.json")
        (record,) = ledger.monthly_records([post])
        self.assertEqual(record["total_assets_man"], 8567)
        self.assertEqual(record["after_tax_assets_man"], 8002)
        self.assertEqual(record["monthly_diff_man"], -222)
        self.assertIsNone(record["risk_assets_man"])
        self.assertIsNone(record["safe_assets_man"])

    def test_asset_balances_discard_negatives_and_positive_monthly_changes(self):
        metrics = ledger.parse_metrics(
            "総資産 -100万円\n税引き後 -90万円\n"
            "前月末より増加（リスク資産 +22万円）\n対前月 無リスク資産 +50万円\n"
            "リスク資産 -5万円\n無リスク資産 -8万円\nリスク資産 40万円",
            "資産状況",
        )
        self.assertIsNone(metrics["total_assets_man"])
        self.assertIsNone(metrics["after_tax_assets_man"])
        self.assertEqual(metrics["risk_assets_man"], 40)
        self.assertIsNone(metrics["safe_assets_man"])

    def test_real_budget_post_separates_monthly_and_cumulative(self):
        post = scraper.read_json(scraper.RAW_DIR / "posts" / "5948.json")
        (record,) = ledger.monthly_records([post])
        self.assertEqual(record["monthly_income_man"], 22.4)
        self.assertEqual(record["monthly_expense_man"], 23.1)
        self.assertEqual(record["monthly_balance_man"], -0.7)
        self.assertEqual(record["ytd_income_man"], 293.0)
        self.assertEqual(record["ytd_expense_man"], 287.9)

    def test_cumulative_income_never_fills_missing_monthly_fields(self):
        for marker in ("（累計）\n", "累計は以下。\n", "累計\n"):
            with self.subTest(marker=marker):
                result = ledger.parse_metrics(
                    f"収入（予算９万円）\n支出 ２万円\n{marker}収入 ８０万円\n支出 ７０万円", "収支",
                )
                self.assertIsNone(result["monthly_income_man"])
                self.assertEqual(result["monthly_expense_man"], 2)
                self.assertEqual(result["ytd_income_man"], 80)
                self.assertEqual(result["ytd_expense_man"], 70)

    def test_extract_5949(self):
        post = scraper.parse_post(ASSET_HTML, ASSET_ENTRY)
        (record,) = ledger.monthly_records([post])
        self.assertEqual(record["year_month"], "2026-11")
        self.assertEqual(record["asset_entry_id"], 5949)
        self.assertEqual(record["total_assets_man"], 8567)
        self.assertEqual(record["after_tax_assets_man"], 8002)
        self.assertEqual(record["monthly_diff_man"], -222)
        self.assertEqual(record["cumulative_return_pct"], 257.7)
        self.assertIsNone(record["safe_assets_man"])
        self.assertIsNone(record["monthly_income_man"])

    def test_labels_and_units(self):
        metrics = ledger.parse_metrics("""
            | 資産合計 | １億２，０００万円 |
            | リスク資産 | ９０００万円 |
            | 無リスク資産 | ３０００万円 |
            | 年初来 | ▲１５．３％ |
            前月から２２２万円減
        """, "資産状況")
        self.assertEqual(metrics["total_assets_man"], 12000)
        self.assertEqual(metrics["risk_assets_man"], 9000)
        self.assertEqual(metrics["safe_assets_man"], 3000)
        self.assertEqual(metrics["ytd_return_pct"], -15.3)
        self.assertEqual(metrics["monthly_diff_man"], -222)
        after_tax_only = ledger.parse_metrics("税引き後の総資産：１００万円\n現金：１０万円", "資産状況")
        self.assertEqual(after_tax_only["after_tax_assets_man"], 100)
        self.assertEqual(after_tax_only["safe_assets_man"], 10)
        self.assertIsNone(after_tax_only["total_assets_man"])

    def test_ledger_cli_writes_monthly_and_annual_snapshots(self):
        posts = [
            scraper.parse_post(ASSET_HTML, ASSET_ENTRY),
            {**ASSET_ENTRY, "id": 5900, "title": "2025年12月末の資産状況", "body_md": "資産合計：６０００万円"},
            {**ASSET_ENTRY, "id": 200, "title": "2018年3月末の資産状況", "body_md": "資産合計：１００万円"},
            {**ASSET_ENTRY, "id": 201, "title": "2018年3月の収支", "category": "収支",
             "body_md": "収入合計：３００，０００円\n支出合計：８．５万円"},
            {**ASSET_ENTRY, "id": 202, "title": "2018年3月の給与", "category": "給与",
             "body_md": "給与手取り：２８万円"},
            {**ASSET_ENTRY, "id": 5951, "title": "2026年12月の収支", "category": "収支",
             "body_md": "収入：３５万円"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for post in posts:
                scraper.atomic_write_json(root / "posts" / f"{post['id']}.json", post)
            with (
                patch("sys.argv", ["extract_ledger.py", "--posts-dir", str(root / "posts"),
                                   "--output-dir", str(root / "ledger")]),
                contextlib.redirect_stdout(io.StringIO()) as stdout,
            ):
                ledger.main()
            monthly = scraper.read_json(root / "ledger/monthly_ledger.json")
            annual = scraper.read_json(root / "ledger/annual_summary.json")
        self.assertEqual([row["year_month"] for row in monthly], [
            "2018-03", "2025-12", "2026-11", "2026-12",
        ])
        self.assertEqual(monthly[0]["monthly_income_man"], 30)
        self.assertEqual(monthly[0]["monthly_expense_man"], 8.5)
        self.assertEqual(monthly[0]["salary_man"], 28)
        self.assertEqual(monthly[0]["budget_entry_id"], 201)
        self.assertEqual([row["year"] for row in annual], list(range(2012, 2027)))
        self.assertEqual(annual[-1]["year_month"], "2026-11")
        self.assertEqual(annual[-1]["yoy_change_man"], 2567)
        self.assertEqual(annual[-1]["yoy_change_pct"], 42.78)
        self.assertEqual(annual[-1]["source_url"], ASSET_ENTRY["url"])
        self.assertIsNone(annual[0]["total_assets_man"])
        self.assertIn("2018-03: total_assets_man=100", stdout.getvalue())
        self.assertIn("2026-11: total_assets_man=8567", stdout.getvalue())


class BookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = scraper.read_json(scraper.RAW_DIR / "index.json")

    def test_curation_reserves_pins_and_dynamically_picks_appendix(self):
        manifest = curate_book.curate(self.index)
        self.assertEqual(manifest, curate_book.curate(reversed(self.index)))
        total_chapters = sum(curate_book.VOLUME_SIZES)
        self.assertEqual(len(manifest), total_chapters)
        self.assertEqual(len({entry["id"] for entry in manifest}), total_chapters)
        self.assertEqual([entry["id"] for entry in manifest[:3]], [1, 4, 4678])
        for volume_index, size in enumerate(curate_book.VOLUME_SIZES):
            chapters = [entry for entry in manifest if entry["volume_id"] == f"vol-{volume_index}"]
            self.assertEqual(len(chapters), size)
            self.assertEqual([entry["order"] for entry in chapters], list(range(1, size + 1)))
            self.assertEqual(set(chapters[0]), {"id", "volume_id", "order", "title", "date", "category", "comment_count", "url"})
            if volume_index < len(curate_book.PINS):
                expected_pins = set(curate_book.PINS[volume_index]) | set(curate_book.EXPANSION_PINS[volume_index])
                self.assertTrue(expected_pins <= {entry["id"] for entry in chapters})
        appendix = manifest[-len(curate_book.APPENDIX_YEARS):]
        self.assertEqual({entry["category"] for entry in appendix}, {"資産状況"})
        self.assertEqual(
            [scraper.report_month(entry) for entry in appendix],
            [f"{year}-12" for year in curate_book.APPENDIX_YEARS],
        )
        self.assertEqual(appendix[-1]["date"][:4], "2026")
        for volume, years in ((1, range(2012, 2018)), (3, range(2013, 2027))):
            excluded = set(curate_book.PINS[volume]) | set(curate_book.EXPANSION_PINS[volume])
            self.assertEqual(
                {
                    curate_book.posted_year(entry) for entry in manifest
                    if entry["volume_id"] == f"vol-{volume}" and entry["id"] not in excluded
                },
                set(years),
            )

    def test_missing_pins_report_ids(self):
        with self.assertRaisesRegex(ValueError, r"Pinned IDs missing.*4678"):
            curate_book.curate(entry for entry in self.index if entry["id"] != 4678)

    def test_export_appends_author_replies_only(self):
        chapter = next(entry for entry in self.index if entry["id"] == 5948)
        post = scraper.read_json(scraper.RAW_DIR / "posts" / "5948.json")
        entry = export_ja_entries.export_entry(chapter, post)
        self.assertEqual(entry["summary"], "月初恒例の収支公開です。")
        self.assertEqual(entry["body_md"].count("### 著者コメント返信"), 1)
        replies = entry["body_md"].split("### 著者コメント返信")[1]
        for comment in post["comments"]:
            if comment["title"] == "コメント返信":
                self.assertIn(comment["body"].strip(), replies)
            else:
                self.assertNotIn(comment["body"].strip(), replies)


class NormalizationTests(unittest.TestCase):
    def test_prose_and_lists_without_touching_urls_code_or_numbers(self):
        source = (
            "「收支」——见** 数字 **! 12.3, 2018.03, 1/n, 20:22, 8,567.\n"
            "项目:\n1. 第一项\n   延续\n2. 第二项\n- 第三项\n"
            "[链接](https://example.org/a?q=(x,y)) 或 https://example.org/a?b=2.\n"
            "``a(`b`, 2):``(说明);\n```js\n例子(\"「——\")!\n```\n"
        )
        expected = (
            "收支，见 **数字** ！ 12.3， 2018.03， 1/n， 20:22， 8,567。\n"
            "项目：\n\n1. 第一项\n   延续\n\n2. 第二项\n\n- 第三项\n"
            "[链接](https://example.org/a?q=(x,y)) 或 https://example.org/a?b=2。\n"
            "``a(`b`, 2):``（说明）；\n```js\n例子(\"「——\")!\n```\n"
        )
        result = normalize_zh.normalize_markdown(source)
        self.assertEqual(result, expected)
        self.assertEqual(normalize_zh.normalize_markdown(result), result)

    def test_editorial_and_entry_values_use_the_same_formatter(self):
        item = {"prologue_md": "** 标题 **", "volumes": [{"intro_md": "提示:\n- 甲\n- 乙"}], "id": 10}
        self.assertEqual(normalize_zh.normalize_json(item), {
            "prologue_md": "**标题**", "volumes": [{"intro_md": "提示：\n\n- 甲\n\n- 乙"}], "id": 10,
        })


class TranslationTests(unittest.TestCase):
    def test_figure_parser_ignores_list_markers_and_keeps_decimals(self):
        for source, expected in (
            ("②７５歳", ["75"]),
            ("①2018", ["2018"]),
            ("> **６７．１年間**", ["1"]),
            ("1. 75 years", ["75"]),
            ("No.1 and No．１", ["1", "1"]),
            ("**２２．４万円**", ["22.4万円"]),
            ("15.5 years", ["15.5"]),
        ):
            with self.subTest(source=source):
                self.assertEqual([figure.literal for figure in verify_translations.figures(source)], expected)

    def test_figures_match_trillion_yen_across_languages(self):
        for translation in ("1020 万亿日元", "1020 萬億日圓", "1,020 trillion yen"):
            with self.subTest(translation=translation):
                self.assertEqual(verify_translations.missing_figures("1020兆円", translation), [])
        self.assertEqual(
            verify_translations.missing_figures("1020兆円", "1,020 billion yen"), ["1020兆円"]
        )

    def test_figures_match_numbers_written_in_words(self):
        for source, translation in (
            ("７０００万円", "Seventy million yen"),
            ("１０００万円", "ten million yen"),
            ("１１月と１２月", "November and December"),
            ("２５人と３４人", "twenty-five people and thirty four people"),
            ("２００人と１３４人", "two hundred people and one hundred and thirty-four people"),
            ("３０代、３５歳、３６歳、１５歳、２０歳", "三十多岁、三十五六岁、十五岁、二十岁"),
            ("１５年半", "15.5 years"),
            ("15.5 years", "15 年半"),
            ("１６年半", "sixteen and a half years"),
        ):
            with self.subTest(source=source, translation=translation):
                self.assertEqual(verify_translations.missing_figures(source, translation), [])

    def test_figures_match_short_years_times_and_shared_yen_units(self):
        for source, translation in (
            ("１５年 ５，３２７，３４９円", "- 2015: 5,327,349 yen"),
            ("１５年 ５，３２７，３４９円", "- 15 年：5,327,349 日元"),
            ("１７時半と夜１０時", "5:30 p.m. and 10 p.m."),
            ("１５時前", "下午 3 点前"),
            ("７００～８００万円", "7–8 million yen"),
            ("６０～１００万円", "600,000 to 1 million yen"),
            ("４５＋６０＋１０＋１５＝１３０万円", "450,000 + 600,000 + 100,000 + 150,000 = 1.3 million yen"),
            ("収入の１０分の１", "a tenth of their income"),
        ):
            with self.subTest(source=source, translation=translation):
                self.assertEqual(verify_translations.missing_figures(source, translation), [])
        self.assertEqual(
            verify_translations.missing_figures("６０～１００万円", "500,000 to 1 million yen"), ["60 万円"]
        )
        self.assertEqual(
            verify_translations.missing_figures("１５年間", "2015: 5,327,349 yen"), ["15"]
        )

    def test_numbers_allow_yen_unit_conversions_and_ignore_link_targets(self):
        source = "総資産８，５６７万円、税引き後８，００２万円、含み損０．７万円、収益率４．７％。[記事](https://example.org/5949)"
        self.assertEqual(verify_translations.missing_figures(
            source, "85.67 million yen, 8,002 man-yen, ¥7,000, 4.7 percent.",
        ), [])
        self.assertEqual(verify_translations.missing_figures(
            source, "资产 8,567 万日元，税后 80,020,000 日元，亏损 7,000 日元，收益百分之4.7。",
        ), [])
        self.assertEqual(verify_translations.missing_figures(
            "１０万円と１２人と０．７年と３％。", "10,000 yen and 12 people.",
        ), ["10万円", "0.7", "3%"])
        self.assertEqual(verify_translations.missing_figures("１億５６７万円", "105.67 million"), [])

    def test_verifier_exit_codes_and_per_id_diagnostics(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "manifest.json"
            scraper.atomic_write_json(manifest, [{"id": 42}])
            for language, body in (
                ("ja", "金額は２２．４万円。補足情報です。" * 12),
                ("zh", "收支为 22.4 万日元。这里是补充说明。" * 12),
                ("en", "The amount is 224,000 yen. This is supporting information. " * 12),
            ):
                scraper.atomic_write_json(root / language / "entries" / "42.json", {
                    "title": "Title", "summary": "Summary", "body_md": body,
                })
            with patch("sys.argv", [
                "verify_translations.py", "--content-dir", str(root), "--manifest", str(manifest),
            ]), contextlib.redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(verify_translations.main(), 0)
                (root / "en" / "entries" / "42.json").unlink()
                scraper.atomic_write_json(root / "zh" / "entries" / "42.json", {
                    "title": "标题", "summary": " ", "body_md": "「少」——",
                })
                self.assertEqual(verify_translations.main(), 1)
                output = stdout.getvalue()
                for message in ("zh empty", "en missing", "zh forbidden", "zh body length", "zh missing figures"):
                    self.assertIn(f"ID 42 {message}", output)


if __name__ == "__main__":
    unittest.main()
