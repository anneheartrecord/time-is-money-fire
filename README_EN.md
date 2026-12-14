# Time is Money: A Japanese Salaryman's 15-Year Semi-Retirement Chronicle

English | [简体中文](README.md)

![License](https://img.shields.io/badge/license-MIT%20(Non--Commercial%20Compilation)-blue.svg)
![Languages](https://img.shields.io/badge/languages-ZH%20%7C%20JA%20%7C%20EN-1B4965.svg)
![Online Reader](https://img.shields.io/badge/online-GitHub%20Pages-2ea44f.svg)
![PDF](https://img.shields.io/badge/PDF-ZH%20%7C%20JA%20%7C%20EN-B85D3B.svg)

From his first blog entry as an ordinary salaryman in January 2012, to walking away from corporate life at age 33 in March 2018 with 41.89 million JPY, to compounding his net worth to 85.67 million JPY by November 2026 while planning how to die with zero, Japanese blogger **Keisuke Kanamura (Kim)** has published **5,383 posts across 180 consecutive months without missing a single month**.

With explicit permission from the original author, this open-source project curates **106 high-signal chapters** from that 5,383-post archive alongside a **179-month structured financial ledger**, compiled into a trilingual (**Chinese / Japanese / English**) online reader and three print-grade, bookmarked PDF editions.

- **Online Trilingual Reader (ZH / JA / EN)**: https://anneheartrecord.github.io/time-is-money-fire/

- **Chinese PDF Edition**: https://anneheartrecord.github.io/time-is-money-fire/pdf/time-is-money-zh.pdf

- **Japanese Original PDF Edition**: https://anneheartrecord.github.io/time-is-money-fire/pdf/time-is-money-ja.pdf

- **English PDF Edition**: https://anneheartrecord.github.io/time-is-money-fire/pdf/time-is-money-en.pdf

![Desktop Reader Preview](docs/assets/preview-desktop.png)

## 15-Year Wealth Trajectory

![15-Year Wealth Evolution Chart](docs/assets/preview-chart.png)

Responsive mobile layout with collapsible navigation and zero horizontal overflow:

<img src="docs/assets/preview-mobile.png" alt="Mobile Reader Preview" width="320">

## Seven-Part Book Structure

1. **Prologue — Introduction & 15-Year Wealth Panorama (2012–2026)**: Traces the three wealth inflection points from Year 8 (35.69M JPY), age-33 semi-retirement (41.89M JPY), to November 2026 (85.67M JPY), paired with his 2012 opening manifestos.

2. **Volume I — Awakening & Asceticism: Salaried Capital Accumulation (2012–2017)**: Six years of corporate friction, Sharoushi exam attempts, stripping away unnecessary expenses, and building an emergency cash buffer.

3. **Volume II — The Tipping Point: Walking Away at Age 33 (2017–2018.04)**: Securing a 10.90M JPY risk-free cash cushion alongside 41.89M JPY total assets, negotiating final paid leave, his farewell letter, and renting an apartment as an unemployed freelancer.

4. **Volume III — Money Philosophy & The Compounding Engine (2012–2026)**: Converting purchases into hours of freedom, sticking to global index funds through drawdowns, and watching investment compounding overtake lifetime wage savings.

5. **Volume IV — Life After Leaving: Light Gigs, Low Desires & Multi-City Living (2018–2026)**: Low-stress part-time gigs (election exit polls, call centers, film extras), multi-city living across Sapporo, Sendai, Osaka, and Kobe, and candid reader Q&As.

6. **Volume V — The Second Half: Die With Zero & The Courage to Spend (2022–2026)**: Deferring Japan's National Pension to age 75 (+84%), designing intentional annual household deficits, and welcoming a 2.22M JPY market dip in November 2026.

7. **Appendix — 15-Year Primary Financial Ledger Archive (2012–2026)**: Annual and milestone balance-sheet snapshots hyperlinked to the original FC2 entries, plus a searchable 5,383-post full blog index.

## Author Attribution & Non-Commercial Notice

- **Original Author**: Keisuke Kanamura (金村 圭介 / キム)

- **Source Blog**: [Time is money キムのセミリタイア日記](https://kimyonggyu.blog.fc2.com/)

- **Permission**: Published strictly for free, non-commercial, open-source educational reading with the author's explicit approval. Every chapter retains full attribution and direct links to the FC2 original post.

## Local Build & Verification

```bash
# Run offline unit tests (35 tests)
python3 -m unittest scripts/test_step1.py scripts/test_site_build.py

# Normalize Chinese formatting and verify numerical parity across 106 trilingual chapters
python3 scripts/normalize_zh.py
python3 scripts/verify_translations.py

# Build static trilingual site and print-grade PDFs
python3 scripts/build_site.py
python3 scripts/build_pdfs.py
python3 scripts/build_site.py

# Run subpath headless Chrome and PDF bookmark verification
python3 scripts/verify_site_and_pdfs.py
```

## License

Code, build scripts, and compilation tooling are licensed under the [MIT License](LICENSE). Original Japanese blog articles remain the copyright of Keisuke Kanamura (Kim) and are shared non-commercially with permission.
