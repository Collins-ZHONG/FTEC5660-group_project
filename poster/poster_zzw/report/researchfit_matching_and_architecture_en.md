# ResearchFit: Matching Formula and Application Architecture

This document reflects the **working-tree code as of December 7, 2026** and can be used in the project report or presentation. The "faculty web pages" in the diagrams are currently represented by the existing TXT files in `data/profs_original/`; the application does not crawl faculty websites at runtime. DeepSeek is used for CV fact extraction, regular questionnaire normalization, and optional email polishing and translation. **The matching vectors come from the local `topic_lexicon` provider; DeepSeek does not calculate matching scores.**

## Figure 1. Application architecture

```mermaid
flowchart LR
    subgraph Browser[Browser: static web page]
        UI[studio.js<br/>Four-step UI and temporary page state]
        GW[gateway.js<br/>Request and response mapping]
        UI <--> GW
    end

    subgraph API[FastAPI: single-process local service]
        R1[Student routes<br/>resumes / profile / questionnaire]
        R2[Matching route<br/>matches]
        R3[Draft routes<br/>drafts / translate]
        SS[(StudentSessionStore<br/>30-minute idle expiry)]
        CV[resume_reader<br/>PDF / DOCX / TXT to text]
        EX[student_extract<br/>Extraction and source validation]
        AD[student_adapter<br/>Reviewed student data to matching contract]
        SR[source_reader<br/>Read-only faculty TXT]
        FE[faculty_extract<br/>Request-time profiles and research chunks]
        VE[topic_lexicon<br/>Local vectors and cosine]
        MA[matching<br/>Filtering, double max, ranking, evidence edges]
        DR[Draft template and evidence recheck]
        R1 --> CV --> EX
        R1 <--> SS
        R2 --> SS
        R2 --> AD --> MA
        R2 --> SR --> FE --> MA
        MA <--> VE
        R3 --> SS
        R3 --> R2
        R3 --> DR
    end

    GW -->|Same-origin /api/v1| R1
    GW -->|Same-origin /api/v1| R2
    GW -->|Same-origin /api/v1| R3
    TXT[(data/profs_original<br/>27 faculty TXT files and 3 source statements)] -->|Read for each match| SR
    EX -->|After request-specific consent| DS[DeepSeek API<br/>via LangChain]
    R3 -->|After optional polishing or translation request| DS
    R1 -.->|Write to session| SS
    MA -.->|Results remain in request and page memory| GW
```

**Where data lives:** The student's `StudentDocument` is held in a server-side in-memory session. Page state and current results live in browser page memory. Faculty records, vectors, and the `MatchResponse` are created for the request. The current implementation has no student database, faculty database, or vector index. Stopping the server, clearing the session, or allowing the session to expire invalidates server-side student data; refreshing the browser clears page state.

## Figure 2. End-to-end workflow, from student input to outreach draft

```mermaid
flowchart TD
    A[Paste or upload a CV] --> B{Consent to this DeepSeek extraction?}
    B -- No --> B0[Stop this extraction]
    B -- Yes --> C[Parse PDF / DOCX / TXT text blocks]
    C --> D[DeepSeek returns candidate facts as JSON]
    D --> E[Server checks quotes and page or paragraph locations]
    E --> F[Show facts; all start unconfirmed]
    F --> G[Student edits and confirms facts individually]
    G --> H[Choose contact purpose: PhD / MPhil / RA]
    H --> I{Matching path}
    I -- Research questions --> J[Enter 1 to 3 specific questions with context]
    I -- Explore a new field --> K[Select no experience; enter research questions]
    I -- Experience only --> L[Select at least one confirmed experience; no question]
    J --> J1[Select confirmed experience; optionally enter methods and exclusions]
    K --> K1[Intent path: E is null]
    L --> L1[Experience path: I is null]
    J1 --> Q{Consent to DeepSeek questionnaire normalization?}
    K1 --> Q
    Q -- No --> Q0[Stop this questionnaire submission]
    Q -- Yes --> N[Store normalized questionnaire in the current memory session]
    L1 --> N
    N --> M[POST /matches: recompute for the active question]
    M --> O[Faculty list: rank, evidence, recruitment status]
    O --> P[Student selects a supervisor and reviews sources]
    P --> R[POST /drafts: rematch and verify source version]
    R --> S[Create English and Chinese base drafts with a claim list]
    S --> T{Consent to DeepSeek polishing?}
    T -- Yes --> U[Try polished drafts; retain base drafts on failure]
    T -- No --> V[Keep base drafts]
    U --> W[Edit and review]
    V --> W
    W --> X{Translate a student-edited Chinese draft?}
    X -- Yes --> Y[POST /drafts/translate]
    X -- No --> Z[Review, copy or download; student sends the email]
    Y --> Z
    Z --> AA[Clear this session or let it expire after 30 idle minutes]
```

"Experience only" is an **optional path added in the current code**. The older `preparing/development_guide.md` primarily describes one or two experiences plus a research question. The current page and API allow at least one confirmed experience; the internal schema sets a maximum of 200. Courses, skills, and experiences remain distinct fact types.

## Figure 3. Matching computation for one `/matches` request

```mermaid
flowchart TD
    A[Input: active questionId] --> B[Snapshot the in-memory session identified by the cookie]
    B --> C{CV reviewed, questionnaire complete, selection valid?}
    C -- No --> ERR[Return a specific error code]
    C -- Yes --> D[student_adapter builds StudentProfile and MatchRequest]
    D --> E[Read 27 faculty TXT files and 3 source statements]
    E --> F[Extract ProfessorRecord; at most 6 research chunks each]
    F --> G{Faculty eligibility}
    G -- Unreviewed / no short-quote right / no chunks --> DROP[Exclude from this candidate set]
    G -- Eligible --> H[Apply student-stated topic exclusions]
    H -- Excluded --> DROP
    H -- Retained --> I[Embed selected experiences, active question, faculty chunks]
    I --> J[Compute cosine with the same vector provider]
    J --> K[Map cosine to r = 1 + cosine, then divide by 2]
    K --> L[For each supervisor, obtain experience max E and intent max I]
    L --> M{Matching path}
    M -- Regular --> N[S = 0.7 E + 0.3 I]
    M -- Explore --> O[E = null; S = I]
    M -- Experience only --> P[I = null; S = E]
    N --> Q[Keep the highest-scoring evidence edges of each type]
    O --> Q
    P --> Q
    Q --> R[Flag insufficient evidence; show recruitment separately]
    R --> S[Sort by descending S; break ties by normalized URL and name]
    S --> T[Return the top 10 by default; check session revision]
    T --> U[MatchResponse: scores, input and chunk IDs, quotes, locations, URLs, versions]
```

**Exact candidate gate:** `review_status=approved`, `rights_status=quote_ok`, and at least one research chunk. Only exclusions explicitly entered by the student are applied. `only_confirmed_open` is an optional internal matching parameter; the ordinary web request does not enable it. PhD/MPhil/RA specifies the student's contact purpose and draft context; it does not establish that a professor has a corresponding vacancy. An `unknown` recruitment state does not affect research similarity.

## 4. Core formulas and variables

| Symbol | Meaning |
| --- | --- |
| `e ∈ E_s` | A confirmed experience explicitly selected by the student; courses, skills, and unconfirmed facts are excluded |
| `q` | The active research question plus its explanation; only one question is ranked at a time |
| `c ∈ C_p` | A research chunk for supervisor `p`, with at most six chunks per profile |
| `v_x` | The normalized vector returned by `topic_lexicon.embed(x)` |
| `r(x,c)` | Cosine similarity mapped to `[0,1]` |
| `E(p)` | Strongest link between the student's prior experience and the supervisor's research |
| `I(p)` | Strongest link between the active research question and the supervisor's research |
| `S(p)` | A value used only to rank supervisors within this request, not a probability |

### 4.1 Base similarity

$$
\operatorname{cos}(v_x,v_c)=\frac{v_x\cdot v_c}{\lVert v_x\rVert\lVert v_c\rVert},
\qquad
r(x,c)=\frac{1+\operatorname{cos}(v_x,v_c)}{2}.
$$

The current vectors combine a **local bilingual topic lexicon with a 256-dimensional hashed bag of words**, then apply L2 normalization. The provider version is included in `algorithm_version`. The provider handles zero vectors separately; a missed lexicon keyword must not be interpreted as proof that a student does not fit a research field.

### 4.2 Double max and the three ranking paths

$$
E(p)=\max_{e\in E_s}\max_{c\in C_p}r(e,c),
\qquad
I(p)=\max_{c\in C_p}r(q,c).
$$

$$
S_{\text{regular}}(p)=0.7E(p)+0.3I(p),
\qquad
S_{\text{explore}}(p)=I(p),\ E(p)=\mathrm{null},
\qquad
S_{\text{experience-only}}(p)=E(p),\ I(p)=\mathrm{null}.
$$

In the implementation, `r` and final `S` are rounded to four decimal places. The page multiplies a score by 100 and rounds it for display as a **ranking score**, never a "match probability." A supervisor's recruitment state, institution, and the student's contact purpose **do not enter `S`**. Scores are comparable only for the same active question, student input, and faculty corpus. Switching questions triggers a new `/matches` request.

### 4.3 Worked example: comparing two supervisors

These are **hypothetical teaching values**, not measured results for the 27 current supervisors. Each value in the table is an already transformed `r` value.

| Supervisor | Example experience-to-chunk similarities | `E(p)` | Example question-to-chunk similarities | `I(p)` | Regular score `S(p)` |
| --- | --- | ---: | --- | ---: | ---: |
| A | `0.80, 0.62, 0.40` | `0.80` | `0.72, 0.44` | `0.72` | `0.7×0.80 + 0.3×0.72 = 0.776` |
| B | `0.75, 0.70` | `0.75` | `0.90, 0.52` | `0.90` | `0.7×0.75 + 0.3×0.90 = 0.795` |

Therefore **B ranks above A in regular mode**: A has the stronger experience link, but B's higher research-intent link more than offsets that difference. In exploration mode, only `I` matters, so B remains ahead. In experience-only mode, only `E` matters, so A ranks ahead. An exact tie in `S` is broken by normalized official URL, then by display name; the number of matched chunks is not used as a tie-breaker.

## 5. How evidence reaches the result and the email

```mermaid
sequenceDiagram
    participant U as Student
    participant W as Web page
    participant A as FastAPI
    participant S as In-memory session
    participant T as Faculty TXT
    participant M as Matching service
    participant D as DeepSeek
    U->>W: Select the active research question
    W->>A: POST /api/v1/matches with questionId
    A->>S: Read confirmed facts and questionnaire snapshot
    A->>T: Re-read faculty source and version
    A->>M: Filter, double max, evidence edges, ranking
    M-->>A: MatchResponse
    A-->>W: Scores, chunk quotes, locations, URLs, versions
    W-->>U: Show candidates and expandable evidence
    U->>W: Select a supervisor and request a draft
    W->>A: POST /api/v1/drafts with supervisor, question, fact and chunk IDs, plus version
    A->>S: Read the current session again
    A->>T: Re-read and check the faculty source
    A->>M: Recompute the match and check chunk ID and version
    A-->>W: Bilingual base drafts and a claim list
    opt Student explicitly consents to polishing
        A->>D: Send necessary text with best-effort de-identification
        D-->>A: Polished draft or failure
        A-->>W: Polished draft or retained base draft
    end
    W-->>U: Edit, review, copy or download
```

The matching response keeps up to three highest-scoring evidence edges for each input type. `evidence_status` is `insufficient_evidence` when no retained edge has similarity greater than `0.5`. This is an **evidence warning threshold**, not a faculty eligibility cutoff or a probability of suitability. When selecting faculty research evidence for a draft, the page additionally requires similarity above `0.5`, a short quote, and an `http(s)` source URL. If none is available, it can still prepare a general first-contact email, but it must not attribute an unsupported research topic to the supervisor.

`/drafts` re-runs the current matching path rather than trusting an old page result or faculty text supplied by the browser. The server checks that experience IDs belong to the current session's selected facts and that the chunk ID and source version are still current. If the supervisor is no longer valid for this match, the endpoint returns a stale-source error. The base draft and claim list are built within the request. For optional polishing, the current code checks language and basic structure but **does not deterministically validate the source of every new factual sentence generated by the model**; a student must still review the email.

## 6. Implementation boundaries to keep in mind

1. **No runtime crawler:** The faculty TXT files simulate previously obtained page text. "Re-read" in the diagrams means reading those local files again and structuring them for the current request.
2. **No student or vector database:** Sessions are process-local memory objects, and matching objects are not persisted. Restarting the service invalidates sessions.
3. **Uncalibrated ranking scores:** Double max removes additive bonuses from extra entries, but more experience items or chunks can still increase the chance of an accidental high maximum. The six-chunk limit only mitigates corpus-length differences; it is not a mathematical guarantee of equal exposure.
4. **Faculty rights and recruitment require review:** Current `quote_ok` and recruitment values are local prototype fields, not verified permission for public release or evidence of current openings. Only research topics explicitly excluded by the student trigger that filter.
5. **External model and matching have different jobs:** DeepSeek handles extraction, questionnaire normalization, optional polishing, and translation. Local Python code generates vectors and applies the supervisor-ranking formula. `DEEPSEEK_API_KEY` does not replace the application's own `/matches` and `/drafts` endpoints.

## 7. Code map

| Component | Current implementation |
| --- | --- |
| Four-step UI, mode switching, draft editing | [`apps/web/studio.js`](../../../apps/web/studio.js) |
| HTTP calls and result mapping | [`apps/web/gateway.js`](../../../apps/web/gateway.js) |
| Student session and questionnaire routes | [`apps/api/app/api/v1/students.py`](../../../apps/api/app/api/v1/students.py) |
| Student-to-matching adapter | [`apps/api/app/student_adapter.py`](../../../apps/api/app/student_adapter.py) |
| Faculty TXT reading and structuring | [`source_reader.py`](../../../apps/api/app/source_reader.py), [`faculty_extract.py`](../../../apps/api/app/faculty_extract.py) |
| Vector provider and ranking | [`topic_lexicon.py`](../../../apps/api/app/topic_lexicon.py), [`matching.py`](../../../apps/api/app/matching.py) |
| Matching and draft routes | [`matches.py`](../../../apps/api/app/api/v1/matches.py), [`drafts.py`](../../../apps/api/app/api/v1/drafts.py) |
| In-memory session and DeepSeek integration | [`session_store.py`](../../../apps/api/app/services/session_store.py), [`student_extract.py`](../../../apps/api/app/services/student_extract.py) |
