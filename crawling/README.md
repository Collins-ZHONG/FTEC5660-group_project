# 独立在线导师发现原型

本目录不调用现有 FastAPI、会话或本地 `data/profs_original/`。输入为合成或已获相应同意的 JSON。每次只检索 `question_index` 指定的一个研究问题；多个问题分别运行。`selected_experiences` 中只放学生已确认且选中的经历。`alternate_terms` 是学生或操作者核对过的相邻学术表达；原型不会自动生成英文翻译。只有经历、没有研究问题时，需显式提供 `experience_search_terms`，避免把整段 CV 直接发给搜索引擎。

## 离线模拟

在仓库根目录运行：

```powershell
.\.venv\Scripts\python.exe -m crawling.discover --input crawling/sample_input.json --mock crawling/mock_web.json
```

使用八校**合成**网页、搜索响应和匹配分，不联网。程序先检索并核验首批导师，再把每位新导师交给 `MatchScorer`。只有原始分数**严格大于 75**才纳入；分数恰好为 75 会被排除。合格候选达到 9 位（人数大于 8）后停止，并按匹配分从高到低排列。搜索词重合分只用于确认方向相关性，绝不替代匹配分。模拟分数在 `mock_web.json`，由 `MockScorer` 提供；同一身份只评分一次。生成 `output/sample_professor_links.txt`，其中 `synthetic-fixture` URL 仅验证管线和文件格式，**不是实际导师链接**。每行是 `官方个人页 URL<TAB>研究依据页 URL`，只输出通过阈值的候选；匹配分、学生输入和网页正文不写入 TXT。

## 真实搜索接入状态

`LiveProvider` 实现了 Bing RSS 发现和官网页面读取，但目前 CLI **不会**以 `--live` 运行阈值筛选：真实匹配器尚未接入，程序会明确报错退出，不会把文本重合分伪装成匹配分。后续把真实匹配引擎适配为 `MatchScorer` 后，才应开放真实候选筛选。届时仍需在输入 JSON 中显式设置 `"external_search_consent": true`。

```powershell
.\.venv\Scripts\python.exe -m crawling.discover --input path\to\consented_input.json --live
```

预期的真实模式会使用 Bing RSS 搜索公开网页，搜索结果只用于发现官方 URL；随后按 `robots.txt`、超时、大小上限和低速率访问官方 HTML。默认预算为 64 条查询、160 个页面、180 秒；达到上限会报告 `budget_exhausted_incomplete`。结果文件每次覆盖；不存 CV、网页正文或候选分数。

本原型的页面识别规则保守：需要个人页的姓名标题、教授/教职称谓，以及明确的研究方向段落与查询词重合。预算耗尽时已核验人选仍会完成评分并保留达标链接，同时把停止原因标为不完整。学校网页结构不同，真实结果可能漏掉相关导师；尤其网页跳转、中文页面、研究方向写在 PDF 或独立项目页时需要继续完善解析。结果仍需人工打开核实身份、在职情况和研究依据。官网域名白名单见 `discover.py`，正式运行前应逐校核查。搜索或网页访问失败会报告覆盖不完整，不能解释为该校没有相关导师。

## 检查

```powershell
.\.venv\Scripts\python.exe -m unittest crawling.test_discover -v
.\.venv\Scripts\python.exe -m ruff check crawling
```
