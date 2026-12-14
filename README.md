# Time is Money：一位日本普通上班族的十五年半退休实录

[English](README_EN.md) | 简体中文

![License](https://img.shields.io/badge/license-MIT%20(Non--Commercial%20Compilation)-blue.svg)
![Languages](https://img.shields.io/badge/languages-ZH%20%7C%20JA%20%7C%20EN-1B4965.svg)
![Online Reader](https://img.shields.io/badge/online-GitHub%20Pages-2ea44f.svg)
![PDF](https://img.shields.io/badge/PDF-ZH%20%7C%20JA%20%7C%20EN-B85D3B.svg)

日本博主 **金村圭介（キム / Kim）** 从 2012 年 1 月还是普通上班族时写下第一篇博客，到 2018 年 3 月以 33 岁之龄带着 4,189 万日元辞职实现半退休，再到 2026 年 12 月资产滚雪球至 8,567 万日元并开始规划“归零人生（Die With Zero）”，十五年、整整 180 个月零断更，写下了 5,383 篇真实记录。

本项目经原作者金村圭介先生明确授权，从全站 5,383 篇一手档案中严选出 **106 篇高密度核心文章** ，并从 179 个月度财务账本中抽取完整时间序列，编译为 **简体中文、日文原典、英文** 三语对照的开源电子书与在线阅读网站。

- **在线阅读网站（支持中/日/英即时切换）**：https://anneheartrecord.github.io/time-is-money-fire/

- **简体中文版 PDF（在线阅读与下载）**：https://anneheartrecord.github.io/time-is-money-fire/pdf/time-is-money-zh.pdf

- **日文原版 PDF（在线阅读与下载）**：https://anneheartrecord.github.io/time-is-money-fire/pdf/time-is-money-ja.pdf

- **英文版 PDF（在线阅读与下载）**：https://anneheartrecord.github.io/time-is-money-fire/pdf/time-is-money-en.pdf

![桌面端阅读界面](docs/assets/preview-desktop.png)

## 十五年财富曲线图谱

![十五年财富演进曲线](docs/assets/preview-chart.png)

移动端支持自适应折叠目录与零横向溢出排版：

<img src="docs/assets/preview-mobile.png" alt="移动端阅读界面" width="320">

## 全书七大板块结构

1. **序卷 · 导读与十五年财富全景图（2012–2026）**：梳理从工作第 8 年 3,569 万日元、33 岁 4,189 万日元半退休，到 2026 年 11 月 8,567 万日元的三次财富跃迁，收录 2012 年开篇宣言与半退休核心立场总结。

2. **第一卷 · 觉醒与苦行：普通上班族的原始积累（2012–2017）**：记录在职六年的职场内耗、社劳士资格备考、极简固定支出压缩与生活防卫资金框架搭建。

3. **第二卷 · 临界点与纵身一跃：33 岁的半退休决断（2017–2018.04）**：完整呈现备齐 1,090 万日元无风险现金缓冲垫后的辞职博弈、最后出勤日告别信、无所属第一周的心境以及无业租房审查实录。

4. **第三卷 · 金钱哲学与复利引擎：从人力储蓄到资本驱动（2012–2026）**：聚焦“时间即金钱”的消费换算、长期国际指数定投纪律，以及总资产突破 5,422 万至 8,567 万日元期间投资复利超越工资储蓄的结构反转。

5. **第四卷 · 半退休后的真实日常：轻劳动、低欲望与多城游牧（2018–2026）**：还原选举出口调查、呼叫中心、剧组群演等低压力轻劳动实测，札幌、仙台、大阪、神户多城移居对比，以及围绕孤独感与婚恋观的读者问答。

6. **第五卷 · 下半场新命题：Die With Zero 与把钱花完的勇气（2022–2026）**：收录国民年金延迟至 75 岁领取测算、年度生活赤字计划，以及资产跨越 8,000 万日元后面对单月回撤 222 万日元时的心态反转。

7. **附录卷 · 十五年原始财务档案汇编（2012–2026）**：结构化汇总 2012 至 2026 年的连续年度资产快照表，每一条数据均附带 FC2 原帖直达链接，同时站点内置全站 5,383 篇可筛选总目录。

## 版权声明与原作者授权

- **原作者**：金村圭介（キム）

- **原博客**：[Time is money キムのセミリタイア日記](https://kimyonggyu.blog.fc2.com/)

- **授权说明**：本项目已获得原作者金村圭介先生本人明确许可（“謝謝 ありがたいお話です！ ご自由にやっていただいて大丈夫です”），仅作完全免费、非商用的开源学习与跨语言分享之用，所有正文页均保留原作者署名与 FC2 原文链接。

## 本地复现与构建

```bash
# 运行全部离线单元测试（35 项）
python3 -m unittest scripts/test_step1.py scripts/test_site_build.py

# 校验 106 篇中/日/英翻译数字一致性与中文标点规范
python3 scripts/normalize_zh.py
python3 scripts/verify_translations.py

# 构建静态三语网站与三语印刷级 PDF
python3 scripts/build_site.py
python3 scripts/build_pdfs.py
python3 scripts/build_site.py

# 运行本地子路径无头浏览器与 PDF 书签验收
python3 scripts/verify_site_and_pdfs.py
```

## 许可证

代码、构建脚本与编排工程采用 [MIT License](LICENSE) 开源；原博客日文正文版权归原作者金村圭介先生所有，本项目编译与译文仅限非商用免费开源传播。
