# I06 集成验收交接

日期：2026-12-06。依据 `student_matching_integration_plan.md` 的 I06；测试材料均为合成文本。

## 复现命令

从仓库根目录运行：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check tests/test_demo_no_export.py tests/live_api_server.py tests/manual_deepseek_smoke.py tests/test_matches_api.py tests/test_student_api.py tests/test_student_adapter.py apps/api/app/demo.py apps/api/app/main.py apps/api/app/api/v1/matches.py apps/api/app/api/v1/students.py apps/api/app/api/v1/student_schemas.py apps/api/app/services/session_store.py apps/api/app/services/resume_reader.py apps/api/app/services/student_extract.py apps/api/app/student_adapter.py apps/api/app/student_schemas.py
node apps/web/test-api.mjs
$env:CHROME_PATH='C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
node apps/web/test-browser.mjs
node apps/web/test-live-browser.mjs
node apps/web/test-integrated-browser.mjs
git diff --check
```

离线 demo 现只在内存中完成检查，不导出导师或匹配结果：

```powershell
cd apps/api
..\..\.venv\Scripts\python.exe -m app.demo
```

外部模型 smoke test **单独征得同意后**才运行；仅发送脚本内固定合成 CV 与两条问题，不用真实简历，不加入自动测试：

```powershell
.\.venv\Scripts\python.exe -m tests.manual_deepseek_smoke --deepseek-consent
```

## 本次结果

- Python：48 passed（含 demo 无写盘回归）；本轮相关 Python 文件 Ruff 通过；gateway：2 passed。
- mock 浏览器三套流程、同源 HTTP 替身浏览器及真实 FastAPI + 合成模型 + A 匹配浏览器测试均通过。
- 真实路由联调覆盖上传、事实编辑与确认、课程排除、问卷、问题切换、常规和探索匹配、证据展示、清除及旧会话 410；拒绝简历/问卷 DeepSeek 同意时浏览器不发请求。
- A 离线 demo：27 位导师，106 条研究块定位通过，50 项评分复算通过；现已移除原有 JSON 导出路径和三个已跟踪样例文件。
- 经单独同意的 DeepSeek smoke test：1 条合成 CV 事实回源，两条合成问题 ID 和顺序保持，问卷完整。
- 文件清单审计未发现新增学生 CV、学生 JSON 或正文日志；A 的结构化导师与匹配样例已移除。`git diff --check` 无格式错误。

## 边界与交接

`matching.py` 未改；`studio.js` 在 I05 为同意提示、经历选择、证据展示和 live 草稿禁用做过改动。I06 新增了 `tests/live_api_server.py`、`apps/web/test-integrated-browser.mjs` 和仅供手动执行的 `tests/manual_deepseek_smoke.py`；更新了 Web/API 运行说明。既有 I01–I05 未提交改动均保留。

本地服务使用单进程、30 分钟闲置过期的内存会话，没有学生账户数据库。live 页面的草稿和翻译服务尚未接入；页面提供核查证据和自行联系提示。整个 `apps/api/app` 的扩展 Ruff 检查仍报告 11 条既有 A 模块样式告警；本轮相关文件单独检查通过。
