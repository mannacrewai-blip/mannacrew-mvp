# MannaCrew AI — MVP (V1.0)

The Trusted Workforce Identity Platform for Hospitality.

**Flow (per PRD):** Register → CV → AI Interview → Verified Interview Report → Verified Profile → Employer Search & Filter → Hiring Request.

## Stack
- **Backend:** Python, FastAPI, SQLite (single file `mannacrew.db`, auto-created and seeded with 6 demo profiles)
- **Frontend:** Single-page app (`static/index.html` + `static/app.js`) in the MannaCrew brand system
- **AI Interview:** Claude (Anthropic API) server-side when `ANTHROPIC_API_KEY` is set; otherwise a built-in demo interviewer with heuristic scoring (reports are labelled "Demo scoring")

## Run locally
```bash
pip install -r requirements.txt
uvicorn app:app --reload
# open http://localhost:8000
```

## Enable the live AI interview
Get an API key from https://console.anthropic.com, then:
```bash
export ANTHROPIC_API_KEY=sk-ant-...   # Windows: set ANTHROPIC_API_KEY=sk-ant-...
uvicorn app:app
```
`GET /api/health` shows `"ai": "live"` when the key is active. If a live call fails mid-interview, the server automatically continues in demo mode — a candidate never gets stuck.

## Deploy free (Render.com example)
1. Push this folder to a GitHub repo.
2. Render → New → Web Service → connect the repo.
3. Build command: `pip install -r requirements.txt`
   Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
4. Add environment variable `ANTHROPIC_API_KEY` (optional but recommended).
5. Deploy — you get a public URL like `https://mannacrew-mvp.onrender.com`.

Railway, Fly.io, or any VPS work the same way. Note: on free tiers the SQLite file may reset on redeploy; move to Postgres before a real pilot (one afternoon of work).

## API
| Method | Path | Purpose |
|---|---|---|
| POST | /api/register | Create candidate |
| POST | /api/candidates/{id}/summary | Attach CV summary |
| POST | /api/interview/start | Begin AI interview (returns Q1, mode) |
| POST | /api/interview/answer | Submit answer → next question or final report |
| GET | /api/profiles?role=&city=&min_score=&q= | Search verified professionals |
| GET | /api/profiles/{id} | Full profile + interview report |
| POST | /api/hire | Send hiring request |
| GET | /api/requests | List hiring requests |
| GET | /api/health | Server + AI mode status |

## Honest gaps (deliberate, per the phased roadmap)
- No authentication / OTP yet — anyone can view the employer dashboard (fine for pilots run by you; add auth in V1.1)
- CV files aren't stored server-side (summary text is); add object storage in V1.1
- No MannaScore, assessments, proctoring, or role simulation — those are Phase 2+
- SQLite is perfect for pilots; switch to Postgres for scale

## Next layers (from the roadmap)
V1.5 Resume-vs-interview inconsistency flags → V2 MannaScore → V3 technical questions → V4 role simulation → V5 expert validation.
