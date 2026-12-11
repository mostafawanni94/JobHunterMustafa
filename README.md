# JobHunterMustafa

Personal AI job-search assistant for the Netherlands. It finds real jobs, scores them against the owner's CV with an explainable rubric, and prepares tailored applications. **It never sends anything without the owner's explicit approval of that specific application.**

> **Privacy:** this repository is public and holds code only. All personal data (profile, CVs, contacts, job database) lives outside git: in the gitignored `private/` folder locally, in GitHub Actions secrets, and in Supabase. Workflows must never print personal data to logs.

## Status

- [x] Phase 0: master profile, new base CV (PDF), DB schema, setup guide
- [~] Phase 1: fetch jobs (Adzuna + public ATS boards), dedupe, store, hourly schedule (code written, waiting for keys to test on live data)
- [ ] Phase 2: extraction + scoring + Telegram alerts + Gmail job-alert ingest
- [ ] Phase 3: tailored CV / cover letter / email drafts with fact checking
- [ ] Phase 4: approval, sending via Gmail, tracking, follow-ups, interview prep
- [ ] Later, on request: dashboard

## Layout

| Path | What |
| --- | --- |
| `private/` (gitignored) | Real profile, original CV (read-only), generated CVs, decisions log |
| `profile/master_profile.example.yaml` | Profile format with placeholders |
| `config/search.yaml` | Roles, locations, schedule, alert threshold |
| `cv/templates/cv.html.j2` | CV layout |
| `src/jobhunter/cv_render.py` | Renders a CV PDF from the profile |
| `db/schema.sql` | Supabase tables |
| `config/companies.yaml` | Company career boards (candidates + verified) |
| `src/jobhunter/run.py` | Hourly pipeline |
| `.github/workflows/` | Hourly schedule + company-board verification |
| `docs/SETUP.md` | Account setup steps (Arabic) |

## Render the base CV

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m jobhunter.cv_render
# reads private/master_profile.yaml -> private/cv_base.pdf
```
