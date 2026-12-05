---
name: researchfit-development
description: Plan or implement the ResearchFit supervisor matching project in the FTEC5660-group_project repository. Use its current project plan and development guide for scope, matching rules, three-person tasks, and acceptance checks; do not apply to unrelated FTEC assignments.
metadata:
  short-description: ResearchFit project development
---

# ResearchFit Development

Use this skill for work in the repository containing `preparing/development_guide.md`. The checked-out files are the source of truth; inspect the current tree and Git status before editing. This skill does not authorize starting implementation when the user asks only for planning or review.

## Read the project guidance

- Read `preparing/project_plan.md` for product scope, data rules, and the current matching formula. It takes precedence over older formulas or architecture sketches in `preparing/working_plan.tex`.
- Read `preparing/development_guide.md` before assigning work, changing interfaces, or implementing a milestone. Its A/B/C task cards, shared contracts, weekly handoffs, local deployment sequence, and acceptance checks are the execution guide.
- Read relevant code and tests when they exist. The guide describes planned modules, not proof that those modules have been built.

## Project invariants

- The current HKU/CUHK/HKUST FinTech/Data Science faculty files are a limited test corpus, not a hard specialty filter for students or the matching engine.
- Treat `data/profs_original/` as read-only input for the local webpage-text simulation. Keep parsed faculty records, research chunks, embeddings, match results, and drafts in request or session memory. Do not persist them in a database, JSON export, cache, or content-bearing logs.
- Keep CV facts and future research intentions distinct. Match only on student-confirmed facts and the currently selected research question. Apply the formula and exploration behavior in the current project plan; do not silently restore historical smoothing or top-k aggregation.
- Keep recruitment status separate from similarity. A draft is a student-to-supervisor contact email, not a third-party recommendation letter. Every concrete claim must have a checked student or faculty source.
- Use synthetic material for tests and ordinary demos. Do not add real CV content to the repository, fixtures, screenshots, or logs. Follow the project's separate consent gates before storage, external LLM processing, translation, or real-CV pilot work.

## Work by milestone

For implementation, start from the next incomplete task card in `preparing/development_guide.md`; preserve its A/B/C ownership boundaries and shared contracts. Mock dependent services with the guide's synthetic scenarios so work can proceed in parallel. Before calling a task complete, run the relevant checks and verify its stated acceptance criteria. Update the guide and contract fixtures when a deliberate design change affects another workstream.
