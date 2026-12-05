# ResearchFit · C 端本地演示

双击同目录的 `index.html`，用 Chrome 或 Edge 打开即可。网页无安装步骤，字体、样式、脚本和测试输入均在本地。也可以在本目录运行 `python -m http.server 8000 --bind 127.0.0.1` 并打开 http://127.0.0.1:8000 。

## 三分钟演示

1. 选择「跨方向比较」，逐条核对两段经历并勾选确认，进入研究偏好页。
2. 确认三个问题和申请目标，查看匹配导师。依次切到第 2、3 个问题，比较榜首和展开的来源依据。
3. 为一位导师起草邮件。左右两栏独立编辑，展开「对照初稿」检查改动，核对事实后复制或下载。
4. 清除资料，再选「转方向探索」。结果只显示意向分。输入完全无关的问题可以演示资料不足。

本地样例只摘录三份 HKUST TXT 的研究方向，来源定位和核查日期随结果返回。样例招募均为未知。关键词分数只检验交互，不能解释为匹配准确率或录取机会。离线接收 TXT 或粘贴文本，按行拆分，申请方法偏好和排除项只随问卷传递。模板保留研究问题、经历和导师原文，不对自由编辑后的文本做机器翻译。草稿初始事实有引用清单；手动新增的内容由本人核查。演示不保存资料、不自动发信。

## 与 A/B 联调

`studio.js` 管理显示与编辑状态；所有数据操作均通过 `gateway.js`。默认 `config.js` 的 API 地址为空，调用内存模拟实现。真实服务就绪后，通过同源 HTTP 提供页面和 API，将地址设为 `/api/v1`。真实模式会发送学生资料，仅在约定好身份认证、上传和保留策略后使用。用户身份由服务端会话取得；草稿/翻译调用前另行询问处理同意。服务端需独立复核同意、事实归属、来源及会话版本。前端确认框只用于交互。

以下是 C 提议的调用约定，待三人共同冻结。字段结构调整集中改适配层。可用开发者工具在本地模式查看页面动作，或直接用下述测试重放示例。

| 服务 | 请求 | 成功响应 |
| --- | --- | --- |
| B · POST /resumes | multipart 的 file 或 text | {facts: [{id, text, location, confirmed}]} |
| B · PATCH /profile | {facts} 含编辑内容与确认状态 | {facts} 服务端确认后的事实 |
| B · PUT /questionnaire | {questions: [{id,text,detail}], factIds, goal, explore, methods, exclusions}，数组顺序表示优先级 | 已保存问卷，或 204 |
| A · POST /matches | {questionId}，服务端读取本人的已确认资料与问卷 | {algorithmVersion,mode,rows} |
| C · POST /drafts | {sessionId,professorId,questionId,factIds,chunkId,sourceVersion,purpose,languages,consent} | {en,zh,claims: [{text,source}]} |
| C · POST /drafts/translate | {text,target,consent} | {text} 替换预览 |
| B · DELETE /account/data | 无请求体 | 204 |

一条 rows 样例见下。当前 UI 使用每人一条主要研究证据的展示结构。A 的完整证据边或多研究块结构可在适配层映射；选择多块起草时需扩展 UI。分数显示使用服务返回的单位，演示的整数分与正式算法需要在联调时统一。探索模式 E=null，空结果 rows=[]。401/403/410/422 和服务失败均有界面反馈。正式服务需要在后端复查手动编辑稿及其证据，新增翻译、认证和账户持久化分别由相应服务提供。

```json
{"id":"wu","name":"Li-Xin Wu","school":"HKUST","dept":"数学系","sessionId":"mock-3-q1","questionId":"q1","chunkId":"wu-research","quote":"Fixed-Income and Credit Derivatives Modeling","url":"https://mafm.hkust.edu.hk/node/77","location":"HKUST-Wu, Lixin.txt · S2","version":"2026-12-02","recruitment":"unknown","E":46,"I":46,"score":46,"factIds":["f0"],"intentHit":true,"gaps":["仅收录一条研究方向摘录"]}
```

## 测试

在本目录执行（Node 22 或以上）

```powershell
node --test test-api.mjs
node test-browser.mjs
```

浏览器测试使用本机 Chrome 的临时配置。其他安装位置可用环境变量 `CHROME_PATH` 指定 Chrome 或 Edge。测试实际打开页面，操作三套合成场景，检查证据链接、草稿编辑、下载文件内容、删除、空结果恢复及手机/桌面宽度。接口测试使用内存和 HTTP 替身；真实 A/B 后端联调待各方服务就绪。
