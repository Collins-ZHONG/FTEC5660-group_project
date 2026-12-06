# FTEC5660-group_project

ResearchFit — evidence-grounded supervisor matching for the FTEC5660 *Agentic AI for Business and FinTech* group project.

Students can upload a CV, review extracted experiences, compare supervisors, and draft an outreach email. Match cards show research evidence and profile links where available.

## Quick start

### Windows PowerShell

Use Git, Python 3.11 or later, and a modern browser. In a fresh terminal:

```powershell
git clone https://github.com/Collins-ZHONG/FTEC5660-group_project.git
cd FTEC5660-group_project

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r apps/api/requirements.txt
Copy-Item .env.example .env
```

If you already cloned the repo or created `.env`, use the existing checkout and edit its configuration file. In the repository root’s `.env`, replace the placeholder in `DEEPSEEK_API_KEY` with your own DeepSeek API key. `.env` is Git-ignored. Keep `DEEPSEEK_MODEL` at the example value unless you need to select a different model for your account.

From the same repository root, start the server:

```powershell
.\.venv\Scripts\python.exe -m uvicorn apps.api.app.main:app --host 127.0.0.1 --port 8767 --no-access-log
```

Open [ResearchFit](http://127.0.0.1:8767/app/). The terminal should show that Uvicorn is running. Leave it open while using the app. If port 8767 is busy, choose another port in the command and use that port in the URL.

On macOS or Linux, use `python3 -m venv .venv`, `cp .env.example .env`, and `.venv/bin/python` in place of the Windows virtual-environment executable.

### Docker Compose

With Docker and Compose installed, configure the root `.env` as above, run `docker compose up --build` from the repository root, and open [ResearchFit](http://127.0.0.1:8767/app/).

### Verify your setup

1. At `/app/`, choose **Compare research areas** and accept the DeepSeek prompt for the fictional CV. Extraction should take you to **Review your experience**.
2. Save the reviewed experiences, select one or more, then choose **Find supervisors**. The example includes research questions and context. Accept the questionnaire prompt, or clear the questions to match using experience alone.
3. Open a result’s evidence and choose **Create outreach draft**. You can use the basic draft or consent to DeepSeek polishing. In the Chinese interface, edit the Chinese draft and choose **Translate and update English draft**, or enable **Automatically sync the English draft**. The translation replaces the English text in place. Review the draft before copying or downloading it.
4. Choose **Clear session** when finished. Student data is held in server memory for the current session and expires after 30 minutes of inactivity.

A working home page confirms the web server is reachable. A successful sample extraction also confirms the DeepSeek connection. If extraction fails, check that the running server can read the root `.env`, the key belongs to your account, and your account can call the model. Restart the server after editing the configuration.

For a demo without a key, open `apps/web/index.html` directly and choose a sample. This offline mode uses local mock matching and draft templates.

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
