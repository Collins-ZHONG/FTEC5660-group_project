# ResearchFit 接入工作步骤与交付物

更新依据：2026-12-06 的工作区代码和 I01–I06 验收。本文记录已经实现的学生输入、导师匹配和页面接入；规划中的未来产品功能单独列在末尾。运行及测试命令见同目录的 `researchfit_run_and_test_guide.md`。

## 1. 本轮目标与边界

本轮将 B 的“CV 与问卷 → 结构化学生 JSON”接入 A 的导师匹配服务和 C 的四步网页。导师输入来自 `data/profs_original/` 的已有 TXT：它们模拟已经抓取到的网页文本，运行时只读，不在本轮联网抓取。27 份导师档案参与提取，3 份 `statemen-*` 说明文件作为辅助来源处理。HKU/CUHK/HKUST、FinTech/Data Science 是当前测试语料范围，不是学生专业或匹配引擎的硬限制。

```mermaid
flowchart LR
    CV[学生粘贴或上传 CV] --> R[内存读取 PDF/DOCX/TXT]
    R --> X[DeepSeek 提取事实并回源核验]
    X --> V[学生编辑与逐项确认]
    V --> Q[填写研究问题、目的、偏好和选择模式]
    Q --> N[DeepSeek 规范化问卷]
    N --> A[B→A 适配器]
    TXT[已有导师 TXT] --> F[当次读取与结构化研究块]
    A --> M[双 max 匹配]
    F --> M
    M --> UI[证据、来源和排序结果]
    UI --> D[清除内存会话]
```

学生内容由单进程 API 的短时内存会话承载，30 分钟闲置过期；不建立学生数据库，也不保存 CV 或结构化学生 JSON。导师结构化对象、研究块和匹配结果在匹配请求中生成，不另写 JSON/数据库/缓存。DeepSeek 是外部 API，简历和问卷各有一次明确同意门；脱敏只作尽力处理，不能保证匿名化。

## 2. 已完成步骤

| 阶段 | 做了什么、输入到输出 | 主要交付物 | 验收重点 |
| --- | --- | --- | --- |
| A/C 基线 | A 从只读 TXT 提取 `ProfessorRecord` 和最多 6 条研究块，使用本地 topic lexicon 向量提供者、双 max 排序与证据边；C 已有四步 mock 页面。 | `apps/api/app/{source_reader,faculty_extract,topic_lexicon,matching,schemas,demo}.py`；`apps/web/{index.html,studio.css,studio.js,gateway.js,test-browser.mjs}` | A 离线 demo 读取 27 位导师、定位 106 条研究块、复算 50 项分数；C mock 流程可单独演示。 |
| I01：消除 schema 冲突 | 将 B 的学生模型放到独立模块，避免与 A 的 `app/schemas.py` 同名；更新 B 服务和 CLI 的导入。 | `apps/api/app/student_schemas.py`；`apps/api/app/services/student_extract.py`；`preparing/extract_student.py` | A 与 B 模块能在同一 Python 环境导入；`StudentDocument` 保留事实、问卷、选择和确认状态。 |
| I02：学生输入 API | 上传或粘贴 CV → 内存解析 → 模型提取事实 → 回源核验 → 学生编辑/确认 → 问卷规范化 → 会话清除。上传限制 8 MiB，支持 PDF/DOCX/TXT；未同意则不调用模型。 | `apps/api/app/services/{resume_reader,session_store,student_extract}.py`；`apps/api/app/api/v1/{students,student_schemas}.py`；`apps/api/app/main.py`；`tests/test_student_api.py` | `POST /resumes`、`PATCH /profile`、`PUT /questionnaire`、`DELETE /account/data` 可用；事实初始未确认；会话可过期/删除；无本地文件写入。 |
| I03：B→A 适配 | 将已确认的经历、按优先级排列的研究问题、PhD/MPhil/RA、方法偏好和明确排除项转换成 A 的对象；只把学生选中的 1–2 项经历用于常规分。 | `apps/api/app/student_adapter.py`；`tests/test_student_adapter.py` | 拒绝课程冒充经历、未确认/不存在的事实 ID、重复或未知问题 ID、探索与经历同时选择；常规 `S=0.7E+0.3I`，探索 `E=null,S=I`。 |
| I04：匹配 API 使用当前会话 | `/api/v1/matches` 只接受当前 `questionId`；服务端从 cookie 会话取得已确认学生资料和选择，再当次读取导师 TXT、抽取并调用原有 `matching.match()`。完成后检查会话版本。 | `apps/api/app/api/v1/matches.py`；`apps/api/app/services/session_store.py` 的版本检查；`tests/test_matches_api.py` | 不再从 `synthetic_student()` 构造 HTTP 学生；问题切换能重新匹配；缺会话、过期会话、未知问题或匹配期间变更均有确定性错误。`matching.py` 未改。 |
| I05：C live gateway | C 的 `gateway.js` 对接同源 `/api/v1`，发送两次 DeepSeek 同意、上传/确认/问卷/匹配请求，并把 A 的结果映射为页面 `rows`；`studio.js` 展示来源证据、招募状态与常规/探索差异。 | `apps/web/{config,gateway,studio,language}.js`；`apps/web/test-api.mjs`；`apps/web/test-live-browser.mjs`；`apps/api/app/main.py` 静态页面挂载 | mock 页面保持可用；live 页面支持 DOCX 选择、经历类型筛选、规范化问题回填、问题切换、`E=null` 展示和清除。 |
| I06：完整验收与交接 | 用合成 CV 和模型替身运行真实页面 → 真实 FastAPI → A 的实际匹配服务；另以合成文本做一次单独同意的 DeepSeek smoke test。移除 A demo 的持久 JSON 导出和三个旧样例文件。 | `apps/web/test-integrated-browser.mjs`；`tests/live_api_server.py`；`tests/manual_deepseek_smoke.py`；`tests/test_demo_no_export.py`；`report/zzw_script/student_matching_I06_handoff.md`；更新 API/Web README 与 A demo | 上传、编辑、确认、问卷、常规/探索、证据展示、清除及旧会话拒绝走通；demo 只打印计数，写盘尝试会使回归测试失败。 |

上述路径均相对仓库根目录。I01–I06 的详细原始任务要求见 `student_matching_integration_plan.md`；它的开头仍写“尚未实施”，是制定任务书时的历史状态，以本文和当前代码为准。

配套交付物还包括：`requirements.txt` 和 `apps/api/requirements.txt`（开发、解析、模型和 HTTP 依赖）；`tests/fixtures/` 中的合成学生输入（不含真实 CV）；`preparing/README_student_extraction.md`（早期 CLI 说明）；`apps/api/README.md`、`apps/api/INTEGRATION.md`、`apps/web/README.md`（各模块和接口说明）；以及 `tests/test_student_extract.py`（原有 B 提取测试）。`tests/live_api_server.py` 是 I06 浏览器测试的本地合成模型桥接，不是生产服务器。

## 3. 关键数据契约与计算

1. **学生事实**：`ResumeExtraction.facts[]` 保留类型（专业、课程、技能、经历、明确写出的兴趣）、标签、任务/方法/结果、CV 原句与页码/段落、置信度。模型输出的引文若无法在对应位置核对，会被丢弃。所有提取事实初始 `confirmed=false`；学生编辑后的确认文本由服务端与原始定位一起保留。
2. **未来意向**：问卷包含 1–3 个按学生顺序排列的具体研究问题及说明、PhD/MPhil/RA、可选方法或数据偏好、明确排除项。研究问题与过去经历分开；模型不能替学生选择探索模式。页面选择的研究问题 ID 和顺序在规范化后保持不变。
3. **匹配选择**：常规模式选 1–2 项已确认的 `experience`；探索模式不选经历。课程可以展示和确认，但不会被伪装成经历进入 `E`。当前所选问题及说明一起编码；方法偏好不参与数值分，排除项走确定性过滤。
4. **导师数据**：每次匹配从 `data/profs_original/` 读取并生成导师档案、研究块和来源定位。招募状态与研究相似度分开；`unknown` 不表示正在招募。来源不合格、未审核或无研究块的导师不进入有效结果。
5. **排序**：`r(a,b)=(1+cos(a,b))/2`；`E(p)=max_e max_c r(e,c)`，`I(p)=max_c r(q,c)`；常规 `S(p)=0.7E(p)+0.3I(p)`，探索 `E=null,S=I`。同分按规范化导师 URL 和姓名稳定排序。分数仅用于同次请求的相对排序，不是录取概率或已校准的匹配概率。

页面将 0–1 分值乘以 100 并四舍五入为整数展示，仍只称“排序分”。证据边关联学生输入 ID、导师研究块原句、块 ID、来源 URL、版本和原文位置，供学生核查。

## 4. 当前 API 与页面能力

| 请求 | 当前作用 | 主要限制/错误 |
| --- | --- | --- |
| `POST /api/v1/resumes` | multipart `file` 或 `text` 加 `deepseek_consent=true`；返回带 `kind/id/text/location/confirmed` 的事实并设置 `HttpOnly` 会话 cookie。 | 无同意 403；超大 413；不支持格式 415；模型失败 502。 |
| `PATCH /api/v1/profile` | 只能更新当前会话已有事实的文本和确认状态；原始来源定位由服务端持有；重新确认后清空旧问卷选择。 | 伪造事实 ID 400；来源位置不符 409；过期会话 410。 |
| `PUT /api/v1/questionnaire` | 有序问题或自由回答交给模型规范化；校验必答、问题集合/顺序、目的和模式，并保存到当前内存会话。 | 无单独同意 403；模型增删问题、缺说明、模式冲突等 422；并发会话变化 409。 |
| `POST /api/v1/matches` | 请求仅含 `{"questionId":"q1"}`；用会话内选择构造 A 请求，返回 `MatchResponse`。 | 无 cookie 401；未知问题 404；未复核/问卷不完整 409；已清除或过期 410。 |
| `DELETE /api/v1/account/data` | 删除本次内存会话并失效 cookie。 | 返回 204；当前没有账户数据库，因此这里不是数据库账户删除。 |

直接打开 `apps/web/index.html` 使用 C 的合成 mock；通过 FastAPI 的 `/app/` 打开使用真实学生/匹配 API。live 模式目前只完成“学生输入到导师结果及证据”。**草稿生成、翻译与自动发信尚未接入 live 服务**；mock 的双语草稿只是交互演示。项目所说的草稿是学生本人发给导师的联系邮件，不是第三方推荐信。

## 5. 验收记录与后续边界

最近一次 I06 复验：Python 48 项通过；gateway 2 项通过；mock 浏览器、同源 HTTP 替身浏览器、真实 FastAPI 加合成模型浏览器测试均通过；A demo 读取 27 位导师、106 条研究块位置核对通过、50 项分数复算通过；Ruff（本轮相关文件）及 `git diff --check` 通过。外部 DeepSeek smoke test 的既有成功记录为合成 CV 1 条可回源事实、2 条问题 ID/顺序正确且问卷完整；它不属于自动测试。

当前工作区删除了 `apps/api/samples/` 下旧的结构化导师和匹配样例，但这些删除及本轮其他交付物仍是**未提交改动**。普通提交后，旧文件仍存在于 Git 历史；如团队需要清理历史，应另行制定方案。源 TXT 是本地模拟的既有只读输入，会继续保留。

本轮未交付：真实网页抓取与来源许可核查、导师正式资格/招募验证、云端部署、学生账户或持久化、live 联系邮件/翻译、真实 CV 试点及匹配质量标注评估。旧 `preparing/project_plan.md` 与 `preparing/development_guide.md` 仍包含学生数据库和云试点规划，不能把这些规划内容当成本轮已实现能力。
