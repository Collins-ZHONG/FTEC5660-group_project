# 匹配契约合成 fixture

供 A（匹配服务）与 C（页面）并行开发使用。数据全部为**合成学生资料**；导师姓名与引文取自
`data/profs_original/` 中的真实公开页面，用于验证“引用可回源”。

## 文件

| 文件 | 场景（对应 development_guide.md 第 3 节） | case 数 |
|---|---|---|
| `scenario1_one_experience.json` | ① 一段相关经历 + 一个研究问题 | 1 |
| `scenario2_two_experiences.json` | ② 两段经历 + 三个可切换问题 | 3（q1/q2/q3） |
| `scenario3_explore.json` | ③ 转方向、无选定经历（探索模式） | 1 |

每个文件结构一致：

```json
{
  "scenario": "...",
  "synthetic_student_data": true,
  "contract_version": "0.1.0",
  "cases": [{ "request": {...}, "response": {...} }]
}
```

C 直接取 `cases[i].response` 当 mock 数据渲染即可；`cases[i].request` 是触发该响应所需的请求体。

## 排序契约（guide 第 3 节）

```
r(a,b) = (1 + cos(a,b)) / 2
E(p)   = max_e max_c r(e,c)      e 仅来自学生选定的 1–2 项已确认经历
I(p)   = max_c r(q,c)            q = 当前研究问题
S(p)   = 0.7·E(p) + 0.3·I(p)
```

- 同分依次按 `normalized_profile_url`、`display_name` 稳定排序；**命中块数不参与打散**
- `research_question_id` 默认 `q1`；切换问题时是一次独立请求，不是在同一响应里换排序
- 探索模式（转方向 / 无选定经历）：`E` 为 `null`，`S` 取 `I` 的值，列表只按 `I` 排；**不得把 `E` 写成 0**

## 字段

`results[]` 每项：

| 字段 | 含义 |
|---|---|
| `supervisor` | 会话内 ID、姓名、学校、院系、主页 URL、规范化 URL、采集深度、`sparse`、审核状态 |
| `E` / `I` / `S` | 三项分数，**仅用于排序**，不是概率、不显示百分比 |
| `evidence_status` | `ok` 或 `insufficient_evidence`；后者不得展示匹配理由 |
| `recruitment` | 三态 `confirmed_open` / `confirmed_closed` / `unknown` + 核查日期 + 来源 |
| `evidence[]` | 证据边，每条只连接**一种**学生输入（经历或研究问题）与**一条**导师研究块 |
| `gaps[]` | 准备建议，只能表述为“该 CV 未显示 X” |

`evidence[]` 每项带 `char_start` / `char_end` / `source_version`，用于把引文定位回来源 txt。

## 错误状态（guide 第 3 节要求）

| 场景 | 建议状态码 | code |
|---|---|---|
| 选中的经历 ID 不存在 | 400 | `invalid_experience_id` |
| 送入未确认的 ResumeFact | 409 | `unconfirmed_fact` |
| 来源版本已变 | 409 | `source_version_stale` |
| 读取他人资料 | 403 | `forbidden` |
| 研究问题 ID 不存在 | 404 | `research_question_not_found` |

后两条（无可用导师、向量服务不可用）guide 未规定，建议补充：`422 no_reviewable_supervisors`、`503 embedding_unavailable`。

## 自检

```bash
python tests/fixtures/matches/check_fixtures.py
```

校验 5 项：`S=0.7E+0.3I` 算术、`E`/`I` 能从证据复算、排序键与 rank、证据只连一种输入且引文与
`data/profs_original` 的字符偏移一致、探索模式不伪造 `E`。

修改 fixture 后必须跑通再提交。
