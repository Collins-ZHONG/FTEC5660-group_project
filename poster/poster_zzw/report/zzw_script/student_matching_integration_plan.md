# B 学生输入模块接入 A/C：实施任务书

状态：规划文档，尚未实施。本文件供另一个开发对话按步骤实现；实现后回到原审查对话验收。当前只规划，不代表接口、代码或端到端流程已经完成。

## 1. 目标与范围

把 B 已有的“简历 + 问卷自由文本 → DeepSeek 结构化 JSON”接入 A 的导师匹配和 C 的本地网页流程：

```text
C 页面输入 CV 和问卷
  → B API 调用 DeepSeek 并生成学生结构化 JSON
  → 学生核对事实、确认经历并选择匹配模式
  → 适配为 A 的 StudentProfile / QuestionnaireResponse / MatchRequest
  → A 使用现有导师语料与匹配机制计算
  → 转成 C 页面已有的 rows 结构并展示证据
```

**本任务不建立学生数据库、不保存简历或 JSON 到本地文件。** 学生内容只在处理请求和短时会话期间保留于内存。导师档案、导师向量、候选结果和草稿继续按既有边界仅在请求/页面会话中使用。

## 2. 保持 A/C 现有框架的边界

### 保持不变

- A 的导师读取和抽取规则、`matching.match()` 排序逻辑、双 max、70/30 权重、证据边、招募状态处理。
- C 的四步页面流程、交互状态和页面组件；继续通过 `gateway.js` 访问异步 API。
- A 的规范数据模型作为匹配侧内部契约；C 页面继续读取自己的 `{algorithmVersion, mode, rows}` 结构。
- B 的 CV 事实来源核验和 `confirmed=false` 初始状态。

### 允许的最小接缝改动

- 在 API 服务层增加 B 的路由、会话服务和 B→A / A→C 适配器。
- 在 A 的 HTTP 组合层将当前 `synthetic_student()` 改为读取当前短时会话；不改 `matching.py` 的评分和排序实现。
- 只在 C 的 `gateway.js` 增加请求和响应映射；尽量不改 `studio.js` 的流程与 UI。
- 在 gateway/API 处加入 DeepSeek 处理同意传递。当前 C 页面对简历解析尚无 DeepSeek 授权提示，必须补上明确同意交互，不能只依赖命令行里的 `--deepseek-consent`。

## 3. 当前代码基线与已知阻塞

### A 已有

- `apps/api/app/source_reader.py`：导师 TXT 读取。
- `apps/api/app/faculty_extract.py`：导师记录、研究块、来源位置和招募状态抽取。
- `apps/api/app/matching.py`：常规/探索匹配、证据边和排序。
- `apps/api/app/api/v1/matches.py`：`POST /api/v1/matches`，目前仍从 `synthetic_student()` 构造学生。
- `apps/api/app/schemas.py`：A 的规范匹配 schema。

### B 已有

- `apps/api/app/services/resume_reader.py`：PDF、DOCX、TXT 读取为带页码/段落位置的文本块。
- `apps/api/app/services/student_extract.py`：简历事实核验、问卷结构化、DeepSeek 调用及组合 `StudentDocument`。
- `apps/api/app/schemas/student.py`：B 的学生 JSON schema。
- `preparing/extract_student.py`：本地命令行原型，不是 HTTP API。

### C 已有

- `apps/web/studio.js`：页面流程、简历确认、问卷、匹配结果和草稿 UI。
- `apps/web/gateway.js`：本地 mock 和 HTTP 请求适配层。
- `apps/web/README.md`：C 目前提出的 B/A 接口契约。

### 必须先解决的 Python 模块冲突

仓库中同时存在 A 的 `apps/api/app/schemas.py` 与 B 新增的 `apps/api/app/schemas/` 包。Python 会优先导入同名包，导致 A 不能从 `app.schemas` 导入 `EvidenceEdge` 等模型；当前匹配模块导入失败。

建议将 B schema 文件改放到 `apps/api/app/student_schemas.py`，B 服务以相对导入（例如 `from ..student_schemas import ...`）引用它；保留 A 的 `apps/api/app/schemas.py` 原名与字段。也可以另提兼容性更好的模块布局，但不得让 `app.schemas` 再有文件/目录歧义。提交前必须实际验证 A 和 B 从仓库约定的启动目录都可导入。

## 4. 数据对象与字段转换

### 4.1 B 的内部对象

以 `StudentDocument` 为会话内权威对象：

- `resume.facts[]`：事实类型、标签、任务/方法/结果、原文引文和位置、置信度、确认状态。
- `questionnaire.research_questions[]`：问题及说明，保留学生顺序。
- `questionnaire.contact_purpose`：PhD/MPhil/RA。
- `questionnaire.method_or_data_preferences` 与 `questionnaire.exclusions`：可选回答。
- `selected_experience_fact_ids[]`：学生核对后选择的 1–2 条已确认经历。
- `exploration_mode`：学生明确选择的匹配路径，AI 不得从 CV 推断。
- `resume_review_completed` 与问卷完整性字段：用于阻止未复核或缺少必答内容的输入进入匹配。

提取初始状态为事实未确认、没有所选经历、`exploration_mode=false`、简历未完成复核。不得因为初始没有经历选择就自动启用探索模式。

### 4.2 B → A 适配器

新增单一适配模块，例如 `apps/api/app/student_adapter.py`，集中实现格式转换，不把转换逻辑塞进 `matching.py` 或 C 页面：

```python
to_matching_inputs(document, session_id) -> (StudentProfile, QuestionnaireResponse)
to_match_request(document, requested_question_id, exclude_topics) -> MatchRequest
```

字段规则：

| B 输入 | A 输入 | 转换规则 |
|---|---|---|
| `ExtractedFact.id` | `ResumeFact.fact_id` | 保留本会话内稳定 ID。 |
| 已确认 `EXPERIENCE` 的 `label/task/method/result` | `ResumeFact.text` | 组合为可读经历描述；只把学生确认后的版本和 `confirmed=true` 送入 A。 |
| 未确认事实 | 不进入 A 的可匹配事实 | 可留在 B 会话供 UI 展示/确认；不能作为匹配输入。 |
| `ResearchQuestion.id/question/explanation` | A `ResearchQuestion.question_id/text/priority` | 文本为问题加说明；按学生顺序赋优先级；使用会话内稳定 ID 映射。 |
| `PhD/MPhil/RA` | A `purpose` | 分别映射为 `phd/mphil/ra`。 |
| 方法/数据偏好 | A `method_preferences` | 转成字符串列表；偏好仍不进入首版数值分数。 |
| 明确排除项 | `MatchRequest.exclude_topics` | 适配成列表并传给 A 的确定性过滤。 |
| `selected_experience_fact_ids` | `MatchRequest.selected_experience_ids` | 常规模式最多两项；确认前、无效或非经历 ID 必须拒绝。 |
| `exploration_mode` | `MatchRequest.mode` | `false → normal`；`true → explore`。探索模式不传经历选择。 |
| 当前会话 ID | `StudentProfile.student_id` | 服务端从会话上下文产生，不接受客户端伪造学生 ID。 |

联系目的和方法偏好不应被当作研究主题相似度。A 当前的课程事实字段没有专门评分路径；课程可以留在 B JSON 和确认页，但本次适配不要把课程伪装成经历。

### 4.3 探索模式的固定语义

- 常规：学生选择 1–2 项已确认经历，A 按既有 `S=0.7E+0.3I` 排序。
- 探索：学生明确选择转向新领域/暂无适用经历，不选择经历；A 按 `I` 排序，`E=null`，`S=I`，结果标为 `explore`。
- 不把缺失经历记成 `E=0`；不把探索和常规结果混成同一套解释。
- `exploration_mode` 是确认页上的学生决定，不是 `QuestionnaireInput` 的 AI 提取字段。

## 5. API 与 C gateway 对接

后端路由应沿用 C README 里已有的方法和路径，让 `studio.js` 的调用过程尽量不变：

| C 调用 | 后端职责 | C 期望的响应/结果 |
|---|---|---|
| `POST /api/v1/resumes` | 接收 file 或粘贴文本及 DeepSeek 同意值；内存读取、解析并结构化 CV；创建/更新短时学生会话。 | `{facts:[{id,text,location,confirmed}]}`；可附 warnings，但不要向 UI 暴露无关 PII。 |
| `PATCH /api/v1/profile` | 按会话已有事实 ID 应用学生编辑和确认；保留原始来源定位；不允许客户端新增未经来源核验的模型事实。 | `{facts:[...]}`，返回服务端校验后的事实。 |
| `PUT /api/v1/questionnaire` | 接收 C 当前 `{questions, factIds, goal, explore, methods, exclusions}`；由 B 的 schema 校验，再写入当前内存 StudentDocument。若需由 AI 规范化问题，则把自由文本问题/说明交给 B 提取器，并保留顺序和可追踪 ID。 | 当前问卷确认/标准化结果；缺必填字段时返回可显示的校验错误。 |
| `POST /api/v1/matches` | 根据当前会话生成 A 对象，调用 A 现有匹配逻辑。接受 C 的 `{questionId}` 并映射为 A 的字段；模式、所选事实和排除项从服务器会话读取或由 gateway 透传。 | 在 HTTP 适配层将 A `MatchResponse` 转成 C 的 `{algorithmVersion,mode,rows}`。 |
| `DELETE /api/v1/account/data` | 在本项目无持久化实现下，清除当前会话的学生对象；不得声称删除数据库资料。 | `204`，且该会话后续不能读取旧资料或匹配结果。 |

`gateway.js` 是 C 当前预留的适配点。实现时应保持 `studio.js` 仍使用 `resume/profile/questionnaire/matches` 方法和原来的 UI 状态；gateway 管理当前会话选项，把 C 的驼峰字段转成 A 的蛇形字段，并把 A 响应转成现有 row 字段。匹配结果映射至少要覆盖：导师名称/学校/院系、`E/I/S`、探索模式、招募状态、证据引文、URL、版本、当前问题 ID、所用事实 ID 和起草所需的来源/块 ID。

### DeepSeek 问卷处理的实际选择

C 页面当前已提供自由文本的问题和说明输入。可以保持页面不变，由 `/questionnaire` 将这些输入序列化后交给 B 的问卷规范化函数；也可以改为增加一段原始回答输入再由 AI 拆题。优先采用前一种以保持 C 框架，但必须确认模型整理后仍保留原顺序，并把缺少说明的必答项反馈给 UI。不要让模型默默删题、重排或替学生选择探索模式。

当前 C 的文件选择器接受 PDF/TXT，B parser 还支持 DOCX。第一轮可以沿用 C 当前的 PDF/TXT 范围；如果要在 C 中开放 DOCX，需作为单独的小型 UI/API 合约改动验收。

## 6. 短时内存会话与“不落盘”要求

为支持 C 的多步确认和问卷流程，建议服务端使用进程内、有 TTL 的 session store：

- session ID 由服务端随机生成，通过 `HttpOnly`、`SameSite` 的同源 cookie 关联；不能相信客户端提交的 `student_id`。
- session 值只包含当前 `StudentDocument` 和必要的短时匹配上下文；设置明确空闲过期时间和会话退出清除。
- 不使用数据库、Redis、文件缓存、浏览器 localStorage、请求正文日志或 LangSmith tracing 存储学生文本/JSON。
- CV 上传应直接按 bytes/内存流解析（例如 `BytesIO`），不要先写到应用目录或持久临时文件。检查 PDF/DOCX 依赖是否会自行创建磁盘临时文件。
- 缺少会话、会话过期或事实 ID 不属于当前会话时返回明确错误，不复用其他学生状态。
- 进程内会话仅适用于单进程本地原型；多 worker/多实例部署必须另行讨论。不要为解决共享问题擅自引入持久化存储。

DeepSeek 是外部 API，不是本地模型。每次允许发送学生文本之前，前端应清楚告知发送范围并取得同意，后端验证同意后才调用模型。脱敏是 best-effort，不能宣称完全去标识化。关闭 LangSmith/LangChain tracing，并禁止正文进入日志。

## 7. 推荐实施顺序

### I01：消除 schema 导入冲突

- 将 B schema 改为不与 A 冲突的模块名。
- 更新 B service、CLI 和测试的导入。
- 从 A 的启动目录验证 `import app.schemas`、`import app.matching` 成功；从仓库根目录验证 B CLI/测试仍能导入。

**验收**：A 与 B 能在同一 Python 环境加载，不靠临时改 `sys.path` 的黑魔法。

### I02：建立 B 会话服务和学生 API

- 增加临时 session store、TTL、清除和授权状态校验。
- 将当前 Path-based reader 扩展或包一层 bytes/stream parser，保证上传文件不写本地。
- 实现简历提取、事实确认、问卷标准化所需接口。

**验收**：合成简历从 HTTP 输入到 JSON 响应可运行；无数据库表/JSON 文件/缓存写入；无 DeepSeek 同意时模型调用次数为零。

### I03：实现 B→A 适配和模式校验

- 把已确认经历、研究问题、申请目的、排除项转换成 A 现有对象。
- 校验问卷 ID、优先级、事实 ID、确认状态与探索模式互斥。
- 为正常模式、探索模式、未确认经历、过期会话编写合成测试。

**验收**：常规输入能复算 `E/I/S`；探索输入 `E=null`、`S=I`；无效事实返回确定性错误。

### I04：替换 A 的合成学生上下文

- 保留 `/api/v1/matches` 路径和 `matching.match()`。
- 将 `get_match_context()` 中的 `synthetic_student()` 换为当前会话与适配器输出。
- 让请求 question ID、所选经历、模式和排除项准确映射到 `MatchRequest`。

**验收**：使用合成学生 CV 通过真实 A matching service 排序，不读取 synthetic_student；A 的匹配算法无改动。

### I05：打通 C gateway

- `gateway.js` 取得/发送学生处理同意，调用 B API。
- 映射 B 事实到 C `{id,text,location,confirmed}`，将 C 问卷数据写入同一学生会话。
- 把 C 的 `{questionId}` 和 session 选择转成 A 请求；把 A 的结果转成 C rows。
- 保持 `studio.js` 页面的步骤、按钮及状态流程尽量不变。

**验收**：C 的 mock 流程仍通过；live gateway 能连到本地 API；页面能核对来源、切换问题、区分常规/探索结果。

### I06：完整验收与交接

- 以纯合成 CV 和模拟 DeepSeek 响应走通上传 → 提取 → 事实编辑/确认 → 问卷 → 常规/探索匹配 → 证据展示 → 清除。
- 再做一个单独的、明确同意的 DeepSeek smoke test；此测试不是 CI 自动测试，不用真实 CV。
- 检查工作区没有真实 CV、学生输出 JSON、日志正文或持久化文件。

**验收**：B pytest、A 离线 demo、C gateway/browser 测试和跨模块 API 测试通过；会话清除后旧 ID 无法查询。

## 8. 测试矩阵

| 场景 | 预期 |
|---|---|
| DeepSeek 同意为 false | 不创建模型 client、不发送请求；返回可理解错误。 |
| 模型输出引文不在 CV | 事实丢弃并记录无正文 warning。 |
| 新提取事实未确认 | 不进入 `StudentProfile.confirmed_facts`。 |
| 常规模式未选经历 | 阻止匹配并提示选择经历或明确切换探索模式。 |
| 探索模式仍传经历 ID | 拒绝输入，不能隐式混合两种模式。 |
| 选择课程 ID 作为经历 | 拒绝；课程不是经历事实。 |
| 问题 ID 不属于当前会话 | 明确 404/业务错误，不能退回默认 q1。 |
| 会话过期/退出后访问旧事实 | 拒绝；旧匹配上下文不可恢复。 |
| A 返回 explore | C 不显示经历分，不把 `E=null` 画成零分；显示探索标签。 |
| A 返回 unknown 招募状态 | C 不显示“开放/正在招募”。 |
| API 返回证据边 | C 展示对应学生输入、导师短引文、来源 URL 和版本。 |

## 9. 不在本次接入中顺手扩张的范围

- 不做学生账户数据库、CV 保留/导出、Postgres/对象存储或数据库迁移。
- 不改 A 的双 max 算法、向量 provider 或导师候选规则。
- 不用真实 CV 做 fixture、录屏、截图、日志或 smoke test。
- 不实现自动发信；邮件草稿服务仍按 C 的独立任务推进。
- 不因为真实 DeepSeek 调用成本或本机网络问题，把模拟模型测试改成外部 API CI 测试。

仓库旧版 `project_plan.md`/开发指南仍有“保存学生 CV、Postgres、账户删除”等与本任务临时、不落盘要求不一致的规划文字。开发时以本任务书和用户最新决定为准；若后续要统一规划文档，单独提交文档修订，不要在集成代码里悄悄实现持久化。

## 10. 给实现对话的交付要求

开始编码前，先确认要执行 I01–I06，保留现有未提交工作。每个阶段报告改了哪些文件、运行了什么检查和当前阻塞；不要覆盖其他人的未提交代码。完成后说明是否动过 `matching.py` 或 `studio.js`，给出端到端复现命令、测试结果和所有偏离本文件的地方。然后把工作区留给审查对话验收，不要把“单元测试通过”描述成完整端到端完成。
