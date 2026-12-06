# 学生输入结构化 JSON：当前代码流程

本文说明当前原型如何读取学生简历和问卷自由文本，调用 DeepSeek 生成结构化 JSON。此阶段只负责学生输入解析；生成的 JSON 尚未接入导师匹配。

## 1. 流程图

```mermaid
flowchart TD
    A[简历文件：PDF / DOCX / TXT] --> B[读取文本块及页码/段落位置]
    C[问卷自由文本文件] --> D[读取问卷文字]
    B --> E{是否传入 --deepseek-consent}
    D --> E
    E -- 否 --> X[停止，不调用模型]
    E -- 是 --> F[脱敏简历文本并调用 DeepSeek]
    F --> G[生成简历事实 JSON]
    G --> H[核验引文和来源位置<br/>无依据的事实删除]
    H --> I[脱敏问卷并调用 DeepSeek]
    I --> J[生成问卷 JSON]
    J --> K[本地计算必填项完整性]
    K --> L[组合 StudentDocument JSON]
    L --> M[打印到 stdout<br/>程序不写输出文件]
    M --> N[学生复核事实<br/>选择 1–2 项经历或开启探索模式]
```

简历和问卷分别调用一次模型，按当前代码顺序先处理简历，再处理问卷。LangChain 的 `ChatDeepSeek` 客户端通过配置的 API key 和模型调用 DeepSeek API；默认模型名为 `deepseek-chat`。

## 2. 各步骤的输入与输出

| 步骤 | 实现位置 | 输入 | 输出与逻辑 |
|---|---|---|---|
| 命令行入口 | `preparing/extract_student.py::main` | `--cv` 简历路径、`--questionnaire` 问卷文本路径、`--deepseek-consent` 授权开关 | 读取两个输入文件，调用学生输入提取流程，并将 JSON 打印至终端。没有输出文件参数。 |
| 简历读取 | `apps/api/app/services/resume_reader.py::read_resume` | PDF、DOCX 或 TXT 文件路径 | 返回 `TextBlock` 列表。每块包含文本以及可用的位置：PDF 页码、DOCX/TXT 段落号。 |
| 外部处理授权 | `student_extract.py::_require_external_processing_consent` | 布尔授权值 | 值为 `false` 时抛出 `PermissionError`，不会发起模型请求。 |
| 简历文本准备 | `student_extract.py::_format_cv_blocks`、`_deidentify` | `TextBlock` 列表 | 生成带页码/段落号的文本；尝试遮盖带标签的姓名、地址、学号、邮箱及电话号码等常见标识。 |
| DeepSeek 请求 | `student_extract.py::_invoke_structured` | Prompt、Pydantic schema、文本字段 | 加载环境变量，关闭 LangSmith/LangChain tracing，读取 `DEEPSEEK_API_KEY`，使用 `ChatDeepSeek.with_structured_output(...)` 请求模型并返回 Pydantic 对象。 |
| 简历事实提取 | `student_extract.py::extract_resume` | 简历文本块和授权值 | 提取专业、课程、技能、经历及简历中明确写出的研究兴趣。经历尽量分为任务、方法、结果；模型不得从课程推断能力或编造成果。 |
| 简历事实核验 | `student_extract.py::_ground_resume_facts` | 模型提取结果和原始文本块 | 核对事实引文是否出现在对应页/段。无法核验的事实被丢弃并产生 warning；保留事实获得本次处理使用的 `fact-N` ID，并强制为 `confirmed: false`。 |
| 问卷整理 | `student_extract.py::extract_questionnaire` | 学生填写的自由文本和授权值 | 整理按填写顺序排列的研究问题、PhD/MPhil/RA 联系目的、可选方法/数据偏好及排除项。研究问题获得 `question-N` ID。模型不得替学生补答。 |
| 问卷完整性检查 | `apps/api/app/schemas/student.py::QuestionnaireInput` | 结构化问卷字段 | Pydantic 计算 `missing_required_fields` 和 `questionnaire_complete`。当前必需内容是至少一个研究问题、每个研究问题的说明，以及联系目的。 |
| 组合 JSON | `student_extract.py::combine`、`StudentDocument` | 简历事实和问卷结构 | 组成版本为 `0.2` 的学生输入对象。`selected_experience_fact_ids` 初始为空，`exploration_mode` 初始为 `false`，`resume_review_completed` 初始为 `false`，所以 `ready_for_matching` 初始为 `false`。复核后学生可选择 1–2 项已确认经历，或显式开启探索模式；探索模式不可同时选择经历。 |
| 输出 | `preparing/extract_student.py::main` | `StudentDocument` 对象 | 使用 `model_dump_json(indent=2)` 序列化并打印到 stdout。程序不写 JSON 文件、数据库或缓存。 |

## 3. 输出 JSON 的结构

结构示意如下，字段值会随学生输入变化：

```json
{
  "schema_version": "0.2",
  "resume": {
    "facts": [
      {
        "id": "fact-1",
        "kind": "experience",
        "label": "Synthetic retrieval project",
        "task": "Built a toy retrieval system",
        "method": "Python",
        "result": null,
        "source": {
          "quote": "Built a toy retrieval system using Python.",
          "page": null,
          "paragraph": 2
        },
        "confidence": "high",
        "confirmed": false
      }
    ],
    "warnings": []
  },
  "questionnaire": {
    "research_questions": [
      {
        "id": "question-1",
        "question": "How can synthetic records be searched reliably?",
        "explanation": "Study retrieval quality using invented datasets."
      }
    ],
    "contact_purpose": "PhD",
    "method_or_data_preferences": null,
    "exclusions": null,
    "warnings": [],
    "missing_required_fields": [],
    "questionnaire_complete": true
  },
  "selected_experience_fact_ids": [],
  "exploration_mode": false,
  "resume_review_completed": false,
  "ready_for_matching": false
}
```

学生之后在简历复核流程中确认事实，并选择最多两条已确认的 `experience` 事实，或者明确开启 `exploration_mode`。普通模式下，`StudentDocument` 会校验所选 ID 必须存在、唯一、已确认且类型为经历；课程事实不能填入该经历选择字段。探索模式下不选择经历，匹配服务只按研究意向分排序，并返回 `E: null`，不会把缺少经历伪造成零分。

## 4. 不保存与外部 API 的边界

- 简历和问卷会从输入文件读入内存；程序不另外保存原文副本或解析后的 JSON。
- JSON 打印到 stdout。终端本身可能保留输出；如果使用 shell 重定向，调用者会自行创建输出文件。
- `--deepseek-consent` 授权把尽力脱敏后的简历和问卷文本发送给 DeepSeek。脱敏是 best-effort，不能保证移除所有个人身份信息。
- 当前测试使用模拟模型，不会调用 DeepSeek API。真实调用还需设置 `DEEPSEEK_API_KEY`。
- 本阶段没有网页上传/复核界面、导师解析、匹配算法或推荐结果；`ready_for_matching` 只是学生输入能否进入后续流程的状态字段。

## 5. 本地检查

```powershell
.venv\Scripts\python.exe -m pytest tests\test_student_extract.py -q
.venv\Scripts\python.exe -m ruff check apps\api\app\schemas\student.py apps\api\app\services\student_extract.py preparing\extract_student.py tests\test_student_extract.py
```
