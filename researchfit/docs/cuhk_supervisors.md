# CUHK 导师名单 v0（数科 5 + 金科 5）

> 采集日期：**2026-12-01**｜来源：全部为公开院系页面｜10 条记录的 `profile_url` 当日均返回 HTTP 200 且页面含本人姓名
> 机器可读版：`data/supervisors_cuhk.json`｜字段定义：`schema/supervisor.schema.json`

---

## 一、数科 5 人

| # | 姓名 | 职称 | 院系 | 研究方向（页面原话） | 招生 |
|---|---|---|---|---|---|
| 1 | [林偉 Prof. LAM, Wai](https://www.se.cuhk.edu.hk/people/academic-staff/prof-lam-wai/) | Professor | SEEM | Text Mining、Intelligent Information Retrieval、NLP | unknown |
| 2 | [程鴻 Prof. CHENG, Hong](https://www.se.cuhk.edu.hk/people/academic-staff/prof-cheng-hong/) | Professor · 系主任 | SEEM | Graph Mining、Social Network Analysis | unknown |
| 3 | [王軍輝 Prof. WANG, Junhui](https://www.sta.cuhk.edu.hk/peoples/jwang/) | Professor · 系主任 | Statistics and Data Science | Statistical ML、Network Modelling、Causal Inference | unknown |
| 4 | [李根 Prof. LI, Gen](https://www.sta.cuhk.edu.hk/peoples/ligen/) | Assistant Professor | Statistics and Data Science | Reinforcement Learning、Generative AI | unknown |
| 5 | [James CHENG](https://www.cse.cuhk.edu.hk/~jcheng/) | Professor | CSE | LLM Agents 的评测与 reward 设计、RL 长程推理 | **open** |

**为什么是这五个**：林偉是文本侧（离「用 LLM 读不懂的文档」最近）；程鴻是图挖掘（交易网络/团伙识别）；王軍輝是统计侧的网络与因果；李根是 RL 理论；James CHENG 做 agentic AI——**和你们这个项目本身是同一个题目**，也是唯一一个页面上明写招 2027 年 8 月入学的人。

---

## 二、金科 5 人

| # | 姓名 | 职称 | 院系 | 研究方向（页面原话） | 招生 |
|---|---|---|---|---|---|
| 6 | [李凌飛 Prof. LI, Lingfei](https://www.se.cuhk.edu.hk/people/academic-staff/prof-li-lingfei/) | Professor · 副系主任 | SEEM | Financial Engineering、Mathematical Finance、Computational Finance、**FinTech** | unknown |
| 7 | [高雪峰 Prof. GAO, Xuefeng](https://www.se.cuhk.edu.hk/people/academic-staff/prof-gao-xuefeng/) | Professor | SEEM | RL、Generative Diffusion Models、Financial Engineering | unknown |
| 8 | [楊晨 Prof. YANG, Chen](https://www.se.cuhk.edu.hk/people/academic-staff/prof-yang-chen/) | Associate Professor | SEEM | Financial Technology、Market Frictions、Mathematical Finance | unknown |
| 9 | [賈顏瑋 Prof. JIA, Yanwei](https://www.se.cuhk.edu.hk/people/academic-staff/prof-jia-yanwei/) | Assistant Professor | SEEM | Financial Engineering、RL、Wisdom of the Crowd | unknown |
| 10 | [王海嬰 Prof. WONG, Hoi Ying](https://www.sta.cuhk.edu.hk/peoples/hywong/) | Professor · 理学院副院长 | Statistics and Data Science | Mathematical Finance、Statistical ML、Stochastic Control | unknown |

**为什么是这五个**：李凌飛页面直接写 FinTech，且近年做 deep RL 做指数增强、期权做市；高雪峰是连续时间 RL + 扩散模型理论，做最优执行；楊晨做稳定币设计、杠杆 ETF、高频做市（最"产品"的金融科技题）；賈顏瑋明写"FinTech and data analytics"，2026 年拿了 INFORMS 金融工程与 FinTech 早期职业奖；王海嬰是数学金融 + 深度学习（LOB 交易）的桥。

---

## 三、三个必须知道的事实

**1. 10 个人里只有 1 个明说自己招人。**
James CHENG 的页面写：「Graduate student recruitment (for August 2027 entry)…send your detailed CV and transcript…subject "phd application" or "mphil application"」。其余 9 人是 `unknown`——不是我们没查到，而是公开页面确实没说。
这正是产品的立足点：**学生以为"没写就是没招"，其实大概率只是没人写。** 把它标成 `unknown` 而不是 `closed`，是这个产品诚实的下限。

**2. 招生状态必须分两层，否则一定误导人。**

| 层 | 证据 | 今天的实际情况 |
|---|---|---|
| 项目层 | 研究生院公开页 | **HKPFS 2027/28 申请截止就是今天 2026-12-01 23:59** |
| 导师层 | 个人主页（极少写） | 10 人里 1 人写，9 人 unknown |

所以 UI 不能说"招生中"，只能说"项目申请期开放 / 该导师名额未知"。字段设计里 `phd_recruitment` 只表达导师层，项目窗口单独存。

**3. 金科名单 SEEM 占 4/5，商学院进不来——这是采集问题，不是选题问题。**
`bschool.cuhk.edu.hk` 的教师页返回 HTTP 200，但正文是 JS 渲染，抓下来只有导航栏，无法确认任何一位 Finance 教授。为了不编，就一个都没写。
补法有两条：换成能执行 JS 的抓取（Playwright），或用 OpenAlex 按机构 + 主题反查商学院作者再回页面核对。**这条是下一步的明确工作项。**

---

## 四、原始快照与引文校验

原始网页快照存在本地缓存 `.cache/snapshots/`（已 gitignore，可用 `archive_profs.py fetch` 重建）：一个 URL 一个快照（`.html` 原始字节 + `.txt` 全文 + `.main.txt` 去导航正文 + `00_manifest.json` 记录状态码/sha256/抓取时间/链接图），共 26 个快照。仓库里只保留成品 `data/profs_original/CUHK-*.txt`，由这些快照自动渲染（`tools/to_team_format.py`），不是手抄。

`python researchfit/tools/archive_profs.py verify` 的结果：**12 条引文全部通过**，且每条都命中它**自己声明的那个 URL**（不是文件夹里任意一页）。

这个校验抓出了两类真问题，值得记下来，因为这是 LLM 建语料时最容易犯的错：

1. **拼出来的"引文"** —— 王軍輝、李根、王海嬰三人最初的 quote 是我从院系列表页拼的字段串（`"WANG, Junhui 王軍輝 — Chair — ..."`），不是任何一页的逐字原文。校验直接判 FAIL，已换成各人主页上的逐字连续片段。
2. **弯引号** —— CUHK 页面用的是 `’`（U+2019）而不是 `'`。引文按字符比对会假失败，实际上一个字都没错。现在校验前统一折叠排版标点。

另发现一处**页面与列表不一致**（保留冲突，不擅自和解）：王海嬰的院系列表页写的研究标签是 `Derivatives Pricing / Mathematical Finance / Financial Risk Analysis / Actuarial Science / Stochastic Control / Statistical Machine Learning`，而**个人主页**写的是 `Actuarial Science / Mathematical Finance / Monte Carlo Simulations / Statistical Machine Learning / Stochastic Control`。本文件与 JSON 采用**个人主页**版本（更权威），院系列表页作为第二来源保留在 `sources` 里、`quote` 置空。

---

## 五、覆盖度自查

| 维度 | 结果 |
|---|---|
| 院系分布 | SEEM 6、Statistics and Data Science 3、CSE 1 |
| 职称分布 | Professor 6、Associate 1、Assistant 2、系主任/副系主任 4 |
| 主验证 | 我本人复核 4 条（含全部有争议字段），其余 6 条由子 agent 抓取并记录验证日志 |
| 职称边界 | 已排除 emeritus / honorary / adjunct / practice-track（说明：`research.cuhk.edu.hk` 上的 Seen Meng CHEW 虽写 FinTech，但是 practice-track 且成果稀少，不适合当 RPg 导师，已排除） |
| 代表作 | 9 人有 2–3 篇页面所列论文；James CHENG 的 publications 页是 JS 渲染，**留空而不编** |

---

## 六、下一步（语料库从 10 → 40）

1. **补商学院**：Playwright 抓 `bschool.cuhk.edu.hk`，目标再加 2 位 Finance/金融科技方向的教授
2. **补 CSE**：`cse.cuhk.edu.hk/people/faculty/` 的导航把正文挤掉了，改用 `sitemap.xml` 或个人主页逐个进
3. **扩到 4 校**：HKUST（CSE + ISOM）、HKU（CS + 经管）、PolyU（COMP + AF）各 10 人，同一套 schema
4. **加 `programme_window`**：把四校研究生院的申请窗口（起止日 + 来源 URL）单独建表，与导师记录分离
5. **快照存档**：每条 `sources` 存一份 HTML/PDF 快照，quote 才能离线复核——这是阶段 2 校验层的前提
