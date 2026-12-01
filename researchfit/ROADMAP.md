# ResearchFit — 执行路线图

> 依据：`5660_group_project_proposal.pdf`（Q1–Q11，8 Nov 2026 已交）
> 一句话目标：学生上传 CV → 得到**每条都能点开来源**的导师 shortlist + 套磁信草稿，且草稿里没有无出处的断言。

---

## 核心设计原则（贯穿所有阶段）

| 原则 | 落地方式 |
|---|---|
| 证据可追溯 | 每条推荐、每条草稿 claim 都必须挂 `source_url` + 页面引文 span |
| 缺证据就说 unknown | 招生状态只有 `open` / `closed` / `unknown` 三态，抓不到就是 `unknown`，绝不推断成"在招" |
| research fit ≠ recruitment status | UI 和数据结构里强制分开两个字段 |
| 不承诺录取 | 只输出"匹配理由 + 信息缺口"，不输出录取概率 |
| 抓取合规 | 只抓公开页面、遵守 robots.txt、限速、不碰登录内容 |

---

## 关键情报：招生状态其实有两层

调研 CUHK 官网时确认的一件事——"在不在招"不是一个字段能说清的，必须拆成两层，否则产品会系统性地误导用户：

| 层 | 证据在哪 | 可信度 | 示例 |
|---|---|---|---|
| **项目层**（申请窗口） | 研究生院 / 院系招生页，公开且明确 | 高 | HKPFS 2027/28 申请截止 **2026-12-01 23:59**；CUHK 研究生院统一申请期 |
| **导师层**（有没有名额/经费） | 极少公开。只在个人主页写 "opening" 或实验室页列 vacancy 时才有 | 低 | 多数页面根本不提 |

所以数据模型里 `phd_recruitment` 只能表达**导师层**，默认 `unknown`；项目层的申请窗口单独存 `programme_window`（起止日期 + 来源 URL）。
UI 上两者分开显示：学生看到的应该是"项目申请期开放中 / 该导师名额未知"，而不是含糊的"招生中"。

> 顺带一个对 Q5/Q10 有用的事实：2026-12-01 就是 HKPFS 2027/28 的截止日。我们做这件事的时间点正好在痛点峰值上，访谈时可以直接问"你今年赶的是什么 deadline"。

---

## 阶段 0 · 数据契约（半天，先做）

先把"一个导师记录长什么样"钉死，后面所有代码都围着它转。

```json
{
  "id": "cuhk-seem-jia-yanwei",
  "university": "CUHK",
  "department": "SEEM",
  "bucket": "fintech",              // fintech | data_science
  "name_en": "Prof. JIA, Yanwei",
  "name_zh": "賈顏瑋",
  "title": "Professor",
  "profile_url": "https://www.se.cuhk.edu.hk/people/academic-staff/prof-jia-yanwei/",
  "lab_url": null,
  "research_topics": ["..."],        // 用页面原话，不改写
  "methods": ["..."],                // deep RL / stochastic control / LLM ...
  "representative_works": [{"title": "...", "venue": "...", "year": 2024}],
  "phd_recruitment": {"status": "unknown", "evidence_url": null, "quote": null},
  "sources": [{"url": "...", "fetched_at": "2026-12-01", "quote": "..."}],
  "last_verified": "2026-12-01"
}
```

验收标准：字段非空率 ≥ 90%；`profile_url` 全部 HTTP 200；`quote` 必须能在抓取下来的正文里 `grep` 到（防 LLM 编造引文）。

---

## 阶段 1 · 导师语料库 v0（现在）

1. **CUHK 10 人**：数科 5 + 金科 5 → `data/supervisors_cuhk.json` + `docs/cuhk_supervisors.md`（已起步）
2. 每人补：profile 页 + 实验室页（若有）+ 2–3 篇代表作
3. 扩到 4 校 × 10 人 = 40 人（CUHK / HKUST / HKU / PolyU）
4. 人工抽查 20%，记录抽查结果

产出：`data/supervisors.json`（40 条），`verified_at` 统一。

---

## 阶段 2 · 抽取管线（1–2 天）

`crawler → HTML 清洗 → LLM 抽取到 schema → 确定性校验`

校验层（这是你们的差异化，别省）：
- 必填字段缺失 → 标 `unknown`，**不猜**
- `profile_url` 逐个 HEAD 请求验活
- 每条 `quote` 回原页面做子串匹配，匹配失败 → 整条记录打回
- 同一人多来源冲突 → 保留两方 + 冲突标记，交人工

产出：可重跑的 `build_corpus.py`（幂等，带缓存）。

---

## 阶段 3 · CV 侧（1–2 天）

上传 PDF/DOCX → 抽取结构化 facts：
`教育背景 / 课程 / 项目经历 / 技能栈 / 论文或竞赛 / 目标方向 / 目标学校`

关键交互：**抽取结果必须让用户逐条确认/修改**。这一步是信任的地基——CV 抽错，后面全错。

产出：`facts.json` + 确认页。

---

## 阶段 4 · 匹配与证据链接（核心，2–3 天）

1. 召回：BM25/关键词 + embedding 混合，先粗排 top-20
2. 重排：LLM 评"CV fact ↔ 导师 evidence"配对，输出打分 + 理由
3. 差距分析：要补什么（缺的课、工具、该读的论文）
4. 呈现：`匹配理由` / `证据链接` / `信息缺口` / `招生状态` 四个独立区块

硬约束：**每个配对必须同时有 CV fact 定位和导师证据 URL**，否则丢弃。

---

## 阶段 5 · 套磁信生成（1–2 天）

- EN 主稿 + 中文对照；中文改动 → 英文同步高亮 diff
- Claim 闸门：生成后逐句检查，无 evidence 引用的句子要么删、要么降级成 `[需你补充]`
- 招生状态若为 `unknown`，草稿里禁止暗示"我看到您在招生"

---

## 阶段 6 · 评测（2 天，决定 Q10 能否兑现）

三组对比：**手工基线 / 通用 AI 基线 / 本产品**
指标：
- median time-to-usable-shortlist（目标：−30%）
- 用户判定的相关性（1–5）
- 引用证据准确率（人工核）
- unsupported claim 数（目标：显著低于通用 AI 基线，这是最能讲的数字）
- 草稿修订轮次

5–8 位同学 pilot，任务顺序随机化，小样本只谈迭代不谈因果。

---

## 阶段 7 · 交付与验证

- 付费测试：20 席 × HKD 99，统计实际转化
- Demo：录屏 + 现场跑一个真实 CV
- 报告里明确写：不承诺录取结果、招生状态以官方页面为准、数据抓取边界

---

## 本周就能推进的三件事

1. 把 CUHK 10 人补齐代表作，跑通"一人一页"的 PDF/HTML 快照存档（后面 quote 校验要用）
2. 定 `schema` 并写 5 个单元测试（缺字段、URL 失效、quote 对不上、冲突来源、招募状态 unknown）
3. 约 3 位同学做"最近一次套磁"复盘访谈，拿到真实耗时基线（Q8 的证据从这里开始，而不是从感觉开始）

---

## 待确认

- [ ] 课程 final deliverable 的准确截止时间与形式（demo / report / 幻灯片），工作区里没有 syllabus
- [ ] 是否要把 CUHK-Shenzhen（数据科学学院 SDS）也纳入语料；proposal 只写"香港四校"
- [ ] Google Scholar / 个人主页抓取的 robots 与 ToS 边界，是否需要改用 OpenAlex 等正规 API 补代表作
