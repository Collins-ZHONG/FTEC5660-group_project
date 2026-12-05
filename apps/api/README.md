# apps/api — A (supervisors and matching) deliverables

Maps to A01–A07 in `development_guide.md` §4. Supervisor objects, vectors and match results exist only
in request memory: nothing is written to a database, cache or log. `samples/` is exported once during
development; the service itself never writes files.

## Modules

| File | Task | Responsibility |
|---|---|---|
| `app/source_reader.py` | A01 | Read-only TXT adapter; separates the 27 profiles from the 3 `statemen-*` files; returns error codes |
| `app/faculty_extract.py` | A02–A04 | Research chunk extraction and normalization, tri-state recruitment, coverage report |
| `app/topic_lexicon.py` | A05 | Local implementation of the replaceable vector provider (topic lexicon + hashed bag of words) |
| `app/matching.py` | A06–A07 | Double max, 0.7E+0.3I, question switching, explore mode, evidence edges |
| `app/schemas.py` | Contract | Pydantic models: `ProfessorRecord`, `MatchResult`, `MatchRequest`, ... |
| `app/api/v1/matches.py` | A07 | `POST /api/v1/matches` |
| `app/demo.py` | Vertical slice | 27 TXT files -> ranking -> evidence, exports `samples/` |

## Run

```bash
cd apps/api
python -m app.demo          # offline end-to-end, no network and no FastAPI needed
```

With the HTTP layer:

```bash
pip install -r requirements.txt
PYTHONPATH=vendor python -m uvicorn app.main:app --reload    # the /api/v1 prefix is already on the router
```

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
