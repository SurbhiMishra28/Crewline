# Crewline

A software company where you are the only human (the CEO) and every employee is an AI agent.
You enter a client and a brief. The company plans, builds, checks and reviews the work. **You approve every piece** before it is saved, sent or shipped.

See **[DOCS.md](DOCS.md)** for full project documentation: architecture, API, data model, security, troubleshooting and deployment.

## SaaS mode (multi-tenant)
- Public signup at `/signup.html`. Each signup creates a workspace (tenant) with its own owner login, projects, leads, emails, files and settings. Every API route is scoped to the signed-in workspace.
- Plans: **Free** (1 active project, 50,000 tokens per project, 5 emails/day), **Starter** $29 (5 projects, 150,000 tokens, 20 emails/day), **Pro** $99 (25 projects, 500,000 tokens, 100 emails/day). Plan limits are enforced by the API. The dashboard has a **Plan and usage** dialog with a request link. At launch, change a plan with `python -m crewline.admin set-plan <email> <free|starter|pro>`.
- Storage: set `DATABASE_URL` to use Postgres (SQLite is the local fallback) and set `S3_BUCKET` plus S3 credentials to keep approved client files in S3-compatible object storage (local `data/` fallback).
- Background work runs from a persistent `jobs` table. A worker loop in the app claims jobs, so work survives restarts and is not run twice across instances on Postgres.
- Upgrade path: an existing single-user install keeps its data. If the database has no users yet, `CEO_EMAIL` and `CEO_PASSWORD` create one workspace and move old rows into it.
- A landing pricing section links to signup. Billing is manual at launch; no card is collected.

```
CEO (you) > Orchestrator > Sales Manager      > Sales Executive
                         > Marketing Manager  > Content Writer, SEO Specialist, Social Media Manager
                         > Engineering Manager> Frontend Developer, Backend Developer, QA Engineer
                         > AI Team Lead       > AI Engineer
```

## Assumptions (one line each)
- The Orchestrator's plan and manager briefs run automatically and appear in the company messages feed. Every employee deliverable and the final report go through your approval queue.
- "Hard check" means real validation, not execution of model-written code on your server: HTML structure and links, `node --check` for JS, `ast` + `pyflakes` for Python, brace and JSON checks. A failed check triggers up to 2 automatic fixes; if it still fails, the task reaches your queue flagged red and can only be rejected.
- Leads come from OpenStreetMap's public listings (Nominatim) only. Each lead has a link to its source listing. No sample or invented leads are added; drafts for names that are not real listings are dropped. Many listings have no email; those drafts cannot be sent and you get a call script instead.
- Each client project can include optional services: SEO, Google Business Profile + DP kit, social posts + video scripts + carousels, and leads + outreach. The core build always makes a website or a web app (ask for either in the brief). Video output is scripts and storyboards, and carousels are slide-by-slide drafts; no paid video or image service is used.
- Tokens are estimated when the provider does not report usage. Free tiers cost $0, so the cost cap only matters if you set `COST_PER_1K_TOKENS_USD`.

## Run it locally (free)
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # then edit it
uvicorn main:app --reload
```
Open http://localhost:8000, then Sign in with `CEO_EMAIL` / `CEO_PASSWORD`.

**Models.** Leave `LLM_API_KEY` empty to try the whole flow with clearly labeled placeholder text. For real work:
- Groq free tier (default): create a key at console.groq.com and set `LLM_API_KEY`.
- Ollama (local): `LLM_BASE_URL=http://localhost:11434/v1`, `LLM_MODEL=llama3.1`, `LLM_API_KEY=ollama`.
- Any other OpenAI-compatible endpoint works the same way.

See **Security** below for how login, sessions and authorization work.

**Email (optional).** Use SMTP (for example Gmail with an App Password) by setting `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS` and `SMTP_FROM`. SMTP is used first when set. Otherwise set a free Resend key in `RESEND_API_KEY`. Each email has its own "Approve and send" button; nothing is sent automatically.

**Leads.** Open the **Leads** tab, enter a kind of business and a city or area, and press **Find leads**. The Sales Executive reads public OpenStreetMap listings and saves them. You can draft an email, call, open WhatsApp, or start a project from any lead. OpenStreetMap Nominatim needs a real contact email in `LEADS_USER_AGENT` (or `CEO_EMAIL`); a placeholder gets a 403 error.

## Free hosting on Render
1. Push this folder to a GitHub repository (`.env` and `data/` are git-ignored).
2. On render.com choose **New > Web Service**, connect the repo (or **New > Blueprint** to use `render.yaml`).
3. Runtime Python, plan **Free**, build `pip install -r requirements.txt`, start `uvicorn main:app --host 0.0.0.0 --port $PORT`, health check path `/api/health`.
4. Add environment variables: `CEO_EMAIL`, `CEO_PASSWORD` (12+ characters), `JWT_SECRET` (long random string), `TRUST_PROXY=true`, `LLM_API_KEY`, and optionally `CEO_TOTP_SECRET` and `RESEND_API_KEY`.
5. Deploy, open the URL, sign in, and use **Install app** in the drawer or your browser menu.

Free-tier limits to know about:
- The disk is erased on every redeploy and restart, so the SQLite database and saved client files are lost. Download each project's zip as soon as it is delivered. (Paid Render disks or a different free host with persistent storage fix this.)
- The service sleeps after about 15 minutes without traffic. A task that was running is resumed after wake-up, and autopilot only runs while the service is awake. A free uptime pinger on `/api/health` keeps it awake.
- Groq's free tier has per-minute limits. `LLM_MIN_INTERVAL` spaces out calls; raise it if you see rate-limit errors.

## Design tooling
- **UI UX Pro Max skill** (nextlevelbuilder/ui-ux-pro-max-skill, MIT) is installed in `.claude/skills/`, so Claude Code in this folder uses it automatically. Reinstall or update with `npx ui-ux-pro-max-cli init --ai claude`, or in Claude Code run `/plugin marketplace add nextlevelbuilder/ui-ux-pro-max-skill` then `/plugin install ui-ux-pro-max@ui-ux-pro-max-skill`. It needs Python 3 and makes no network calls. (Its repo ZIP cannot be uploaded in claude.ai's skill dialog; it exceeds the 200-file limit.) Its generated design system for Crewline suggested a generic navy/green enterprise look; we kept our own identity and used its pre-delivery checklist instead (contrast, focus, reduced motion, responsive widths).
- **21st.dev MCP** is configured in `.mcp.json` for Claude Code. Set your key in your shell, never in the file: `export API_KEY_21ST=your-key`, then restart Claude Code and run `/mcp` to confirm it connects. The key is read from the environment, so `.mcp.json` is safe to commit. In claude.ai, add it as a custom connector instead (Settings > Connectors); custom connectors there may not support a static `x-api-key` header.
- **Skiper UI effect:** the landing page's "Meet the crew" row is a plain-JS adaptation of Skiper UI's *Hover members* (skiper6): hovering a portrait rolls the member's name in letter by letter, with a cursor follower on mouse devices. It is a re-implementation of the behaviour, not a copy of Skiper's source. The page credit line was removed at the owner's request; check Skiper UI's licence before publishing. Keyboard focus and touch taps trigger it too, and it is static under reduced motion.

## Security
Each workspace has one owner sign-in (the customer), so authorization is strict: **every `/api` route except `/api/health`, `/api/plans`, `/api/login` and `/api/signup` needs a signed-in session, every query is filtered by the session's workspace, and no endpoint exists for an agent to approve, send or save anything.**

| Layer | What it does |
|---|---|
| Password | Hashed with scrypt at startup, compared in constant time. Login is refused if `CEO_PASSWORD` is under 12 characters or a placeholder. Use `python -m crewline.hashpw` to keep only a hash in `.env`. |
| Second factor (optional) | Set `CEO_TOTP_SECRET` (`python -m crewline.totp`) to require a 6-digit authenticator code. Each code works once. |
| Sessions | A signed JWT in an **HttpOnly, SameSite=Strict, Secure (on HTTPS)** cookie, so page scripts and other sites cannot read or send it. Each session is also a database row, so it can be revoked. |
| Expiry | Absolute expiry (`TOKEN_TTL_HOURS`) plus an idle timeout (`IDLE_TIMEOUT_MINUTES`). Background polling does not keep a session alive, only real activity does. The dashboard warns you 2 minutes before. |
| Session control | Security dialog lists signed-in devices; revoke one or all others. Sign out revokes server-side. |
| CSRF | Every non-GET request needs an `X-CSRF-Token` derived from the session, plus an Origin check. |
| Brute force | Failed sign-ins and password re-checks are stored in the database. 5 failures lock an IP for 15 minutes; 40 failures lock everyone out of guessing. Set `TRUST_PROXY=true` behind Render so the real client IP is used. |
| Step-up | Sending an email asks for your password again, on top of per-email approval and a daily send limit. |
| Headers | Strict CSP (no inline scripts, scripts only from this site and cdnjs), `frame-ancestors 'none'`, nosniff, no-referrer, HSTS on HTTPS, no-store on API responses. |
| Abuse limits | API rate limit per IP, 200 KB request cap, at most `MAX_ACTIVE_PROJECTS` unfinished projects, token and cost cap per project. |
| Agent safety | Lead data is sanitised and fenced as untrusted so listings cannot give instructions to agents. Agents are told never to output secrets. |
| Hard check | Generated files are also scanned for API-key patterns, your configured secrets and `eval` / `document.write`; any hit blocks approval. Filenames are whitelisted, so a zip can never contain a path like `../x`. |
| Audit | Sign-ins, failures, logouts, revocations, approvals, rejections and emails are all in the action log. |

Not covered, on purpose: Crewline does not execute model-written code, and it has no multi-user roles. If you ever add other humans, add roles before exposing the approve and send routes to them.

## Where things are
| Path | What it does |
|---|---|
| `main.py` | FastAPI app, REST API, static hosting, autopilot scheduler |
| `crewline/auth.py`, `totp.py` | Password hashing, cookie sessions, CSRF, lockout, TOTP |
| `crewline/agents.py` | Roster, hierarchy, every agent's system prompt, the task pipeline |
| `crewline/engine.py` | Workflow: plan, tasks, hard check, manager review, approve/reject, caps, zip, autopilot |
| `crewline/checks.py` | The hard gate that runs before anything reaches your queue |
| `crewline/llm.py` | LangChain `ChatOpenAI` against any OpenAI-compatible endpoint, plus placeholder mode |
| `crewline/leads.py`, `mailer.py` | Public-listing lead search; Resend sender (only after you approve) |
| `static/` | Animated landing (Three.js from cdnjs, local fallback in `vendor/`), login, dashboard, PWA manifest, service worker, icons |
| `data/clients/<client>/project-<id>/` | Approved docs and `site/` code, saved only after approval |

## Behaviour details
- **Caps.** Each project has a token cap (default `DEFAULT_TOKEN_CAP`, editable per project) and a cost cap. Hitting either pauses the project; raise it from the project dialog.
- **Audit log.** Every model call, check, approval, rejection, lead search and email action is in the action log (drawer > Action log, or `GET /api/log`).
- **Autopilot.** Off by default. When on, a scheduler (every `AUTOPILOT_INTERVAL_SECONDS`) starts new work only if the approval queue is empty and nothing is running, up to the daily limit. New projects queue instead of starting. It never approves anything.
- **PWA.** The service worker caches the app shell only. Requests to `/api/` are never intercepted or cached.
