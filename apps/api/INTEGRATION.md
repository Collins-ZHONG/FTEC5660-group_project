# Integration guide: how B and C use A's matching service

Written for the B (student profile) and C (web / drafts) agents. All paths are relative to the repository root.

A provides one HTTP endpoint and Python modules. Synthetic scenarios are generated in memory.

---

## 0. Ten-minute start

```bash
cd apps/api
python -m app.demo                    # A's offline slice, no network required
```

If it prints 27 supervisors and 106 research chunks, the data path is healthy. Then:

```python
# Call it in-process, no HTTP, fastest for debugging
from app.api.v1.matches import DATA_DIR
from app.faculty_extract import extract_all
from app.matching import match, MatchContext
from app.source_reader import read_all
from app.demo import synthetic_student          # synthetic student, for debugging only
from app.schemas import MatchRequest

profiles, statements = read_all(DATA_DIR)
records, report = extract_all(profiles, statements)
student, questionnaire = synthetic_student()
resp = match(MatchRequest(research_question_id="q1", selected_experience_ids=["exp_001"]),
             MatchContext(student=student, questionnaire=questionnaire, professors=records))
print(resp.results[0].supervisor.display_name, resp.results[0].S)
```

With HTTP:

```bash
cd apps/api
PYTHONPATH=vendor python -m uvicorn app.main:app --reload     # PowerShell: $env:PYTHONPATH="vendor"
curl -b cookies.txt -X POST http://127.0.0.1:8000/api/v1/matches \
  -H "Content-Type: application/json" \
  -d '{"questionId":"q1"}'
```

`cookies.txt` must contain the session cookie obtained through the resume upload and used for
the profile and questionnaire steps. The HTTP route reads the student's reviewed data from that
session; the in-process `synthetic_student()` example above remains an offline debugging example.

`vendor/` holds the local dependencies and is not committed. After a fresh clone run
`pip install -r requirements.txt`.

---

## 1. B: what to feed A

A consumes exactly two objects, both defined in `app/schemas.py`. **Do not rename fields**; any change
needs all three members to agree first.

### `StudentProfile`

```json
{
  "student_id": "taken from the auth context, never from the client",
  "confirmed_facts": [
    {"fact_id": "exp_001", "text": "one sentence: task - method - result", "confirmed": true}
  ]
}
```

Rules:
- **Only `confirmed: true` facts enter matching.** Sending an unconfirmed one returns `409 unconfirmed_fact`.
- `text` should read as "did X, using method Y, with result Z"; A scores experiences on it. Do not include
  names, email addresses or phone numbers.
- `fact_id` only needs to be unique within the session.

### `QuestionnaireResponse`

```json
{
  "research_questions": [
    {"question_id": "q1", "text": "reinforcement learning for portfolio allocation", "priority": 1},
    {"question_id": "q2", "text": "graph mining for financial risk control",       "priority": 2}
  ],
  "purpose": "phd",
  "method_preferences": ["reinforcement learning"],
  "exclude_topics": ["blockchain"]
}
```

Rules:
- **1 to 3 questions, ordered by priority.** A ranks the main list with the first one (`q1`); when the
  user switches question in the UI, C issues a new HTTP request with the new `questionId`.
- `question_id` is stable within the session; `text` is free text, and specific beats broad
  ("reinforcement learning for portfolio allocation" beats "AI").
- `exclude_topics` is a **hard filter**: a professor whose text contains one is dropped. Do not use it for
  soft preferences.
- `purpose` currently only affects copy, not scoring.

### B's acceptance

- No unconfirmed fact appears in any match request (filter on your side, do not rely on A to catch it)
- Repeating the same request, or reordering questions, leaves `E` and `I` unchanged
- Student ID comes from the auth context only, never from a client-supplied value

---

## 2. C: what to read from A

### Response shape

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
    "gaps": ["No coverage of topic: nlp_text"]
  }]
}
```

### Five display rules (breaking one is a product incident)

1. **When `mode == "explore"`, `E` is `null`.** Do not render it as 0 and do not draw a zero-length bar.
   Use copy such as "exploring by stated interest".
2. **When `recruitment.state == "unknown"`, the word "open" or "recruiting" must not appear.** Show
   "recruitment status unverified (checked 2026-12-01)". Only `confirmed_open` may be presented as open,
   and it must show `checked_at` alongside.
3. **When `evidence_status == "insufficient_evidence"`, never write "strong match".** Show
   "insufficient evidence, consider reading the supervisor's page yourself".
4. **`S` is a ranking value, not a probability.** No percentage, no "90% match". Showing `E` and `I` as
   separate components is fine; do not show the weights.
5. **Every stated reason needs its evidence.** When the page says this supervisor is relevant, show the
   corresponding `quote` and link it to `source_url`. If there is no `evidence`, say nothing.

### Error codes to UI copy

| HTTP | code | Copy |
|---|---|---|
| 400 | `invalid_experience_id` | That experience no longer exists, please refresh and reselect |
| 404 | `research_question_not_found` | That research question has expired, please pick another |
| 409 | `unconfirmed_fact` | Some experiences are still unconfirmed |
| 409 | `source_version_stale` | The supervisor page changed, please run the match again |
| 422 | (Pydantic) | At most 2 experiences can be selected |
| 503 | `source_dir_missing` / `source_dir_empty` | Supervisor corpus unavailable |

### Using the mocks

C's `apps/web/gateway.js` creates synthetic scenarios in memory for the standalone page.
For A's five synthetic matching cases, run `python -m app.demo` from `apps/api`; it
checks source positions and scores and prints counts, without exporting supervisor
records or match results. `tests/test_matches_api.py` exercises the real HTTP response
with a synthetic student session and a stubbed student extraction provider.

### C's acceptance

- With A's service unfinished, the mock still drives the full flow: upload, confirm, questionnaire,
  results, evidence, draft
- Switching question issues a new request rather than re-sorting locally
- The five display rules behave identically on mock data and on the real endpoint
- Supervisor objects, `S` and evidence are never written to localStorage, a database or a log

---

## 3. Boundaries nobody crosses

- **Supervisor objects live in request memory only.** Do not persist `ProfessorRecord`, vectors or
  `MatchResult` "for speed" — this is an external promise, not a performance trade-off.
- **Do not change the scoring formula in `app/matching.py`**: `r=(1+cos)/2`, `E=max_e max_c r`,
  `I=max_c r`, `S=0.7E+0.3I`, ties by normalized URL then name. Change `development_guide.md` §3 first,
  then the code.
- **`app/schemas.py` is a shared contract**: any field rename or semantic change needs all three members
  to review it, and C's pages updated in the same change.
- **A does not own student data**: B's database must contain no supervisor tables, and A never reads B's
  database.

---

## 4. First four places to look when something breaks

| Symptom | Check first |
|---|---|
| Every call returns 503 `source_dir_missing` | `DATA_DIR` in `matches.py` — it must resolve to `data/profs_original` at the repo root |
| `ImportError: fastapi` | Dependencies not installed; locally use `PYTHONPATH=vendor` |
| Every score is exactly 0.5 | Student text shares no topic or token with any chunk; check the questionnaire `text` is not empty |
| Same request returns different results | Should not happen; check whether `topic_lexicon.embed` or the model version changed |
