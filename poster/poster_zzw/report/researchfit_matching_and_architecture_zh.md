# ResearchFit 匹配公式与应用底层逻辑图

本文件按 **2026-12-07 当前工作区代码**绘制，可直接用于项目报告或演示。图中的“导师网页文本”目前由 `data/profs_original/` 的已有 TXT 模拟；系统没有在运行时联网爬取导师主页。图中的 DeepSeek 用于简历事实提取、普通问卷规范化，以及用户选择的邮件润色和翻译；**导师匹配向量由本地 `topic_lexicon` 生成，DeepSeek 不负责计算匹配分数**。

## 图 1：整个应用的底层架构

```mermaid
flowchart LR
    subgraph Browser[浏览器：静态网页]
        UI[studio.js<br/>四步页面与临时页面状态]
        GW[gateway.js<br/>请求与响应字段转换]
        UI <--> GW
    end

    subgraph API[FastAPI：单进程本地服务]
        R1[学生路由<br/>resumes / profile / questionnaire]
        R2[匹配路由<br/>matches]
        R3[草稿路由<br/>drafts / translate]
        SS[(StudentSessionStore<br/>30 分钟闲置过期)]
        CV[resume_reader<br/>PDF / DOCX / TXT 转文本]
        EX[student_extract<br/>提取与原文核验]
        AD[student_adapter<br/>已确认学生资料转匹配契约]
        SR[source_reader<br/>只读导师 TXT]
        FE[faculty_extract<br/>运行时导师对象与研究块]
        VE[topic_lexicon<br/>本地向量与 cosine]
        MA[matching<br/>过滤、双 max、排序、证据边]
        DR[草稿模板与证据复核]
        R1 --> CV --> EX
        R1 <--> SS
        R2 --> SS
        R2 --> AD --> MA
        R2 --> SR --> FE --> MA
        MA <--> VE
        R3 --> SS
        R3 --> R2
        R3 --> DR
    end

    GW -->|同源 /api/v1| R1
    GW -->|同源 /api/v1| R2
    GW -->|同源 /api/v1| R3
    TXT[(data/profs_original<br/>27 份导师 TXT 与 3 份来源说明)] -->|每次匹配读取| SR
    EX -->|获得本次同意后| DS[DeepSeek API<br/>经 LangChain]
    R3 -->|用户选择润色或翻译后| DS
    R1 -.->|写入会话| SS
    MA -.->|结果只在请求和页面内存| GW
```

**数据放在哪里：**学生 `StudentDocument` 在服务端内存会话中；页面状态和当前结果在浏览器页面内存中；导师对象、向量及 `MatchResponse` 在请求中临时构造。当前实现没有学生数据库、导师数据库或向量索引。关闭服务、清除会话或会话超时会使服务端学生资料失效；浏览器刷新会清空页面状态。

## 图 2：学生从输入到草稿的完整流程

```mermaid
flowchart TD
    A[粘贴或上传 CV] --> B{同意本次 DeepSeek 提取？}
    B -- 否 --> B0[停止本次提取]
    B -- 是 --> C[解析 PDF / DOCX / TXT 文本块]
    C --> D[DeepSeek 输出候选事实 JSON]
    D --> E[服务端核验引句及页码或段落]
    E --> F[展示事实，初始均未确认]
    F --> G[学生编辑并逐项确认]
    G --> H[填写联系目的 PhD / MPhil / RA]
    H --> I{匹配路径}
    I -- 普通问题 --> J[填写 1 至 3 个具体研究问题和说明]
    I -- 转方向探索 --> K[不选经历，填写研究问题]
    I -- 只按经历 --> L[至少选择 1 项已确认经历，不填研究问题]
    J --> J1[选定已确认经历；可填方法偏好与明确排除项]
    K --> K1[意向路径 E 为空]
    L --> L1[经历路径 I 为空]
    J1 --> Q{同意本次问卷 DeepSeek 规范化？}
    K1 --> Q
    Q -- 否 --> Q0[停止本次问卷提交]
    Q -- 是 --> N[保存规范化问卷到当前内存会话]
    L1 --> N
    N --> M[POST /matches：按当前问题重新计算]
    M --> O[导师名单：排序值、证据、招募状态]
    O --> P[学生选择导师并核查来源]
    P --> R[POST /drafts：重新匹配与核对来源版本]
    R --> S[生成中英文基础联系邮件及事实清单]
    S --> T{学生同意 DeepSeek 润色？}
    T -- 是 --> U[尝试生成润色版；失败保留基础稿]
    T -- 否 --> V[继续使用基础稿]
    U --> W[编辑与核对]
    V --> W
    W --> X{学生主动翻译中文修改？}
    X -- 是 --> Y[POST /drafts/translate]
    X -- 否 --> Z[核对后复制或下载；学生自行发送]
    Y --> Z
    Z --> AA[清除本次资料或等待 30 分钟闲置过期]
```

这里的“只按经历”是**当前代码新增的可选路径**。旧 `preparing/development_guide.md` 仍以“1–2 项经历加研究问题”为主；当前页面和 API 允许选择至少 1 项已确认经历，内部 schema 上限为 200。它不改变课程、技能和经历在数据类型上的区别。

## 图 3：一次 `/matches` 请求的匹配计算

```mermaid
flowchart TD
    A[输入：当前 questionId] --> B[读取 cookie 对应的内存会话快照]
    B --> C{简历已复核、问卷完整、选择合法？}
    C -- 否 --> ERR[返回明确错误码]
    C -- 是 --> D[student_adapter 构造 StudentProfile 与 MatchRequest]
    D --> E[只读 27 份导师 TXT 与 3 份来源说明]
    E --> F[抽取 ProfessorRecord；每人最多 6 个研究块]
    F --> G{导师准入}
    G -- 未审核 / 不可短引 / 无研究块 --> DROP[不进入本次候选]
    G -- 可用 --> H[应用学生明确排除项]
    H -- 命中排除 --> DROP
    H -- 未排除 --> I[编码所选经历、当前研究问题、导师研究块]
    I --> J[同一向量提供者计算 cosine]
    J --> K[把 cosine 映射为 r = 1 + cosine 再除以 2]
    K --> L[每位导师求经历最大值 E 与问题最大值 I]
    L --> M{匹配路径}
    M -- 常规 --> N[S = 0.7 E + 0.3 I]
    M -- 探索 --> O[E = null；S = I]
    M -- 只按经历 --> P[I = null；S = E]
    N --> Q[保留每类最相关的证据边]
    O --> Q
    P --> Q
    Q --> R[标记证据不足；招募状态单列]
    R --> S[按 S 降序；同分按规范化 URL 与姓名]
    S --> T[默认返回前 10 位；检查会话版本未变化]
    T --> U[MatchResponse：分数、证据 ID、原句、位置、URL、版本]
```

**候选准入的精确定义：**`review_status=approved`、`rights_status=quote_ok`、至少一个研究块；只应用学生明确填写的排除项。`only_confirmed_open` 是匹配内部可选参数，当前普通网页请求没有开启它。PhD/MPhil/RA 用于申请目的和草稿，不自动推断导师有对应名额。`unknown` 招募状态不影响研究相似度。

## 4. 核心公式与变量

| 符号 | 含义 |
| --- | --- |
| `e ∈ E_s` | 学生主动选中的已确认经历。课程、技能和未确认事实不在这里 |
| `q` | 当前研究问题及说明；每次只针对一个问题排序 |
| `c ∈ C_p` | 导师 `p` 的研究块，最多 6 个 |
| `v_x` | `topic_lexicon.embed(x)` 生成并归一化的向量 |
| `r(x,c)` | 映射到 `[0,1]` 的余弦相似度 |
| `E(p)` | 学生既有经历与导师研究块的最强对应关系 |
| `I(p)` | 当前研究问题与导师研究块的最强对应关系 |
| `S(p)` | 仅供当前请求内排序的值，不是概率 |

### 4.1 基础相似度

$$
\operatorname{cos}(v_x,v_c)=\frac{v_x\cdot v_c}{\lVert v_x\rVert\lVert v_c\rVert},
\qquad
r(x,c)=\frac{1+\operatorname{cos}(v_x,v_c)}{2}.
$$

当前向量是**本地中英文主题词表 + 256 维哈希词袋**的组合，最终做 L2 归一化。模型版本进入 `algorithm_version`。零向量由 provider 单独处理，不应把“无词表命中”误当作学生不适合研究。

### 4.2 双 max 与三种排序模式

$$
E(p)=\max_{e\in E_s}\max_{c\in C_p}r(e,c),
\qquad
I(p)=\max_{c\in C_p}r(q,c).
$$

$$
S_{\text{常规}}(p)=0.7E(p)+0.3I(p),
\qquad
S_{\text{探索}}(p)=I(p),\ E(p)=\mathrm{null},
\qquad
S_{\text{只按经历}}(p)=E(p),\ I(p)=\mathrm{null}.
$$

按实现，`r` 与最终 `S` 保留 4 位小数。页面乘以 100、四舍五入显示“排序分”，不写成“匹配概率”。某位导师的招募状态、学校和申请目的**不进入 `S`**。导师排序只在当前问题、当前学生输入和当前导师语料内可比较；切换问题会发出新的 `/matches` 请求。

### 4.3 手算例子：如何比较两位导师

以下数字是**演示用的假设值**，不是当前 27 位导师的测试结果。表内每格已是变换后的 `r` 值。

| 导师 | 学生经历对研究块的相似度举例 | `E(p)` | 当前研究问题对研究块的相似度举例 | `I(p)` | 常规分 `S(p)` |
| --- | --- | ---: | --- | ---: | ---: |
| 甲 | `0.80, 0.62, 0.40` | `0.80` | `0.72, 0.44` | `0.72` | `0.7×0.80 + 0.3×0.72 = 0.776` |
| 乙 | `0.75, 0.70` | `0.75` | `0.90, 0.52` | `0.90` | `0.7×0.75 + 0.3×0.90 = 0.795` |

因此常规模式中 **乙排在甲前**，虽然甲的最强经历关联更高，乙的研究意向关联弥补了差距。探索模式只比较 `I`，乙仍在前；只按经历时只比较 `E`，甲在前。若两位导师 `S` 完全相同，系统按规范化官方 URL、再按姓名稳定排序，不用“命中块数”打散。

## 5. 证据如何进入结果与邮件

```mermaid
sequenceDiagram
    participant U as 学生
    participant W as 网页
    participant A as FastAPI
    participant S as 内存会话
    participant T as 导师 TXT
    participant M as 匹配计算
    participant D as DeepSeek
    U->>W: 选择当前研究问题
    W->>A: POST /api/v1/matches，发送 questionId
    A->>S: 读取已确认事实与问卷快照
    A->>T: 重新读取导师来源与版本
    A->>M: 过滤、双 max、证据边与排序
    M-->>A: MatchResponse
    A-->>W: 排序值、研究块引句、位置、URL、版本
    W-->>U: 展示候选与可展开证据
    U->>W: 选择导师并请求联系草稿
    W->>A: POST /api/v1/drafts，发送导师/问题/经历/块 ID 与版本
    A->>S: 再次读取当前会话
    A->>T: 再次读取并复核导师来源
    A->>M: 重新计算当前匹配，核对块 ID 和版本
    A-->>W: 双语基础稿及事实清单
    opt 用户明确同意润色
        A->>D: 发送必要且尽力脱敏的文本
        D-->>A: 润色草稿或失败
        A-->>W: 润色稿或保留基础稿
    end
    W-->>U: 编辑、核查、复制或下载
```

匹配结果最多保留每种输入类型的前三条证据边；`evidence_status` 在没有相似度大于 `0.5` 的边时标为 `insufficient_evidence`。这是**证据提示阈值**，不是导师准入阈值或“合格/不合格”的概率判断。网页在给草稿挑选导师研究证据时进一步要求：相似度大于 `0.5`、有短引文、来源 URL 为 `http(s)`。若缺少符合条件的边，仍可写一般性的初次联系邮件，但不能凭空归因导师研究主题。

`/drafts` 再次调用当前匹配流程，不信任旧页面结果或浏览器自行传入的导师正文。服务器核对学生经历 ID 属于本会话所选经历，并核对研究块 ID 与来源版本；找不到当次有效导师时返回过期错误。基础稿与事实清单在当前请求中生成。用户要求润色后，现有代码会检查语言和基本结构，**尚未对模型新增的每句事实做严格的确定性来源校验**，因此仍需人工审核。

## 6. 读图时应注意的实现边界

1. **目前没有实时爬虫。**导师 TXT 是已取得的页面文本模拟；图中的重新读取指重新读取本地 TXT，并在本次运行中结构化。
2. **目前没有学生数据库或向量库。**会话是单进程内存对象，匹配对象不持久化。重新启动服务会使会话失效。
3. **匹配分数没有校准。**双 max 减少“条目越多就加分”的效应，但研究块或经历越多，出现一个偶然高相似值的机会仍可能变化；每位导师最多 6 块只是缓解，不是数学上的完全消偏。
4. **导师来源许可与招生状态需人工核实。**当前 `quote_ok` 和招募状态是本地原型字段，不应直接当作公开产品许可或实时名额证明。只有用户明确排除的研究方向会触发过滤。
5. **外部模型与匹配计算分工不同。**DeepSeek 处理文本抽取、问卷规范化、可选润色和翻译；导师排序的向量与公式在本地 Python 服务中计算。`DEEPSEEK_API_KEY` 不能替代应用自己的 `/matches`、`/drafts` 接口。

## 7. 对照代码的入口

| 内容 | 当前实现位置 |
| --- | --- |
| 四步页面、模式切换、草稿编辑 | [`apps/web/studio.js`](../apps/web/studio.js) |
| HTTP 请求与结果映射 | [`apps/web/gateway.js`](../apps/web/gateway.js) |
| 学生会话与问卷路由 | [`apps/api/app/api/v1/students.py`](../apps/api/app/api/v1/students.py) |
| 学生到匹配契约适配 | [`apps/api/app/student_adapter.py`](../apps/api/app/student_adapter.py) |
| 导师 TXT 读取与结构化 | [`source_reader.py`](../apps/api/app/source_reader.py)、[`faculty_extract.py`](../apps/api/app/faculty_extract.py) |
| 向量与排序公式 | [`topic_lexicon.py`](../apps/api/app/topic_lexicon.py)、[`matching.py`](../apps/api/app/matching.py) |
| 匹配与草稿路由 | [`matches.py`](../apps/api/app/api/v1/matches.py)、[`drafts.py`](../apps/api/app/api/v1/drafts.py) |
| 内存会话与 DeepSeek 调用 | [`session_store.py`](../apps/api/app/services/session_store.py)、[`student_extract.py`](../apps/api/app/services/student_extract.py) |
