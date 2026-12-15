# Test plan

## Automated (no keys, no network)
```bash
pip install pytest
pytest -q
```
Runs in placeholder mode (12 tests) and covers:
1. Auth: no cookie, a junk cookie and a wrong password are rejected; security headers are present.
1a. Security: CSRF header and Origin checks, lockout after 5 failures (even the right password is refused), idle timeout that ignores background polling, logout and remote session revocation, password re-check before email send, TOTP replay protection, scrypt hashing, secret and `eval` scanning.
2. Full workflow: create project, plan, first task lands in the queue with a passing check and a manager review; reject with feedback re-queues it (rejections = 1); approve all 8 tasks through to the final report; project status becomes `completed`.
3. Output: the zip contains `website/index.html`, `website/api.py`, `docs/*`, and `index.html` gets the assistant script injected.
4. Safety: an outreach email without an address or key is never sent (HTTP 400).
5. Caps: at the token cap the project pauses, nothing new reaches the queue, raising the cap resumes it.
6. Hard check: broken Python, undefined names, broken JS, HTML with a missing linked file or unclosed tags, lorem ipsum, and missing required files all fail.

## Manual (about 15 minutes, with a real LLM key)
| # | Steps | Expected |
|---|---|---|
| 1 | Open `/`, rotate phone, switch theme | 3D chart rotates; with OS "reduce motion" on it stays still |
| 2 | Open `/login.html` with a wrong password | Form shakes, clear error, password cleared; after 5 tries a countdown lock appears. Show/Hide and Caps Lock warning work |
| 2a | In devtools, check cookies | `crewline_session` is HttpOnly and SameSite=Strict; `document.cookie` does not list it |
| 2b | Sign in on two devices, open Security and sessions | Both listed; revoking one signs it out within one poll |
| 2c | Leave the dashboard idle past the timeout | Warning toast 2 minutes before, then the sign-in page with a notice |
| 3 | Sign in, resize below 960px | Hamburger opens the company chart drawer; bottom tabs Projects and Approvals; every control at least 44px |
| 4 | Tap a quick-fill example, start the project | Chart shows busy dots; messages feed fills in; first item reaches Approvals |
| 5 | Reject with empty feedback | Blocked with a hint; with feedback the agent redoes it and the card shows "redone 1×" |
| 6 | Look at a Frontend/Backend card | Real check results per file; if red, Approve is disabled |
| 7 | Approve everything | Project shows Delivered; download zip, open `website/index.html` |
| 8 | Sales task with lead type and area filled | Real listings in the work; drafts appear under Outreach drafts; Approve and send works only with a Resend key and an address |
| 9 | Set a token cap of 5000 | Project pauses with a message; "Add 50,000 tokens" resumes it |
| 10 | Turn autopilot on with items in the queue | Nothing new starts until the queue is empty; daily limit respected |
| 11 | Install the PWA, go offline, reopen | App shell loads; data calls fail with "Offline", never a stale cached API answer |
| 12 | Inspect the repo and `data/` | No `.env` in git; client files exist only for approved tasks |
