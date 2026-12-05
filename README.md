# FTEC5660-group_project

ResearchFit — evidence-grounded supervisor matching for the FTEC5660 *Agentic AI for Business and FinTech* group project.

In one line: a student uploads a CV and receives a shortlist of supervisors where **every recommendation links back to its original source**, plus a bilingual outreach draft. Anything without supporting evidence is not shown.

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
