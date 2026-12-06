# ResearchFit 交付物运行与测试指南

适用状态：2026-12-06 的 I01–I06 工作区。本文从仓库根目录 `C:\Users\Collins\Python\FTEC5660\FTEC5660-group_project` 给出 PowerShell 命令。可运行的页面有两种：不调用 API 的本地 mock，以及接 FastAPI 和 DeepSeek 的 live 页。自动测试使用合成文本和模型替身，不调用真实 DeepSeek。

## 1. 环境准备

需要 Python 3.11 或与依赖兼容的版本、Node.js 22+、Chrome 或 Edge。浏览器测试会启动无界面浏览器和临时配置文件；项目根目录的 `.venv` 是预期的 Python 环境。

```powershell
cd C:\Users\Collins\Python\FTEC5660\FTEC5660-group_project
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r apps/api/requirements.txt
node --version
```

若 `.venv` 已存在，跳过创建；安装依赖需网络。根目录 `requirements.txt` 包含 pytest/Ruff/httpx，`apps/api/requirements.txt` 另含 FastAPI 服务运行所需的 Uvicorn。自动化的集成浏览器测试通过合成测试服务器启动真实 ASGI 应用，**无需** Uvicorn 或 DeepSeek 密钥。不要将密钥写入 Git；真实模型调用可使用本机环境变量或被 `.gitignore` 忽略的 `.env`。

## 2. 最快的全套自动验收

从仓库根目录依次运行。下列测试只使用合成 CV、模型替身或离线导师 TXT；不会发送学生资料给外部模型。

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q
node apps/web/test-api.mjs
$env:CHROME_PATH = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
node apps/web/test-browser.mjs
node apps/web/test-live-browser.mjs
node apps/web/test-integrated-browser.mjs
git diff --check
```

若安装在默认 Chrome 路径，可不设置 `CHROME_PATH`；其他位置请改成浏览器可执行文件的实际路径。`test-integrated-browser.mjs` 默认用仓库 `.venv` 的 Python；需改用其他解释器时设置 `PYTHON_PATH`。浏览器测试需要启动子进程及本地端口；在受限执行环境中可能需要允许本机进程启动。`node --test` 也可能因该限制报 `spawn EPERM`，可直接运行 `node apps/web/test-api.mjs`。

| 命令/文件 | 验证内容 | 最近复验结果 |
| --- | --- | --- |
| `pytest -q`：`tests/test_student_extract.py`、`test_student_api.py`、`test_student_adapter.py`、`test_matches_api.py`、`test_demo_no_export.py` | B 提取与同意、会话/HTTP、B→A、真实 A 匹配路由、A demo 禁止输出文件 | 48 passed |
| `test-api.mjs` | C mock 和 HTTP gateway 的方法、字段、cookie 请求配置、结果映射 | 2 passed |
| `test-browser.mjs` | C mock 的三套流程、切题、证据、草稿编辑/下载、清除及不同屏宽 | PASS |
| `test-live-browser.mjs` | 同源合成 HTTP 替身下的 live 页面同意、事实核对、问卷、证据和探索模式 | PASS |
| `test-integrated-browser.mjs` + `tests/live_api_server.py` | **真实页面和 FastAPI 路由、真实 A 匹配**；只有 DeepSeek 入口由合成替身替换；检查课程排除和清除后旧会话 410 | PASS |

需要复核本轮 Python 文件的静态检查时，运行：

```powershell
.\.venv\Scripts\python.exe -B -m ruff check tests/test_demo_no_export.py tests/live_api_server.py tests/manual_deepseek_smoke.py tests/test_matches_api.py tests/test_student_api.py tests/test_student_adapter.py apps/api/app/demo.py apps/api/app/main.py apps/api/app/api/v1/matches.py apps/api/app/api/v1/students.py apps/api/app/api/v1/student_schemas.py apps/api/app/services/session_store.py apps/api/app/services/resume_reader.py apps/api/app/services/student_extract.py apps/api/app/student_adapter.py apps/api/app/student_schemas.py
node --check apps/web/gateway.js
node --check apps/web/studio.js
node --check apps/web/test-integrated-browser.mjs
```

这组是本轮相关文件的门槛；整个 `apps/api/app` 的扩大 Ruff 检查仍可能报告未改动 A 模块的旧样式告警，不应混作本轮功能失败。`-B` 避免生成 Python 字节码，`-p no:cacheprovider` 避免 pytest 缓存。浏览器测试临时配置在系统临时目录，脚本结束时清理。

## 3. 逐项运行交付物

### A：导师文本结构化与离线匹配

从仓库根目录进入 API 目录运行：

```powershell
cd apps/api
..\..\.venv\Scripts\python.exe -B -m app.demo
cd ..\..
```

预期输出包含 `Read 27 supervisor files, skipped 3 statement files`、`106 research chunks; offset check 106 passed / 0 failed`、五个合成情景，以及 `score recomputation 50 passed / 0 failed`。demo 只打印数量和状态，不导出导师对象或匹配 JSON；`tests/test_demo_no_export.py` 会拦截写盘调用以防回归。`data/profs_original/` 必须存在，且保持只读输入。

### B：学生输入 JSON 的命令行预览

`preparing/extract_student.py` 是独立的早期原型：从 CV 和问卷文本读取，再调用真实 DeepSeek，把 `StudentDocument` JSON 打印到 stdout。**它不是离线测试，也不是网页 API**。仅在你明确同意发送合成内容、已设置密钥时运行：

```powershell
.\.venv\Scripts\python.exe -B -m preparing.extract_student --cv tests\fixtures\synthetic_cv.txt --questionnaire tests\fixtures\synthetic_questionnaire_answers.txt --deepseek-consent
```

不加 `--deepseek-consent` 会在模型调用前停止。输出含完整结构化学生文本，即使是合成材料也不要无意重定向到文件；真实 CV 更不能用于普通演示。CV 事实初始 `confirmed=false`，此命令不会自动完成学生复核或匹配。测试该提取器的安全离线路径用 `pytest tests/test_student_extract.py`，无需密钥。

### C：完全离线的网页 mock

直接用 Chrome/Edge 打开 `apps/web/index.html`，或在 `apps/web` 目录启动静态服务器：

```powershell
cd apps/web
..\..\.venv\Scripts\python.exe -m http.server 8000 --bind 127.0.0.1
```

然后打开 `http://127.0.0.1:8000/`。此模式显示“本地演示”，可选三套合成学生情景，按行解析 TXT/粘贴文本，完成事实确认、问卷、匹配、双语模板编辑和清除。mock 用关键词和三份 HKUST 导师页面摘录，**不等于 A 的正式排序，也不调用 DeepSeek**。关闭服务器用 `Ctrl+C`。从静态服务器打开的根路径 `/` 仍是 mock；只有 FastAPI 提供的 `/app/` 进入 live。

### 本地 live 页面：真实学生 API 与匹配服务

先安装两份依赖，设置本机 `DEEPSEEK_API_KEY`（或在被忽略的 `.env` 中配置），再从 API 目录运行单进程服务：

```powershell
cd apps/api
..\..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

浏览器打开 `http://127.0.0.1:8000/app/`。页面与 API 同源，`config.js` 会选择 `/api/v1`。按以下顺序操作：

1. 粘贴 CV 或上传 PDF/DOCX/TXT；确认本次把尽力脱敏后的 CV 文本发送给 DeepSeek。无同意不会调用模型。API 返回带原句定位的事实，初始均未确认。
2. 编辑事实并逐项勾选确认，保存后进入研究偏好。课程等非经历事实可以核对，但在常规模式下只能从 `experience` 中选 1–2 项；也可明确选择转方向探索。
3. 填写 1–3 个具体研究问题及各自说明，选择 PhD/MPhil/RA，可填方法偏好和明确排除项。确认本次把问卷发送给 DeepSeek；页面使用后端规范化结果，问题 ID 和顺序保持不变。
4. 查看导师结果，切换问题会重新请求 `/matches`。展开每位导师的证据，可见学生输入、导师原句、来源链接、版本和招募状态。探索结果显示 `E=null`；`unknown` 招募状态显示待核实。
5. 点击“清除本次资料”删除内存会话。旧 cookie 再请求匹配会返回 410；重开页面应重新上传。服务重启、30 分钟闲置也会使会话失效。

live 页面目前**没有**可用的草稿与翻译 API；结果页不会展示可操作的起草按钮。运行 `Ctrl+C` 结束服务。此本地原型只适合单进程；不要以多个 worker 启动，进程之间没有共享学生会话。若未安装 Uvicorn，会出现 `No module named uvicorn`，请完成第 1 节的依赖安装。

## 4. 单独的 DeepSeek smoke test

`tests/manual_deepseek_smoke.py` 只发送脚本内固定的合成 CV 和两条合成研究问题，核对事实引文、问题 ID/顺序及问卷完整性；它不打印模型 JSON，也不会被 pytest 自动收集。此测试会产生**真实外部 API 请求**，必须先取得本次明确同意并已配置密钥，再手动执行：

```powershell
.\.venv\Scripts\python.exe -B -m tests.manual_deepseek_smoke --deepseek-consent
```

此前单独执行的成功记录为 `verified_facts=1`、`grounded=True`、`question_count=2`、`ordered_ids_ok=True`、`questionnaire_complete=True`。自动回归时不要重复此命令；首次在受限沙箱中运行可能因网络失败，不能将那种失败直接归为提取逻辑问题。不要用真实 CV 做 smoke test。

## 5. 数据与交付检查

```powershell
git status --short
git diff --check
git status --short apps/api/samples
```

当前三个旧 `apps/api/samples/*.json` 在工作区中显示为删除，尚未提交；A demo 已无重新生成它们的路径。普通提交会使这些文件从新分支版本消失，但不会清除 Git 历史里的旧版本。`data/profs_original/` 是允许保留的原始只读测试输入。学生 CV、学生结构化输出、导师结构化对象及匹配结果不应成为新增文件、缓存或含正文的日志。若需临时辅助验收脚本，放在被 `.gitignore` 忽略的 `.pytest_cache/`；永久项目回归测试在 `tests/` 或 `apps/web/`。

## 6. 常见问题与当前限制

| 现象 | 核对项 |
| --- | --- |
| `No module named uvicorn` | 安装 `apps/api/requirements.txt`；自动集成测试不依赖 Uvicorn。 |
| `DEEPSEEK_API_KEY is missing` 或 live 提取返回 502 | 核对本机密钥与外部网络；自动测试应使用模型替身。不要打印密钥或学生文本。 |
| 浏览器测试找不到 Chrome | 将 `CHROME_PATH` 指向实际 Edge/Chrome 可执行文件。 |
| `spawn EPERM`、本地端口或浏览器启动失败 | 执行环境限制了子进程；在允许本地进程的终端运行测试。 |
| `session_required` / `session_expired` | 先上传 CV；使用同一浏览器会话；确认没有清除、重启 API 或超过 30 分钟闲置。 |
| `resume_review_required` / `questionnaire_incomplete` | 逐条确认事实，并补齐研究问题说明及申请目的。 |
| `invalid_experience_id` / `explore_selection_conflict` | 仅选已确认经历；探索模式不能同时选经历，课程不能作为经历。 |
| 结果看不到起草按钮 | live 草稿/翻译未接入；mock 的邮件仅供 UI 演示。 |

本指南覆盖 I01–I06 的当前交付物，不代表云部署、真实抓取、真实 CV 试点、live 联系邮件或翻译服务已完成。
