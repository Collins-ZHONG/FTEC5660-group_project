# FTEC5660-group_project

ResearchFit — 证据可追溯的导师匹配（FTEC5660 Agentic AI for Business and FinTech 小组项目）

一句话：学生上传 CV，得到**每条推荐都能点开原始来源**的导师 shortlist 和中英双语套磁信草稿；找不到依据的内容不输出。

## 目录结构

| 目录 | 内容 | 维护者 |
|---|---|---|
| `preparing/` | 规划文档：`proposal.tex`、`working_plan.tex`、`project_plan.md`（项目总设计） | Colin |
| `data/profs_original/` | 导师原始资料，一人一个 `.txt`（含内联链接） | Colin / Samiel |

```
data/profs_original/
├── HKU-*.txt        (7 位)
├── CUHK-*.txt       (10 位)
├── HKUST-*.txt      (10 位)
└── statemen-*.txt   # 每位教授的来源 URL
```

CUHK 等网页归档文本保留页面正文及 `[anchor](url)` 绝对链接。HKUST 批次为来源核验后的事实摘录，并非完整网页归档；研究方向保留来源原文，论文为书目信息，另含采集者的核验说明。每批的来源与例外见对应 `statemen-<UNIV>.txt`。不要将核验说明当成导师研究内容，也不要将采集日期当成网页更新日期。

## 约定

- **一个教授一个文件**，文件名 `<UNIV>-<Name>.txt`；来源 URL 写在 `statemen-<UNIV>.txt`。
- **没有原文就不写**：抓不到的内容留空，不用模型补全。
- 教授身份、职称、研究方向以页面原文为准，不做改写。
