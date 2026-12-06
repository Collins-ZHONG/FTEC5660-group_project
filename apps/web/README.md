# ResearchFit · C 端本地演示

双击同目录的 `index.html`，用 Chrome 或 Edge 打开即可。网页无安装步骤，字体、样式、脚本和测试输入均在本地。也可以在本目录运行 `python -m http.server 8000 --bind 127.0.0.1` 并打开 http://127.0.0.1:8000 。

## 三分钟演示

1. 选择「跨方向比较」，逐条核对两段经历并勾选确认，进入研究偏好页。
2. 确认三个问题和申请目标，查看匹配导师。依次切到第 2、3 个问题，比较榜首和展开的来源依据。
3. 为一位导师起草邮件。英文界面显示英文稿，中文界面显示中英双栏。展开「对照初稿」检查改动，核对事实后复制或下载。
4. 清除资料，再选「转方向探索」。结果只显示意向分。输入完全无关的问题可以演示资料不足。

本地样例只摘录三份 HKUST TXT 的研究方向，来源定位和核查日期随结果返回。样例招募均为未知。关键词分数只检验交互，不能解释为匹配准确率或录取机会。离线接收 TXT 或粘贴文本，按行拆分，申请方法偏好和排除项只随问卷传递。模板保留研究问题、经历和导师原文，不对自由编辑后的文本做机器翻译。草稿初始事实有引用清单；手动新增的内容由本人核查。演示不保存资料、不自动发信。

## 与 A/B 联调

从仓库根目录安装依赖并启动单进程 API，然后打开 http://127.0.0.1:8000/app/ 。此地址由 FastAPI 同源提供页面和 `/api/v1`；直接打开 `index.html` 仍使用合成 mock。

```powershell
python -m pip install -r apps/api/requirements.txt
cd apps/api
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

live 页面接受 PDF、DOCX、TXT 或粘贴文本。提交简历前会单独询问是否同意发送文本给 DeepSeek 提取事实；提交问卷前会再次询问是否同意发送研究问题、说明、申请目标、偏好和排除项供 DeepSeek 整理。后端也验证每次同意。脱敏仅尽力处理，不能保证完全去标识化。真实模型调用需要本机配置 `DEEPSEEK_API_KEY`；自动测试使用合成资料和模型替身。

学生可编辑并确认简历事实，随后可多选或全选已确认的经历。课程等其他事实默认折叠。研究问题留空时只按经历分排序，跳过 DeepSeek 问卷整理。填写具体研究问题时附上背景说明；探索模式至少需要一个感兴趣的方向。页面显示规范化后的问题，按原顺序切换；结果显示 A 返回的证据边、招募状态和排序分。探索模式不显示经历分；未知招募状态显示为待核实。分数仅供当前导师语料内比较。

学生资料仅在 API 单进程内存会话中保留，空闲 30 分钟后过期。清除本次资料会删除该会话并使 cookie 失效。刷新页面会清空页面状态，但服务端会话持续到清除或过期。live 模式使用当前会话资料及可用的导师依据起草邮件，也可选择 DeepSeek 润色。中文模式可直接翻译并更新英文稿，或开启自动同步。发送中文稿前会征求同意。核对后可复制或下载。

`studio.js` 管理显示与编辑状态；`gateway.js` 将 B 的事实和 A 的响应转成页面模型。当前调用契约如下。

| 服务 | 请求 | 成功响应 |
| --- | --- | --- |
| B · POST /resumes | multipart 的 file 或 text，加 `deepseek_consent=true` | `{facts: [{id,kind,text,location,confirmed}], warnings}`；设置短时会话 cookie |
| B · PATCH /profile | `{facts}` 含原有 ID、编辑内容与确认状态 | `{facts}` 服务端确认后的事实 |
| B · PUT /questionnaire | `{questions: [{id,text,detail}], factIds, goal, explore, methods, exclusions, deepseek_consent:true}`；数组顺序表示优先级 | 规范化问卷与 `ready_for_matching` |
| A · POST /matches | `{questionId}`，服务端读取当前会话的已确认资料与问卷 | A 的 `MatchResponse`；gateway 转成 `{algorithmVersion,mode,rows}` |
| B · DELETE /account/data | 无请求体 | 204；清除当前内存会话 |

以下 rows 样例是 mock 数据。live 模式展示 A 返回的全部证据边，包括学生输入 ID、导师原句、URL、块 ID、来源版本和位置。gateway 将 A 的 0–1 分值显示为 0–100 整数；探索模式 `E=null`，空结果 `rows=[]`。401/403/410/422 和服务失败均有界面反馈。

```json
{"id":"wu","name":"Li-Xin Wu","school":"HKUST","dept":"数学系","sessionId":"mock-3-q1","questionId":"q1","chunkId":"wu-research","quote":"Fixed-Income and Credit Derivatives Modeling","url":"https://mafm.hkust.edu.hk/node/77","location":"HKUST-Wu, Lixin.txt · S2","version":"2026-12-02","recruitment":"unknown","E":46,"I":46,"score":46,"factIds":["f0"],"intentHit":true,"gaps":["仅收录一条研究方向摘录"]}
```

## 测试

在本目录执行（Node 22 或以上）

```powershell
node --test test-api.mjs
node test-browser.mjs
node test-live-browser.mjs
node test-integrated-browser.mjs
```

浏览器测试使用本机 Chrome 的临时配置。其他安装位置可用环境变量 `CHROME_PATH` 指定 Chrome 或 Edge。`test-browser.mjs` 检查三套 mock 场景、草稿、删除和不同屏宽；`test-live-browser.mjs` 使用同源合成 HTTP 替身检查 live 页面的同意、事实核对、问题切换和证据。`test-integrated-browser.mjs` 则在临时端口启动 `tests/live_api_server.py`，由真实 FastAPI 路由处理页面和学生请求、由 A 的实际匹配服务排序，模型调用使用替身，同时验证草稿、翻译预览与下载。它也检查课程不可作为经历、探索模式互斥和清除后旧会话拒绝。默认使用仓库 `.venv` 的 Python；其他环境可设置 `PYTHON_PATH`。`test-api.mjs` 检查 gateway 映射。自动测试均不调用真实 DeepSeek。

外部 DeepSeek smoke test 独立执行，须先取得本次明确同意并在本机配置密钥。脚本只使用固定合成文本，不输出模型 JSON：

```powershell
.\.venv\Scripts\python.exe -m tests.manual_deepseek_smoke --deepseek-consent
```
