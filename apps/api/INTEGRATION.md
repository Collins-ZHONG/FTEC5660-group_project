# 接入指南：B 和 C 怎么用 A 的匹配服务

给 B（学生画像）和 C（页面/邮件）的 agent 看。所有路径相对仓库根目录。

A 提供三样东西，**没有第四样**：一个 HTTP 端点、一组 Python 模块、一批合成样例。

---

## 0. 十分钟接入（先跑通再动手）

```bash
cd apps/api
python -m app.demo                    # A 的离线模拟，不需要网络
```

能跑出 27 位导师、106 个研究块，说明数据链路是好的。然后：

```python
# Python 直接调用，不经过 HTTP，调试最快
from app.api.v1.matches import DATA_DIR
from app.faculty_extract import extract_all
from app.matching import match, MatchContext
from app.source_reader import read_all
from app.demo import synthetic_student          # 合成学生，仅供调试
from app.schemas import MatchRequest

profiles, statements = read_all(DATA_DIR)
records, report = extract_all(profiles, statements)
student, questionnaire = synthetic_student()
resp = match(MatchRequest(research_question_id="q1", selected_experience_ids=["exp_001"]),
             MatchContext(student=student, questionnaire=questionnaire, professors=records))
print(resp.results[0].supervisor.display_name, resp.results[0].S)
```

要 HTTP：

```bash
cd apps/api
PYTHONPATH=vendor python -m uvicorn app.main:app --reload     # Windows PowerShell: $env:PYTHONPATH="vendor"
curl -X POST http://127.0.0.1:8000/api/v1/matches \
  -H "Content-Type: application/json" \
  -d '{"research_question_id":"q1","selected_experience_ids":["exp_001"]}'
```

`vendor/` 是本地依赖目录、不入库。队友 clone 后要自己 `pip install -r requirements.txt`。

---

## 1. B：往 A 里喂什么

A 只消费两个对象，定义在 `app/schemas.py`，**B 不要改字段名**，要改先三人确认。

### `StudentProfile`

```json
{
  "student_id": "来自认证上下文，不要信任前端传值",
  "confirmed_facts": [
    {"fact_id": "exp_001", "text": "问题—方法—结果 的一句话", "confirmed": true}
  ]
}
```

规则：
- **只有 `confirmed: true` 的事实会进入匹配**。未确认的送进来 → A 返回 `409 unconfirmed_fact`。
- `text` 用「做了什么 + 用什么方法 + 结果」的写法，A 用它算经历分；不要塞姓名/邮箱/电话。
- `fact_id` 在本次会话内唯一即可。

### `QuestionnaireResponse`

```json
{
  "research_questions": [
    {"question_id": "q1", "text": "想研究强化学习在资产配置中的应用", "priority": 1},
    {"question_id": "q2", "text": "想研究图挖掘在金融风控中的应用",   "priority": 2}
  ],
  "purpose": "phd",
  "method_preferences": ["reinforcement learning"],
  "exclude_topics": ["blockchain"]
}
```

规则：
- **1–3 个问题，按优先级排序**。A 默认用第 1 个（`q1`）排主列表；用户在页面上切换问题时，C 用新的 `research_question_id` 再请求一次。
- `question_id` 由 B 生成并保持稳定；`text` 是自由文本，写得具体比写得宽泛好（"强化学习在资产配置" 优于 "AI"）。
- `exclude_topics` 是**硬过滤**，命中即剔除该导师。不要用它表达软偏好。
- `purpose` 目前只影响文案，不参与打分。

### B 的验收

- 未确认事实不出现在任何匹配请求里（自己先过滤，别指望 A 兜底）
- 同一用户重复请求、问题顺序变化，`E`/`I` 不变
- 学生 ID 只从认证上下文取，不接受客户端指定

---

## 2. C：从 A 里拿什么

### 响应结构

```json
{
  "algorithm_version": "0.1.0+topic-lexicon-0.1.0",
  "research_question_id": "q1",
  "mode": "normal",
  "tie_break": "normalized_profile_url_then_name",
  "results": [{
    "rank": 1,
    "supervisor": {
      "supervisor_id": "s_cuhk_seem_jia_yanwei",
      "display_name": "Jia, Yanwei",
      "institution": "CUHK",
      "department": "SEEM",
      "profile_url": "https://www.se.cuhk.edu.hk/...",
      "normalized_profile_url": "se.cuhk.edu.hk/people/academic-staff/prof-jia-yanwei",
      "extraction_depth": "full_page",
      "sparse": false
    },
    "E": 0.900, "I": 0.900, "S": 0.900,
    "evidence_status": "ok",
    "recruitment": {"state": "unknown", "checked_at": "2026-12-01", "source_url": null, "quote": null},
    "evidence": [{
      "student_input_type": "experience",
      "student_input_id": "exp_001",
      "chunk_id": "c2",
      "quote": "Decision Analysis in Financial Engineering",
      "char_start": 812, "char_end": 852,
      "source_url": "https://www.se.cuhk.edu.hk/...",
      "source_version": "sha256:9f2c...",
      "similarity_r": 0.900
    }],
    "gaps": ["该档案未出现「nlp_text」相关内容"]
  }]
}
```

### 五条展示规则（不做就是产品事故）

1. **`mode == "explore"` 时 `E` 是 `null`** —— 界面上不能写 0，也不能画成 0 分的进度条。文案用"按研究兴趣探索"。
2. **`recruitment.state == "unknown"` 不能出现"在招/有名额/诚招"** —— 只显示"招募状态未核实（核查于 2026-12-01）"。只有 `confirmed_open` 才能说开放，且必须同时显示 `checked_at`。
3. **`evidence_status == "insufficient_evidence"` 时不能写"高度匹配"** —— 显示"资料不足，建议自行阅读导师主页"。
4. **`S` 是排序值，不是概率** —— 不显示百分比、不显示"匹配度 90%"。可以显示 `E`/`I` 两个分项，但不要显示权重。
5. **每条理由必须挂证据** —— 页面上写"该导师方向与你相关"时，必须同时展示对应的 `quote`，并链到 `source_url`。没有 `evidence` 的话，什么都不说。

### 错误码 → 前端文案

| HTTP | code | 文案 |
|---|---|---|
| 400 | `invalid_experience_id` | 选中的经历已不存在，请刷新后重选 |
| 404 | `research_question_not_found` | 研究问题已失效，请重新选择 |
| 409 | `unconfirmed_fact` | 还有经历未确认，确认后才能匹配 |
| 409 | `source_version_stale` | 导师资料已更新，请重新匹配 |
| 422 | （Pydantic） | 最多选择 2 段经历 |
| 503 | `source_dir_missing` / `source_dir_empty` | 导师语料暂不可用 |

### mock 用法

`apps/api/samples/match_results_sample.json` 里有 5 个 case，直接读：

```python
import json
data = json.load(open("apps/api/samples/match_results_sample.json"))
case = data["cases"][1]                      # 2 段经历 + q2
html = render(case["response"])              # 你的渲染函数
```

`professor_records_sample.json` 是 3 位导师的完整 `ProfessorRecord`，`coverage_report.json` 是 27 份档案的抽取计数。

### C 的验收

- A 的接口没写完时，用 mock 也能走完"上传 → 确认 → 问卷 → 结果 → 证据 → 草稿"
- 切换研究问题时重新请求，不是本地重排
- 上面五条展示规则在 mock 和真接口上表现一致
- 不把导师对象、`S`、证据写进 localStorage / 数据库 / 日志

---

## 3. 边界：谁都不要越线

- **导师对象只在请求内存里**。不要为了"缓存快一点"把 `ProfessorRecord`、向量、`MatchResult` 落盘——这是产品对外的承诺，不是性能取舍。
- **`app/matching.py` 的排序公式不要改**：`r=(1+cos)/2`、`E=max_e max_c r`、`I=max_c r`、`S=0.7E+0.3I`、同分按规范化 URL 再按姓名。要改先改 `development_guide.md` 第 3 节，再改代码。
- **`app/schemas.py` 是共享契约**：任一字段改名或改语义，必须三人审阅并同步 C 的页面。
- **A 不负责学生数据**：B 的库里不能出现导师表；A 也不读 B 的库。

---

## 4. 出问题先看这三处

| 现象 | 先查 |
|---|---|
| 全部 503 `source_dir_missing` | `matches.py` 的 `DATA_DIR` 是否解析到仓库根的 `data/profs_original` |
| `ImportError: fastapi` | 是否装了依赖；本地是 `PYTHONPATH=vendor` |
| 结果全是 0.5 分 | 学生文本和研究块没有任何主题/词面重合；检查问卷 `text` 是否为空 |
| 同一请求两次结果不同 | 不该发生；先看是否改了 `topic_lexicon.embed` 或换了模型版本 |
