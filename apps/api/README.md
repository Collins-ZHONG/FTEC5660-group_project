# apps/api — A (supervisors and matching) deliverables

Maps to A01–A07 in `development_guide.md` §4. Supervisor objects, vectors and match results exist only
in request memory: nothing is written to a database, cache, JSON export or content-bearing log.

## Modules

| File | Task | Responsibility |
|---|---|---|
| `app/source_reader.py` | A01 | Read-only TXT adapter; separates the 27 profiles from the 3 `statemen-*` files; returns error codes |
| `app/faculty_extract.py` | A02–A04 | Research chunk extraction and normalization, tri-state recruitment, coverage report |
| `app/topic_lexicon.py` | A05 | Local implementation of the replaceable vector provider (topic lexicon + hashed bag of words) |
| `app/matching.py` | A06–A07 | Double max, 0.7E+0.3I, question switching, explore mode, evidence edges |
| `app/schemas.py` | Contract | Pydantic models: `ProfessorRecord`, `MatchResult`, `MatchRequest`, ... |
| `app/api/v1/matches.py` | A07 · I04 | `POST /api/v1/matches` using the current student session |
| `app/services/session_store.py` | B · I02 | Process-local student documents with idle TTL and explicit clearing |
| `app/api/v1/students.py` | B · I02 | Resume, profile, questionnaire, and session deletion endpoints |
| `app/student_adapter.py` | B→A · I03 | Validated conversion from reviewed student session to A matching contracts |
| `app/demo.py` | Vertical slice | 27 TXT files -> ranking -> evidence checks in memory; prints counts only |

## Run

```bash
cd apps/api
python -m app.demo          # offline end-to-end, no network, FastAPI or output files
```

With the HTTP layer:

```bash
pip install -r requirements.txt
PYTHONPATH=vendor python -m uvicorn app.main:app --reload    # the /api/v1 prefix is already on the router
```

For the full synthetic browser-to-API acceptance check, run
`node apps/web/test-integrated-browser.mjs` from the repository root. It starts the
real FastAPI app through `tests/live_api_server.py` on a temporary local port,
replaces only the DeepSeek call with a deterministic synthetic provider, and uses
the real A matching service. It does not require `uvicorn` or an external API key.

## Student input API (I02)

Student data is held only in the API process memory. A successful resume upload sets an
`HttpOnly`, `SameSite=Lax` cookie with a 30-minute idle TTL. The store is intended for one local
API process; restarting the process clears sessions, and multi-worker deployment is not supported.

| Method and path | Purpose |
|---|---|
| `POST /api/v1/resumes` | Accept multipart `file` or `text` plus `deepseek_consent`. The consent value must be `true`; otherwise DeepSeek is not called. PDF/DOCX/TXT request bodies are limited to 8 MiB. |
| `PATCH /api/v1/profile` | Edit and confirm only facts returned by the current session; source quotes and locations remain server-owned. |
| `PUT /api/v1/questionnaire` | With `deepseek_consent: true`, send either ordered `questions` plus `goal`, or free text `rawAnswers`, to B's AI normalizer. Validate normalized questions, purpose, mode, and selected confirmed experience IDs. |
| `DELETE /api/v1/account/data` | Clear the current in-memory session and expire its cookie; returns `204`. |

The API reads multipart bytes into a bounded in-memory request buffer and parses PDF/DOCX/TXT from
`BytesIO`; it does not use `UploadFile` spooling or write an uploaded CV to an application or cache
file. For ordered C questions, the normalizer must return each original question ID; the API restores
the submitted order and rejects missing or extra IDs. The explicit `goal`, experience IDs, and
exploration mode remain server-validated student choices. Tests stub the model provider and use
synthetic CV material. The C gateway collects and sends separate visible DeepSeek consent for
resume and questionnaire processing. FastAPI serves the C page at `/app/` on the same origin
as `/api/v1`. The live page does not offer drafting or translation yet; opening `index.html`
as a local file runs its synthetic mock flow instead.

## Matching input adapter (I03)

`app/student_adapter.py` converts a reviewed `StudentDocument` to A's `StudentProfile`,
`QuestionnaireResponse`, and `MatchRequest`. It includes confirmed experience facts only;
course facts and unconfirmed facts stay in the student document. The student's edited text is
used for confirmed experiences. Research questions keep their session IDs and input order.
Method preferences and exclusions are split on commas, semicolons, or newlines, trimmed, and
deduplicated; exclusions are passed to A's deterministic filter. The adapter rejects normal
mode without 1–2 selected confirmed experiences and explore mode with any selected experience.

## Session-backed matching API (I04)

After the resume, profile, and questionnaire steps, `POST /api/v1/matches` accepts only
`{"questionId":"q1"}`. It reads the `HttpOnly` student cookie and builds A's `MatchRequest` from the
server-held mode, selected experience IDs, and exclusions. The response retains A's
`MatchResponse` shape (`algorithm_version`, `research_question_id`, `mode`, `results`); C's `rows`
mapping is handled by C's `gateway.js`. A's offline demo continues to use
`synthetic_student()` independently.
Missing cookies return 401; cleared or expired sessions return 410; unknown question IDs return
404. A result is rejected if the student session changes while matching runs.

## Scoring contract

```
r(a,b) = (1 + cos(a,b)) / 2
E(p)   = max_e max_c r(e,c)        e comes only from the 1-2 confirmed experiences the student selected
I(p)   = max_c r(q,c)              q = the current research question
S(p)   = 0.7*E(p) + 0.3*I(p)
```

Ties are broken by `normalized_profile_url`, then `display_name`; the number of matched chunks does not
take part. Explore mode (changing direction, no selected experience) ranks by `I` only and returns
`E = null`, never `0`.

## Current results (27 profiles)

- 106 research chunks, 1-6 per professor; all 106 quotes locate back to their source txt by `char_start`/`char_end`
- Exactly one `sparse` record (HKUST Yao Yuan - the source page lists a single line)
- Recruitment: `confirmed_open` 3 (James Cheng, Reynold Cheng, Yuan Cao), `confirmed_closed` 1 (Junxian He), `unknown` 23
- The remaining 23 stay `unknown`; research similarity never sets this field

## Error codes

| code | HTTP | Trigger |
|---|---|---|
| `invalid_experience_id` | 400 | Selected experience ID does not exist |
| `unconfirmed_fact` | 409 | Selected experience has not been confirmed |
| `research_question_not_found` | 404 | Question ID does not exist |
| `source_version_stale` | 409 | Source version changed (used when re-checking a draft) |
| `source_dir_missing` / `source_dir_empty` | 503 | Data directory unavailable |
