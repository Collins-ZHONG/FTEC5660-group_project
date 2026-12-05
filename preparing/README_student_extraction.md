# Student input to transient JSON

This first-stage prototype reads a CV and free-text questionnaire answers, sends their best-effort deidentified text to DeepSeek only with explicit consent, and returns a structured JSON document on stdout. It does not write the CV text, extracted JSON, or questionnaire answers to a local output file, database, or cache. The JSON is an in-memory API response for the next matching step. Do not redirect stdout to a file if local retention is not wanted.

Run from the repository root with Python 3.11 and the project virtual environment:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m preparing.extract_student --cv tests\fixtures\synthetic_cv.txt --questionnaire tests\fixtures\synthetic_questionnaire_answers.txt --deepseek-consent
```

Set `DEEPSEEK_API_KEY` in the process environment or a local `.env` file. The `--deepseek-consent` flag authorizes sending both the CV and questionnaire answer text to DeepSeek. Without the flag, the program stops before any model call. Use synthetic material for tests and demos; the bundled fixtures are invented.

The returned document has separate `resume` and `questionnaire` sections. CV facts include courses, skills, and experiences with a short source quote and page/paragraph location. All CV facts start with `confirmed: false`; a student must review them before matching. Unsupported or ungrounded facts are dropped. Questionnaire answers are normalized into ranked research questions, contact purpose, optional method/data preferences, and exclusions. The program computes `missing_required_fields` and `questionnaire_complete`; it does not fill gaps by guessing. `selected_experience_fact_ids` and `exploration_mode` are separate top-level student choices, not AI-extracted questionnaire content. They initially contain no selection and `exploration_mode: false`; after review, the student either selects 1–2 confirmed experiences for normal matching or explicitly enables exploration mode. Exploration mode cannot contain selected experiences and makes the matching service rank by research-interest score only (`E: null`, `S = I`).

The CV deidentification is best-effort and cannot guarantee removal of every personal identifier. DeepSeek is an external service and receives the text only after the explicit consent flag is supplied. LangSmith/LangChain tracing is disabled. The application does not persist the returned JSON; stdout may still be retained by a terminal or by shell redirection chosen by the caller.

Run the offline checks with:

```powershell
.venv\Scripts\python.exe -m pytest tests\test_student_extract.py -q
```
