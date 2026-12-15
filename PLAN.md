# Crewline — Missing Items Plan

## Done

| # | Item | Where |
|---|---|---|
| 1 | Lead phone, website and call script saved with outreach drafts | `crewline/db.py`, `crewline/engine.py` |
| 2 | Dashboard shows phone, website, call script, one-tap Call link, WhatsApp link | `static/js/app.js` |
| 3 | "Start project for this lead" button fills the project form | `static/js/app.js` |
| 4 | Live NVIDIA model connected, with automatic fallback model | `crewline/llm.py`, `.env` |
| 5 | SMTP email sending (Gmail App Password) with approval + password check | `crewline/mailer.py` |
| 6 | Auto-queue a new project from a lead when an email is sent and autopilot is on | `main.py`, `crewline/engine.py` |
| 7 | IMAP replies inbox: "Check replies" button and Lead replies list | `crewline/inbox.py`, `main.py`, `static/app.html`, `static/js/app.js` |
| 8 | Follow-up draft after `FOLLOWUP_DAYS` (default 3) if no reply | `crewline/engine.py` scheduler |
| 9 | Website screenshot preview in the approval queue | `crewline/preview.py`, `main.py` |
| 10 | Download backup button (SQLite snapshot + client files zip) | `crewline/engine.py`, `main.py` |
| 11 | Project search, edit brief, delete project, usage stats in project dialog | `main.py`, `static/js/app.js` |
| 12 | Project documentation and plan | `DOCS.md`, `PLAN.md`, `README.md` |
| 13 | Agency services per project: SEO, Google Business Profile + DP kit, social posts, video scripts, carousels, leads and outreach | `crewline/agents.py`, `crewline/engine.py`, `main.py`, `static/app.html`, `static/js/app.js` |
| 14 | Website or web app builds; real lead source links; fake-lead drafts blocked | `crewline/leads.py`, `crewline/engine.py`, `crewline/checks.py`, `static/js/app.js` |

## Still needs you

| # | Item | What is needed |
|---|---|---|
| 1 | Permanent public deploy | Log in to Render (or another host) and push the repo to GitHub. `render.yaml` is ready. Render env vars must be set in the Render dashboard, not in git |
| 2 | Rotate exposed keys | Gmail App Password, NVIDIA key, OpenRouter key, `JWT_SECRET`. Set new values in `.env` (and Render env vars) |
| 3 | Two-step login | Set `CEO_TOTP_SECRET` (run `python -m crewline.totp`) and add it to your authenticator app before enabling |
| 4 | Automatic outbound phone calls | Needs a paid phone provider (for example Twilio). The app has Call and WhatsApp links plus call scripts |
| 5 | Auto-sending emails without approval | Not done on purpose: you asked that the CEO approve every piece |
