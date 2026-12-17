# Crewline — Project Documentation

Crewline is a small software company where the only human is the CEO (you).
Twelve AI agents plan, build, check, review and report on client work.
Every agent deliverable waits in your approval queue before it is saved, sent or shipped.

---

## 1. How the app is organised

```
main.py                 FastAPI app, REST API, static file host, autopilot scheduler
crewline/
  config.py             Reads .env into settings (paths, caps, login, LLM, email)
  db.py                 SQLite helper (WAL mode) and schema
  auth.py               Password hashing, JWT cookie sessions, CSRF, lockout, TOTP check
  totp.py               RFC 6238 time-based one-time codes (optional second factor)
  hashpw.py             CLI: python -m crewline.hashpw (prints CEO_PASSWORD_HASH)
  llm.py                LangChain ChatOpenAI client + placeholder fallback
  placeholders.py       Clearly labelled stand-in output when no LLM key is set
  agents.py             Agent roster, hierarchy, system prompts, project pipeline
  engine.py             Workflow: plan, tasks, review, approval, caps, zip, autopilot
  checks.py             The hard gate: HTML links, node --check, pyflakes, security scan
  leads.py              Public business listings via OpenStreetMap Nominatim
  mailer.py             Resend email sender (only called after CEO approval)
  __init__.py
static/
  index.html            Landing page
  login.html            CEO sign-in page
  app.html              Dashboard (projects, approvals, messages, outreach)
  css/app.css           All styles (light + dark theme tokens)
  js/theme.js           Sets light/dark theme before first paint
  js/common.js          Theme toggle, scroll reveal, PWA install prompt
  js/login.js           Login form logic + sign-in page canvas animation
  js/app.js             Dashboard logic (polling, approvals, dialogs, toasts)
  js/landing.js         Landing page 3D chart, ticker, "Meet the crew"
  sw.js                 Service worker for the app shell (never caches /api/)
  manifest.webmanifest  PWA manifest
  vendor/three.min.js   Local fallback copy of Three.js
  icons/                App icons
data/                   SQLite database and approved client files (git-ignored)
tests/test_flow.py      Automated test suite (placeholder mode, no network)
tools/make_icons.py     Generates the app icons
```

### Agent hierarchy

```
CEO (human)
└── Orchestrator
    ├── Sales Manager       └── Sales Executive
    ├── Marketing Manager   └── Content Writer, SEO Specialist, Social Media Manager
    ├── Engineering Manager └── Frontend Developer, Backend Developer, QA Engineer
    └── AI Team Lead        └── AI Engineer
```

### Project workflow

1. The CEO creates a project (client name, brief, optional services, optional lead search and token cap).
   Services are SEO, Google Business Profile + DP kit, social posts + video scripts + carousels, and leads + outreach.
   The core build (copy, website or web app, backend, FAQ, QA, delivery report) always runs.
2. The Orchestrator writes a plan and a brief for each manager. Both are shown in the messages feed.
3. The pipeline runs one task at a time, in the order of `agents.PIPELINE` (filtered by the selected services):
   Website copy → SEO package → Frontend (website or web app) → Backend → FAQ assistant → QA report →
   Launch social posts → Video scripts and carousels → Google Business Profile and DP kit → Leads and outreach →
   Final delivery report. Ask for a website or a web app in the brief; the builder follows the brief.
   The sales task creates drafts only for real public listings from the search. If none were found, it
   creates no draft and invents no business. Each lead stores a link to its OpenStreetMap source page.
4. Each task is auto-checked by `checks.py`. A failed check triggers up to
   `AUTOFIX_ATTEMPTS` (default 2) automatic fix attempts.
5. The department manager reviews the work (JSON verdict, strengths, problems, fix).
6. The task enters the CEO approval queue. Approve starts the next task; reject
   sends feedback and the agent redoes it. A task that still fails its check can
   only be rejected. A task that crashes during processing appears in the same
   queue as an error and can be rejected to retry.
7. Approved files are saved under `data/clients/<client>/project-<id>/` and
   included in the downloadable zip.

### Caps and autopilot

- Each project has a token cap and a cost cap. Reaching either sets the project
  to `paused_cap` and new work stops until the cap is raised.
- Autopilot is off by default. When on, a scheduler (every
  `AUTOPILOT_INTERVAL_SECONDS`) starts/advances work only if the approval queue
  is empty and nothing is running, up to `AUTOPILOT_DAILY_LIMIT` starts per day.
  Autopilot never approves anything.

---

## 2. Local setup

Requirements: Python 3.11+ (3.13 tested), optional Node.js for the JS syntax check
in `checks.py`.

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env     # then edit .env
uvicorn main:app --reload
```

Open http://localhost:8000 and sign in at http://localhost:8000/login.html.

### `.env` reference

| Variable | Default | Purpose |
|---|---|---|
| `CEO_EMAIL` | (required) | CEO sign-in email |
| `CEO_PASSWORD` | (required) | Plain password, 12+ characters, not a placeholder |
| `CEO_PASSWORD_HASH` | empty | `scrypt$...` hash. When set, `CEO_PASSWORD` is ignored and the length rule is skipped. Generate with `python -m crewline.hashpw` |
| `JWT_SECRET` | random per start | Signs session cookies. Set a long random value to keep sessions across restarts |
| `TOKEN_TTL_HOURS` | 12 | Absolute session lifetime |
| `IDLE_TIMEOUT_MINUTES` | 30 | Sign out after this many minutes without activity |
| `CEO_TOTP_SECRET` | empty | Base32 secret. When set, login also asks for a 6-digit code. Generate with `python -m crewline.totp` |
| `TRUST_PROXY` | false | Set true behind Render/nginx so lockouts see the real client IP |
| `COOKIE_SECURE` | auto | `auto` / `true` / `false` for the Secure cookie flag |
| `MAX_ACTIVE_PROJECTS` | 5 | Maximum unfinished projects |
| `EMAIL_DAILY_LIMIT` | 20 | Maximum approved emails sent per day |
| `RATE_LIMIT_PER_MIN` | 300 | API requests per IP per minute |
| `LLM_API_KEY` | empty | Empty = placeholder mode. Set for a real model |
| `LLM_BASE_URL` | Groq API | OpenAI-compatible endpoint (Groq, Ollama, etc.) |
| `LLM_MODEL` | llama-3.3-70b-versatile | Model name |
| `MAX_OUTPUT_TOKENS` | 3500 | Max tokens per model reply |
| `LLM_MIN_INTERVAL` | 2.5 | Minimum seconds between model calls (free-tier rate limit helper) |
| `LLM_FALLBACK_API_KEY` | empty | Backup model key, used when the primary fails or returns empty text |
| `LLM_FALLBACK_BASE_URL` | openrouter.ai | Backup model endpoint |
| `LLM_FALLBACK_MODEL` | empty | Backup model name |
| `DEFAULT_TOKEN_CAP` | 150000 | Default per-project token cap |
| `DEFAULT_COST_CAP_USD` | 1.00 | Default per-project cost cap |
| `COST_PER_1K_TOKENS_USD` | 0 | Blended price for cost accounting (free tiers = 0) |
| `AUTOFIX_ATTEMPTS` | 2 | Automatic retries after a failed hard check |
| `AUTOPILOT_DAILY_LIMIT` | 6 | Max autopilot starts per day |
| `AUTOPILOT_INTERVAL_SECONDS` | 300 | Autopilot tick interval |
| `SMTP_HOST` | empty | SMTP server, for example `smtp.gmail.com`. When set, email uses SMTP first |
| `SMTP_PORT` | 587 | SMTP port. 587 uses STARTTLS, 465 uses SSL |
| `SMTP_USER` | empty | SMTP login name (your email address) |
| `SMTP_PASS` | empty | SMTP password. For Gmail use an App Password |
| `SMTP_FROM` | SMTP_USER | From address for approved emails |
| `RESEND_API_KEY` | empty | Resend key (used only when SMTP is not set) |
| `RESEND_FROM` | onboarding@resend.dev | Sender address for Resend |
| `IMAP_HOST` | imap.gmail.com | IMAP server for reading lead replies |
| `IMAP_PORT` | 993 | IMAP SSL port |
| `IMAP_USER` | SMTP_USER | IMAP login name |
| `IMAP_PASS` | SMTP_PASS | IMAP password (Gmail App Password) |
| `FOLLOWUP_DAYS` | 3 | Days before a follow-up draft is created for an unanswered sent email |
| `CHROME_PATH` | auto | Chrome/Edge path for screenshot previews (auto-detected when empty) |
| `LEADS_USER_AGENT` | Crewline/1.0 (contact: CEO_EMAIL) | User-Agent sent to OpenStreetMap Nominatim. It must include a real contact email or Nominatim returns 403. |
| `DATA_DIR` | ./data | Folder for the SQLite database and local client files |
| `DATABASE_URL` | empty | Postgres connection string (`postgres://...`). Empty = local SQLite |
| `SIGNUP_ENABLED` | true | Allow public signup at `/signup.html` |
| `RUN_WORKER` | true | Run the persistent job worker inside the app process |
| `SALES_EMAIL` | sales@crewline.app | Contact address in the plan upgrade dialog |
| `S3_BUCKET` | empty | S3-compatible bucket for approved client files. Empty = local `DATA_DIR` |
| `S3_ENDPOINT` | empty | S3-compatible endpoint URL |
| `S3_REGION` | auto | S3 region |
| `S3_ACCESS_KEY` | empty | S3 access key |
| `S3_SECRET_KEY` | empty | S3 secret key |

### Model modes

- **Placeholder mode** (`LLM_API_KEY` empty): agents return clearly labelled
  placeholder output. The whole flow, checks, approvals, zip and tests work
  with no network and no cost.
- **Live mode**: set `LLM_API_KEY` (and optionally `LLM_BASE_URL` / `LLM_MODEL`).
  For local Ollama use `LLM_BASE_URL=http://localhost:11434/v1`,
  `LLM_MODEL=llama3.1`, `LLM_API_KEY=ollama`.

---

## 3. Security model

Each workspace has one owner account. Every `/api` route except `/api/health`,
`/api/plans`, `/api/login` and `/api/signup` needs a signed-in session, and every
query is filtered by the session's `tenant_id`. There is no route for an agent to
approve, send or save anything.

| Layer | Implementation |
|---|---|
| Password | scrypt hash, constant-time compare (`crewline/auth.py`) |
| Second factor | Optional TOTP (30-second codes, replay-protected) |
| Session | Signed JWT in an HttpOnly SameSite=Strict cookie + revocable DB row |
| Expiry | Absolute expiry plus idle timeout; background polling does not count |
| CSRF | `X-CSRF-Token` header derived from the session + Origin check |
| Lockout | 5 failures lock an IP for 15 minutes; 40 global failures lock all |
| Step-up | Sending an email asks for the password again |
| Headers | Strict CSP, frame-ancestors none, nosniff, no-referrer, HSTS on HTTPS |
| Limits | API rate limit, 200 KB request cap, active project cap, token/cost cap |
| Agent safety | Public lead data is sanitised and fenced as untrusted |
| Hard check | HTML/JS/Python/CSS/JSON validation + secret and `eval` scan |
| Audit | Sign-ins, failures, approvals, rejections and emails go to the action log |

Signup passwords must be at least 8 characters and not a common phrase.
The legacy single-workspace seed from `CEO_EMAIL` / `CEO_PASSWORD` still
requires 12+ characters (a valid `CEO_PASSWORD_HASH` skips that rule).

---

## 4. REST API

All routes except `/api/health`, `/api/plans`, `/api/login` and `/api/signup` require the session cookie.
Non-GET calls also need `X-CSRF-Token` matching the `crewline_csrf` cookie.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Health and whether signup is open |
| GET | `/api/plans` | Public plan list and upgrade contact |
| POST | `/api/signup` | `{email, password, company?, name?}` → creates a workspace + owner and signs in |
| POST | `/api/login` | `{email, password, code?}` → sets session + CSRF cookies |
| POST | `/api/logout` | Revokes the current session |
| GET | `/api/session` | Current session info |
| POST | `/api/session/ping` | Keeps the session alive (real user activity) |
| GET | `/api/sessions` | List active sessions |
| POST | `/api/sessions/revoke-others` | Revoke all other sessions |
| POST | `/api/sessions/{sid}/revoke` | Revoke one other session |
| GET | `/api/state` | Full dashboard state (agents, projects, approvals, emails, messages, settings) |
| POST | `/api/projects` | Create a project `{client, brief, lead_type?, lead_area?, services?, token_cap?}` |
| GET | `/api/projects/{pid}` | Project details, tasks, briefs, emails |
| POST | `/api/projects/{pid}/cap` | Raise `token_cap` / `cost_cap` and resume |
| GET | `/api/projects/{pid}/download` | Download approved site + docs as a zip |
| GET | `/api/tasks/{tid}` | Task details with output, checks, review, file names |
| POST | `/api/tasks/{tid}/approve` | Approve a task that passed its checks |
| POST | `/api/tasks/{tid}/reject` | Send a task back with `{feedback}` |
| POST | `/api/emails/{eid}/send` | Send an approved outreach draft `{password}` |
| POST | `/api/emails/{eid}/discard` | Discard a draft email |
| POST | `/api/settings` | Set autopilot `{enabled, daily_limit}` |
| GET | `/api/log` | Action log (optional `?project_id=`) |
| POST | `/api/projects/{pid}/brief` | Edit the brief (when not active or planning) |
| POST | `/api/projects/{pid}/delete` | Delete a finished/paused project and its saved files |
| GET | `/api/backup` | Download a backup zip (database + client files) |
| GET | `/api/leads` | List saved leads (latest 100) |
| POST | `/api/leads/search` | Find public business listings `{kind, area}` and save them |
| POST | `/api/leads/{lid}/draft` | Ask the Sales Executive to write an email draft for a lead |
| GET | `/api/replies` | List lead replies found in IMAP |
| POST | `/api/replies/check` | Check the inbox for new lead replies |
| GET | `/api/tasks/{tid}/screenshot` | PNG preview of the task's generated website |

---

## 5. Data model (SQLite at `data/crewline.db`)

| Table | Key columns |
|---|---|
| `projects` | id, client, brief, lead_type, lead_area, services, status, plan, briefs, tokens_used, token_cap, cost_used, cost_cap, created_at, updated_at |
| `tasks` | id, project_id, idx, agent, title, instruction, status, output, review, checks, files, meta, feedback, attempts, rejections, started_at, finished_at |
| `messages` | id, project_id, ts, sender, receiver, text |
| `actions` | id, ts, project_id, task_id, agent, action, detail, tokens |
| `emails` | id, project_id, task_id, lead, to_addr, subject, body, phone, website, call_script, status, error, created_at, sent_at, follow_up_of |
| `leads` | id, name, address, website, email, phone, source_url, lead_type, lead_area, created_at |
| `replies` | id, msg_id, from_addr, subject, body, received_at |
| `sessions` | id, jti, created_at, last_seen, expires_at, ip, ua, revoked |
| `login_attempts` | id, ts, ip, kind, ok |
| `tenants` | id, name, plan, created_at |
| `users` | id, tenant_id, email, name, password (scrypt), totp_secret, totp_last, created_at, last_login_at |
| `settings` | tenant_id, key, value (JSON) |
| `jobs` | id, tenant_id, kind, ref, payload, status, attempts, available_at, locked_at, error, created_at |

Project status values: `queued`, `planning`, `active`, `completed`,
`paused_cap`, `error`.
Task status values: `pending`, `working`, `awaiting`, `approved`, `error`.
All workspace tables carry `tenant_id`. Workspace rows never cross tenants.

### Plans and limits

| Plan | Price | Active projects | Default / max tokens per project | Emails per day |
|---|---|---|---|---|
| Free | $0 | 1 | 50,000 / 75,000 | 5 |
| Starter | $29 | 5 | 150,000 / 250,000 | 20 |
| Pro | $99 | 25 | 500,000 / 1,000,000 | 100 |

Plan limits live in `crewline/plans.py`. Change a workspace plan with
`python -m crewline.admin set-plan <email> <free|starter|pro>`.

### Jobs and workers

Background work (`plan`, `task`, `autopilot`, `followups`) is stored in the `jobs`
table. The worker thread (`crewline/worker.py`) claims ready jobs; on Postgres it
uses `FOR UPDATE SKIP LOCKED` so several server instances do not run the same job.
A `kind, ref` unique partial index stops duplicate pending jobs. Failed jobs are
marked `error`. Stale `working` jobs are released after 5 minutes.

---

## 6. Hard checks (`crewline/checks.py`)

- **Frontend** (`index.html`, `style.css`, `script.js`): HTML tag balance, title,
  viewport meta, doctype, local links resolve to known files; `node --check`
  for JS; CSS brace balance.
- **Backend** (`api.py`, `requirements.txt`): Python `ast.parse` plus pyflakes
  undefined-name check.
- **AI engineer** (`assistant.js`, `faq.json`): JS syntax check and JSON parse.
- **All code**: empty-file check, security scan for API-key patterns, configured
  secrets, and `eval` / `new Function` / `document.write`.
- **Text roles**: minimum length (300 characters) and no lorem ipsum.
- **Sales executive**: at least one valid `DRAFTS_JSON` draft with subject and
  body.

---

## 7. Frontend notes

- **Themes**: `theme.js` sets `data-theme=dark|light`; tokens live in
  `static/css/app.css` under `:root`.
- **Login page**: the 6-digit code field stays hidden unless `/api/health`
  reports `totp_required: true`.
- **Dashboard**: polls `/api/state` every 3 seconds, pings `/api/session/ping`
  on real input (throttled to one per minute), and warns 2 minutes before the
  idle sign-out. Outreach drafts show the lead phone number, website link,
  call script, a `tel:` call link, a WhatsApp link, and a button that fills the
  new project form with that lead. When autopilot is on, approving and sending
  a draft also queues a new project for that lead.
- **Approval queue**: frontend tasks show a website screenshot preview.
- **Leads tab**: type a kind of business and a city or area. The Sales
  Executive finds public OpenStreetMap listings and saves them. Each lead has
  "Draft email" (adds a draft to Outreach drafts, with no project needed),
  Call, WhatsApp (when a phone number exists), and "Start project". Each lead
  has a "View on OpenStreetMap" link to its source listing, so you can check it
  is real. Direct lead drafts can be approved and sent like other drafts. The
  app never adds sample or invented leads.
- **Lead replies**: the Approvals tab has a "Check replies" button that reads
  IMAP and lists replies from addresses you emailed.
- **Follow-ups**: the scheduler creates one follow-up draft for a sent email
  after `FOLLOWUP_DAYS` if no reply arrived.
- **Project controls**: search projects, edit the brief, delete a finished or
  paused project, and see model call and email stats in the project dialog.
- **Backup**: the drawer has a "Download backup" button (SQLite snapshot + files).
  See `PLAN.md` for the missing-items list.
- **PWA**: `sw.js` caches only the app shell. `/api/` requests are never cached
  or intercepted. Bump `VERSION` in `sw.js` when shell files change.
- **Reduced motion**: animations are disabled when the OS asks for reduced motion.

---

## 8. Running checks and tests

```bash
pip install pytest
pytest -q                                  # 12 automated tests, placeholder mode
node --check static/js/app.js              # JS syntax check
.venv\Scripts\python.exe -m py_compile main.py crewline/*.py
```

`TESTING.md` has the manual test checklist for live-model checks.

---

## 9. Troubleshooting

| Problem | Cause and fix |
|---|---|
| Login says "Email, password or code is wrong" | Check `CEO_EMAIL` and `CEO_PASSWORD` (or `CEO_PASSWORD_HASH`) in `.env` and restart the server |
| "Too many failed attempts. Try again in 15 minutes." | Lockout from 5 failed logins. Wait, or clear rows in `login_attempts` in `data/crewline.db` (stop the server first) |
| Old page still shows after an update | Hard reload (Ctrl+F5). The service worker cache version is `crewline-shell-v3` |
| 6-digit code field is shown when not needed | It should be hidden. `/api/health` reports `totp_required`. If it is false, the field stays hidden |
| `llm_live: false` | No `LLM_API_KEY` set: placeholder mode is active |
| Project paused | Token or cost cap reached. Raise it from the project dialog |
| An errored task blocks the project | It appears in the approval queue with a red check. Reject it with feedback to retry |

---

## 10. Deployment (Render free tier)

Use `render.yaml` (Blueprint) or create a Web Service manually:

- Build: `pip install -r requirements.txt`
- Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Health check: `/api/health`
- Environment: `CEO_EMAIL`, `CEO_PASSWORD` (12+ chars) or `CEO_PASSWORD_HASH`,
  a long random `JWT_SECRET`, `TRUST_PROXY=true`, optional `LLM_API_KEY`,
  `CEO_TOTP_SECRET`, `RESEND_API_KEY`.

Free-tier caveats: the disk is erased on redeploy (download zips early), and the
service sleeps after about 15 minutes without traffic.
