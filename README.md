# FTEC5660-group_project

ResearchFit — evidence-grounded supervisor matching for the FTEC5660 *Agentic AI for Business and FinTech* group project.

In one line: a student uploads a CV and receives a shortlist of supervisors where **every recommendation links back to its original source**, plus a bilingual outreach draft. Anything without supporting evidence is not shown.

## Run the integrated workspace

Use Python 3.11 or later. From the repository root:

```powershell
python -m pip install -r apps/api/requirements.txt
python -m uvicorn apps.api.app.main:app --host 127.0.0.1 --port 8767 --no-access-log
```

Open http://127.0.0.1:8767/app/. Set `DEEPSEEK_API_KEY` in the server environment or a local `.env` for CV extraction, questionnaire processing and optional translation. A single server keeps the student session in memory. Alternatively run `docker compose up --build` and open the same URL.

Review the extracted CV facts, select experience and research questions, then inspect a supervisor’s evidence. **Create outreach draft** assembles English and Chinese templates from your confirmed facts and the current source excerpt. Original evidence retains its language. After editing Chinese, preview and accept an English translation. Review the final text before copying or downloading. Clear the session when finished.

For an offline walkthrough, open `apps/web/index.html` directly. It uses three sample faculty profiles.

## Layout

| Path | Contents | Owner |
|---|---|---|
| `preparing/` | Planning documents: `proposal.tex`, `working_plan.tex`, `project_plan.md`, `development_guide.md` | Colin |
| `data/profs_original/` | Supervisor source material, one `.txt` per professor, links preserved inline | Colin / Samiel |
| `apps/api/` | Matching service: source reader, faculty extraction, scoring, evidence edges, `POST /api/v1/matches` | Samiel |
| `apps/web/` | Web demo: upload, confirmation, questionnaire, results, evidence view, drafts | C |

```
data/profs_original/
├── HKU-*.txt        (7)
├── CUHK-*.txt       (10)
├── HKUST-*.txt      (10)
└── statemen-*.txt   # source URL per professor
```

The `.txt` files are rendered from archived pages rather than hand-copied: body text is preserved and every hyperlink is kept as `[anchor](url)` with the URL resolved to an absolute address, so the links that would be lost in copy-and-paste are still there.

## Conventions

- **One professor, one file**, named `<UNIV>-<Name>.txt`; the source URL lives in `statemen-<UNIV>.txt`.
- **No source, no statement**: fields that cannot be verified are left empty rather than filled in by a model.
- Identity, title and research interests follow the wording of the source page; they are not paraphrased.
