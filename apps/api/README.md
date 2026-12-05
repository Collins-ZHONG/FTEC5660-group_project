# apps/api —— A（导师与匹配）交付物

对应 `development_guide.md` 第 4 节的 A01–A07。导师对象、向量、匹配结果只存在于请求内存，
不写数据库、不写缓存、不写日志；`samples/` 是开发期一次性导出的合成样例，不是运行时写入。

## 模块

| 文件 | 任务 | 职责 |
|---|---|---|
| `app/source_reader.py` | A01 | 只读 TXT 适配器；区分 27 份导师档案与 3 份 `statemen-*`；带错误码 |
| `app/faculty_extract.py` | A02–A04 | 研究块抽取与归一化、招募三态、覆盖报告 |
| `app/topic_lexicon.py` | A05 | 可替换向量 provider 的本地实现（主题词表 + 词袋哈希） |
| `app/matching.py` | A06–A07 | 双 max、0.7E+0.3I、问题切换、探索模式、证据边 |
| `app/schemas.py` | 契约 | `ProfessorRecord` / `MatchResult` / `MatchRequest` 等 Pydantic 模型 |
| `app/api/v1/matches.py` | A07 | `POST /api/v1/matches` |
| `app/demo.py` | 纵向模拟 | 27 份 TXT → 排序 → 证据，导出 `samples/` |

## 运行

```bash
cd apps/api
python -m app.demo          # 离线纵向模拟，不需要网络与 FastAPI
```

需要 API 时：

```bash
pip install -r requirements.txt
uvicorn app.api.v1.matches:router --reload   # 路由已含 /api/v1 前缀
```

## 排序契约

```
r(a,b) = (1 + cos(a,b)) / 2
E(p)   = max_e max_c r(e,c)        e 仅来自学生选定的 1–2 项已确认经历
I(p)   = max_c r(q,c)              q = 当前研究问题
S(p)   = 0.7·E(p) + 0.3·I(p)
```

同分依次按 `normalized_profile_url`、`display_name` 稳定排序；命中块数不参与打散。
探索模式（转方向 / 无选定经历）只按 `I` 排，`E` 为 `null`，不得写成 0。

## 当前结果（27 份档案）

- 研究块 106 个，每人 1–6 个；**106/106 的引文都能按 `char_start`/`char_end` 定位回来源 txt**
- 只有 1 份 `sparse`（HKUST Yao Yuan，原文只有一条）
- 招募：`confirmed_open` 3（James Cheng、Reynold Cheng、Yuan Cao）、`confirmed_closed` 1（Junxian He）、`unknown` 23
- 其余 23 位一律 `unknown`，不从研究方向推断

## 错误码

| code | 状态码 | 触发 |
|---|---|---|
| `invalid_experience_id` | 400 | 选中的经历 ID 不存在 |
| `unconfirmed_fact` | 409 | 选中的经历尚未确认 |
| `research_question_not_found` | 404 | 问题 ID 不存在 |
| `source_version_stale` | 409 | 来源版本已变（草稿复核时使用） |
| `source_dir_missing` / `source_dir_empty` | 503 | 数据目录不可用 |

## 已知限制

1. `topic_lexicon` 是可审阅的工程起点，不是语义模型：同一维度命中会给出偏高相似度，排序只是
   词表基线。换多语言 embedding 时只替换 `embed()`，`matching.py` 不动。
2. `POST /api/v1/matches` 依赖 FastAPI，本地未安装，尚未跑通；核心链路已由 `app.demo` 覆盖。
3. 学生画像与问卷目前由 `get_match_context()` 的 stub 提供，需接 B 的 profiles 服务。
4. `r=(1+cos)/2` 把无关文本抬到 0.5 分，分数区间集中在 0.5–0.9，界面不宜显示为百分比。
