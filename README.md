# FTEC5660-group_project

ResearchFit — 证据可追溯的导师匹配（FTEC5660 Agentic AI for Business and FinTech 小组项目）

一句话：学生上传 CV，得到**每条推荐都能点开原始来源**的导师 shortlist 和中英双语套磁信草稿；找不到依据的内容不输出。

## 目录结构

| 目录 | 内容 | 维护者 |
|---|---|---|
| `preparing/` | 规划文档：`proposal.tex`、`working_plan.tex`、`project_plan.md`（项目总设计） | Colin |
| `data/profs_original/` | **一人一个 `.txt`**（团队格式，含内联链接）：`HKU-*.txt`、`CUHK-*.txt` | Colin / Samiel |
| `data/snapshots/` | 原始 HTML 快照 + `00_manifest.json`（sha256、抓取时间、链接图） | Samiel |
| `researchfit/` | 数据契约、导师语料、抓取与校验工具、路线图 | Samiel |

```
data/
├── profs_original/                # 团队格式：<UNIV>-<Name>.txt + statemen-<UNIV>.txt
│   ├── HKU-*.txt
│   ├── CUHK-*.txt                 # ← 由 data/snapshots 自动渲染，非手抄
│   └── statemen-*.txt             # 每位教授的来源 URL
└── snapshots/CUHK/{SEEM,STA,CSE}/<prof>/
    ├── 00_manifest.json           # 状态码 / fetched_at / sha256 / 链接图
    └── 01_profile.{html,txt,main.txt}

researchfit/
├── ROADMAP.md                     # 8 个阶段、验收标准、待确认项
├── schema/supervisor.schema.json  # Supervisor 记录的数据契约（JSON Schema）
├── data/supervisors_cuhk.json     # CUHK 种子集：10 位教授（数科 5 + 金科 5）
├── docs/cuhk_supervisors.md       # 人读版名单 + 采集口径 + 已知冲突
└── tools/
    ├── archive_profs.py           # 抓取 + 引文校验（仅标准库）
    └── to_team_format.py          # 快照 → data/profs_original/*.txt
```

## 与 `project_plan.md` 的数据对象对应

`project_plan.md` 里定义的对象已经落地成具体文件，映射如下：

| 计划中的对象 | 本项目落点 |
|---|---|
| `Supervisor` | `researchfit/data/supervisors_cuhk.json` 的一条 record |
| `Source`（含 `content_hash`、`fetched_at`） | `data/snapshots/**/00_manifest.json` 的 `snapshots[]`（有 `sha256`、`fetched_at`、`status`） |
| `EvidenceChunk`（引用必须能在快照中定位） | `record.sources[].quote` + 对应 `*.main.txt` 文件 |
| `RecruitmentStatus`（三态，缺失记 `unknown`） | `record.phd_recruitment.status: open/closed/unknown` |
| 项目层申请窗口 | `record.programme_window`（与导师层分开，避免"项目开放"被读成"导师有空位"） |

模块名 `ingest` / `profiles` / `retrieval` / `matching` / `drafts` / `evaluation` 见 `project_plan.md` 第 3 节；当前 `tools/archive_profs.py` 属于 `ingest` 的最小实现。

## 快速开始

```bash
python researchfit/tools/archive_profs.py fetch     # 抓取并更新快照
python researchfit/tools/archive_profs.py verify    # 校验每条引文确实出自它声明的 URL
python researchfit/tools/to_team_format.py          # 渲染成 data/profs_original/CUHK-*.txt
```

```
quotes: 12 verified, 0 not found, 0 wrong source, 0 unarchived
```

只依赖 Python 标准库。注意本机 `PowerShell Invoke-WebRequest` 与 `curl` 出网被拦，**用 Python 抓取**。

## 约定

- **一个 URL = 一个快照**，不把两个页面合并成一份文本，否则引文无法定位。
- **没有原文就不写**：抓不到的字段留 `null` 或 `unknown`，不用模型补全。
- 每条引文必须能 `verify` 通过才允许进入 UI 或草稿。
