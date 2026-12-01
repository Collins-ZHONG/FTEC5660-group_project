# 快照策略 — 网页怎么变成 `data/profs_original/*.txt`

仓库里**只有一份教授数据**：`data/profs_original/<UNIV>-<Name>.txt`。原始 HTML 不进仓库，它是一层**可重建的本地缓存**（`.cache/snapshots/`，已 gitignore）。

规则只有一条：

> **一个 URL = 一个快照 = 一组文件。**
> 任何写进 `.txt` 的内容，都必须能指出它来自哪个 URL 的哪个文件。

采集日期：2026-12-01｜10 位 CUHK 教授｜26 个快照

| 层 | 位置 | 是否入库 | 用途 |
|---|---|---|---|
| 成品 | `data/profs_original/*.txt` | ✅ 入库 | 人读、协作、喂给后续管线 |
| 缓存 | `.cache/snapshots/` | ❌ gitignore | 校验、重渲染；`archive_profs.py fetch` 随时重建 |

`.txt` 是由缓存里的 HTML **自动渲染**的（`researchfit/tools/to_team_format.py`），不是手抄的。丢了缓存也不影响已提交的 `.txt`；要改内容才需要重新 `fetch`。

---

## 为什么不是「把网页复制成 txt」

| 做法 | 问题 |
|---|---|
| 手工复制粘贴成 txt | 丢掉结构、丢掉链接、丢掉抓取时间和状态码；**无法证明这句话来自哪里**；下周网页改了也说不清是自己抄错还是页面变了 |
| 整站镜像（wget / HTTrack） | 抓到大量无关页，体积大，而且**无法定位**某句引文出自哪一页 |
| 直接把 HTML 喂给 LLM | 导航栏占 60–90% 的体积，token 浪费，且容易把菜单当成教授的研究方向 |
| **快照 + manifest（本项目）** | 一句引文 → 一个 URL → 一个文件 → 一个 sha256。可复核、可重跑、可对比 |

## 目录结构

```
.cache/snapshots/                    # 本地缓存，不入库
└── CUHK/
    ├── SEEM/                        # 院系
    │   └── lam-wai/                 # 一位教授一个文件夹（与 corpus 的 id 对应）
    │       ├── 00_manifest.json     # 这个人的一切元数据：URL、状态码、时间、sha256、链接图
    │       ├── 01_profile.html      # 原始 HTML（字节级存档，永不改写）
    │       ├── 01_profile.txt       # 全文（含导航栏）——校验「页面上确实有这个名字」
    │       ├── 01_profile.main.txt  # 正文（已去导航）——引文校验默认用这个
    │       ├── 02_lab.html / .txt / .main.txt
    │       └── 03_publications.*
    ├── STA/
    └── CSE/
```

`STA` = Department of Statistics and Data Science（该系已改名，官方全称就是 "Statistics and Data Science"）。

## 三个文件各管什么

| 文件 | 用途 | 为什么需要 |
|---|---|---|
| `*.html` | 原始字节 | 将来抽取器写错了，可以回溯重跑，不用重新抓站 |
| `*.txt` | 全部可见文字 | 验证「姓名确实出现在这一页」，用于确认没抓错人 |
| `*.main.txt` | 去掉 nav/header/footer 后的正文 | 引文校验和喂给 LLM 的输入。**不是**唯一真相，只是可读版 |

实测：profile 页全文 10,933 字符，正文只有 3,711 字符——**65% 是导航栏**。这就是必须有 `.main.txt` 的原因。

## 超链接到底怎么处理（三条原则）

这是这套语料库最关键的设计。教授页面上的链接分三类，处理方式完全不同：

**原则一：全部记录，不做取舍。**
每个页面上所有 `<a href>` 都写进 `00_manifest.json` 的 `link_index`，带 `anchor`（锚文本）、`kind`（分类）、`inside_chrome`（是否在导航栏里）。**先记下来，再决定跟不跟**——因为「这个链接是什么」本身是数据，比如招聘页的存在本身就是证据。

**原则二：只走一跳，白名单跟随。**
只有三类链接会真的抓取，且最多 3 个：

| 类型 | 匹配规则 | 例子 |
|---|---|---|
| 个人主页 | URL 以 `/~user/` 结尾，或 `sites.google.com` | `/~hcheng/` |
| 论文列表 | URL 或锚文本含 publication / pub | `/~hcheng/research.htm` |
| 招生页 | URL 或锚文本含 vacancy / opening / recruit | `/~jcheng/vacancies.html` |

不跟的：PDF/DOC（只记录链接，不下载，版权与体积都不划算）、Google Scholar、ResearchGate、LinkedIn、DOI、邮箱。

**原则三：只跟「本人」的，不跟同事的。**
这条是踩坑踩出来的。教授页面侧栏常列出全系同事的主页，第一版规则把 `~xfgao` 跟进去之后，又顺手把同事 Xuedong He、Yixiong 的首页抓进了**高雪峰**的文件夹。
修法：个人主页 URL 必须命中本人的姓名片段（`gao` 命中 `~xfgao`，`dai` 不命中 Yang Chen 的 token 集合）；导航栏里的链接（`inside_chrome: true`）一律不跟。

另外 CTM/HTTP 的坑：
- `http://` 和 `https://` 同一页要去重（否则 lab 页会被抓两遍）
- 一次网络抖动会让 status=0，现在有 3 次退避重试
- 页面用 `’`（弯引号）而不是 `'`，引文按字符比对会假失败——校验前统一折叠

## 重跑方式

```bash
python researchfit/tools/archive_profs.py fetch              # 抓取并更新快照
python researchfit/tools/archive_profs.py fetch --only cuhk-seem-lam-wai
python researchfit/tools/archive_profs.py verify            # 校验所有引文

python researchfit/tools/to_team_format.py                  # 渲染成 data/profs_original/*.txt
```

只依赖 Python 标准库。注意：这台机器上 `PowerShell Invoke-WebRequest` 和 `curl` 都被网络层挡住，**只有 Python 能出网**，所以别用 pwsh 手搓抓取。

`verify` 会逐条检查 `researchfit/data/supervisors_cuhk.json` 里的每句引文，是否真的是**它声明的那个 URL** 的快照原文：

```
quotes: 12 verified, 0 not found, 0 wrong source, 0 unarchived
```

它抓出过两类真问题：一是我从院系列表页拼出来的"引文"（不是逐字原文），二是弯引号导致的假失败。这两种正是 LLM 生成语料时最常见的错法。

## 已知限制

- **HTTP 200 不等于内容有效**：James Cheng 的 `publications.html` 抓下来只有 **71 个字符**，因为它是 JS 渲染的。快照照实存了 71 字符的正文，没有编造论文列表。
- **商学院抓不到**：`bschool.cuhk.edu.hk` 的教师页正文靠 JS 渲染，纯 urllib 只能拿到导航栏。要补 2 位 Finance 教授，需要 Playwright 一类能执行 JS 的抓取器。
- **`main.txt` 是启发式去导航**：靠 `<nav>/<header>/<footer>` 和 class/id 关键词。若某页去完只剩不到 500 字符而全文超过 3000，会自动退回全文并在 manifest 里标 `chrome_strip: fallback_full`。
- 快照是 2026-12-01 的状态。页面会变；对外展示前应重跑 `fetch` 或至少检查 `last_verified`。
