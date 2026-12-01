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
└── statemen-*.txt   # 每位教授的来源 URL
```

`.txt` 是从网页归档渲染出来的，不是手抄：正文照录，链接保留为 `[anchor](url)` 并已补成绝对地址。所以页面上那些「复制粘贴会丢」的超链接都还在。

## 约定

- **一个教授一个文件**，文件名 `<UNIV>-<Name>.txt`；来源 URL 写在 `statemen-<UNIV>.txt`。
- **没有原文就不写**：抓不到的内容留空，不用模型补全。
- 教授身份、职称、研究方向以页面原文为准，不做改写。
