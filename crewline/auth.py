"""Authentication and authorization for multi-tenant accounts.
- Password: scrypt-hashed, never compared in plain text.
- Session: signed JWT in an HttpOnly, SameSite=Strict cookie, backed by a revocable DB row tied to a user and workspace.
- Absolute expiry plus an idle timeout. Background polling does not keep a session alive; real activity does.
- CSRF: every non-GET request needs an X-CSRF-Token derived from the session (plus an Origin check in main.py).
- Brute force: failed attempts are counted in the database; per-IP and global lockouts apply to login and step-up.
- A legacy single-user account can be seeded from CEO_EMAIL / CEO_PASSWORD on first start."""
import base64
import hashlib
import hmac
import ipaddress
import os
import re
import secrets
import time

import jwt
from fastapi import HTTPException, Request, Response

from . import config as C, db, plans, totp

COOKIE, CSRF_COOKIE = "crewline_session", "crewline_csrf"
WEAK = {"password", "password123", "changeme", "admin", "administrator", "letmein", "qwerty123456",
        "123456789012", "12345678", "qwerty123", "password1"}
EMAIL_RE = re.compile(r"^[^@\s<>,;]{1,64}@[^@\s<>,;]{1,190}\.[A-Za-z]{2,}$")
MIN_PASSWORD = 8
_DUMMY = None


def hash_password(pw, salt=None):
    salt = salt or os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(h).decode()


def verify_password(pw, stored):
    try:
        _, s, h = stored.split("$")
        salt, want = base64.b64decode(s), base64.b64decode(h)
    except Exception:
        return False
    got = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(got, want)


def password_problem(pw):
    if not pw or len(pw) < MIN_PASSWORD or pw.lower() in WEAK or "change-me" in pw.lower():
        return f"Password must be at least {MIN_PASSWORD} characters and not a common phrase."
    return None


def ensure_legacy_user():
    """Seed one workspace + owner from CEO_EMAIL / CEO_PASSWORD when the database has no users yet.
    Existing single-user rows (tenant_id 1) stay in that workspace."""
    if db.row("SELECT id FROM users LIMIT 1"):
        return
    if not C.CEO_EMAIL or not (C.CEO_PASSWORD or C.CEO_PASSWORD_HASH):
        return
    if C.CEO_PASSWORD_HASH:
        stored = C.CEO_PASSWORD_HASH
    else:
        pw = C.CEO_PASSWORD
        if len(pw) < 12 or pw.lower() in WEAK or "change-me" in pw.lower():
            return
        stored = hash_password(pw)
    tid = db.run("INSERT INTO tenants(name,plan,created_at) VALUES(?,?,?)", ("My company", plans.DEFAULT_PLAN, db.now()))
    db.run("INSERT INTO users(tenant_id,email,name,password,totp_secret,totp_last,created_at) VALUES(?,?,?,?,?,0,?)",
           (tid, C.CEO_EMAIL, "Owner", stored, C.CEO_TOTP_SECRET, db.now()))
    for table in ("projects", "tasks", "messages", "actions", "emails", "replies", "leads", "settings"):
        db.run(f"UPDATE {table} SET tenant_id=? WHERE tenant_id IS NULL OR tenant_id=0", (tid,))
    db.run("UPDATE sessions SET user_id=(SELECT id FROM users WHERE tenant_id=?), tenant_id=? WHERE tenant_id IS NULL OR tenant_id=0",
           (tid, tid))


def totp_required(user):
    return bool(user.get("totp_secret"))


def client_ip(request):
    if C.TRUST_PROXY:
        fwd = request.headers.get("x-forwarded-for", "")
        if fwd:
            # A proxy appends the real peer address at the right end. Taking the right-most
            # entry stops a client from choosing its own address with a fake header value.
            last = fwd.split(",")[-1].strip()
            try:
                return str(ipaddress.ip_address(last))[:64]
            except ValueError:
                pass
    return (request.client.host if request.client else "?")[:64]


def audit(what, detail="", tenant_id=1):
    db.run("INSERT INTO actions(tenant_id,ts,project_id,task_id,agent,action,detail,tokens) VALUES(?,?,?,?,?,?,?,0)",
           (tenant_id, db.now(), None, None, "ceo", what, detail[:300]))


# ---------- brute-force lockout ----------
WINDOW = 900


def _record(ip, kind, ok):
    db.run("INSERT INTO login_attempts(ts,ip,kind,ok) VALUES(?,?,?,?)", (time.time(), ip, kind, int(ok)))


def _check_lock(ip):
    since = time.time() - WINDOW
    mine = db.rows("SELECT ts FROM login_attempts WHERE ok=0 AND ip=? AND ts>? ORDER BY ts DESC", (ip, since))
    if len(mine) < 5:
        return
    wait = int(WINDOW - (time.time() - mine[0]["ts"])) + 1
    raise HTTPException(429, f"Too many failed attempts. Try again in {max(1, wait // 60 + 1)} minutes.",
                        headers={"Retry-After": str(wait)})


def _signup_throttle(ip):
    since = time.time() - 3600
    n = db.row("SELECT COUNT(*) c FROM login_attempts WHERE kind='signup' AND ip=? AND ts>?", (ip, since))["c"]
    if n >= 10:
        raise HTTPException(429, "Too many signups from this address. Try again later.")


# ---------- cookies and sessions ----------
def _secure(request):
    if C.COOKIE_SECURE in ("true", "1"):
        return True
    if C.COOKIE_SECURE in ("false", "0"):
        return False
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "") == "https"


def csrf_for(jti):
    return hmac.new(C.JWT_SECRET.encode(), jti.encode(), hashlib.sha256).hexdigest()[:40]


def _start_session(request, response, user):
    jti = secrets.token_urlsafe(24)
    now = time.time()
    exp = int(now + C.TOKEN_TTL_HOURS * 3600)
    ip = client_ip(request)
    db.run("DELETE FROM sessions WHERE expires_at<?", (now - 7 * 86400,))
    db.run("INSERT INTO sessions(jti,user_id,tenant_id,created_at,last_seen,expires_at,ip,ua) VALUES(?,?,?,?,?,?,?,?)",
           (jti, user["id"], user["tenant_id"], now, now, exp, ip, (request.headers.get("user-agent") or "")[:200]))
    token = jwt.encode({"sub": user["email"], "uid": user["id"], "tid": user["tenant_id"], "jti": jti,
                        "iat": int(now), "exp": exp}, C.JWT_SECRET, algorithm="HS256")
    sec, age = _secure(request), int(C.TOKEN_TTL_HOURS * 3600)
    response.set_cookie(COOKIE, token, max_age=age, httponly=True, samesite="strict", secure=sec, path="/")
    response.set_cookie(CSRF_COOKIE, csrf_for(jti), max_age=age, httponly=False, samesite="strict", secure=sec, path="/")
    return exp


def signup(request: Request, response: Response, email, password, company, name):
    if not C.SIGNUP_ENABLED:
        raise HTTPException(403, "New signups are closed right now.")
    ip = client_ip(request)
    _signup_throttle(ip)
    _record(ip, "signup", False)  # count every attempt, not only successful signups
    email = (email or "").strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(400, "Enter a valid email address.")
    problem = password_problem(password or "")
    if problem:
        raise HTTPException(400, problem)
    company = re.sub(r"[\x00-\x1f]", "", company or "").strip()[:80]
    name = re.sub(r"[\x00-\x1f]", "", name or "").strip()[:80]
    if not company:
        company = email.split("@")[0][:80] or "My company"
    if not name:
        name = "Owner"
    if db.row("SELECT id FROM users WHERE email=?", (email,)):
        raise HTTPException(400, "An account with this email already exists. Sign in instead.")
    try:
        tid = db.run("INSERT INTO tenants(name,plan,created_at) VALUES(?,?,?)",
                     (company, plans.DEFAULT_PLAN, db.now()))
        uid = db.run("INSERT INTO users(tenant_id,email,name,password,totp_secret,totp_last,created_at) "
                     "VALUES(?,?,?,?,?,0,?)", (tid, email, name, hash_password(password), "", db.now()))
    except Exception:
        raise HTTPException(400, "An account with this email already exists. Sign in instead.")
    user = db.row("SELECT * FROM users WHERE id=?", (uid,))
    exp = _start_session(request, response, user)
    audit("signup", email, tid)
    return {"ok": True, "expires_at": exp, "email": email}


def login(request: Request, response: Response, email, password, code):
    global _DUMMY
    ip = client_ip(request)
    _check_lock(ip)
    email = (email or "").strip().lower()
    user = db.row("SELECT * FROM users WHERE email=?", (email,))
    if user:
        ok = verify_password(password or "", user["password"])
    else:
        if _DUMMY is None:
            _DUMMY = hash_password(secrets.token_urlsafe(16))
        verify_password(password or "", _DUMMY)
        ok = False
    if user and totp_required(user):
        counter = totp.verify(user["totp_secret"], code or "", int(user["totp_last"] or 0))
        ok &= counter is not None
        if ok:
            db.run("UPDATE users SET totp_last=? WHERE id=?", (counter, user["id"]))  # a code works once
    if not ok or not user:
        _record(ip, "login", False)
        audit("login_failed", f"ip {ip}", user["tenant_id"] if user else 1)
        time.sleep(0.4)
        raise HTTPException(401, "Email, password or code is wrong.")
    db.run("UPDATE users SET last_login_at=? WHERE id=?", (db.now(), user["id"]))
    exp = _start_session(request, response, user)
    _record(ip, "login", True)
    audit("login_ok", f"ip {ip}", user["tenant_id"])
    return {"ok": True, "expires_at": exp, "email": user["email"]}


def _session(request: Request):
    tok = request.cookies.get(COOKIE)
    if not tok:
        raise HTTPException(401, "Sign in required.")
    try:
        data = jwt.decode(tok, C.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired. Sign in again.")
    s = db.row("SELECT s.*, u.email AS email, u.name AS name, u.totp_secret AS totp_secret "
               "FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.jti=?", (data.get("jti"),))
    if not s or s["revoked"] or data.get("uid") != s["user_id"] or data.get("tid") != s["tenant_id"]:
        raise HTTPException(401, "Session ended. Sign in again.")
    if time.time() - s["last_seen"] > C.IDLE_MINUTES * 60:
        db.run("UPDATE sessions SET revoked=1 WHERE id=?", (s["id"],))
        raise HTTPException(401, f"Signed out after {C.IDLE_MINUTES} minutes of inactivity.")
    return s


def require_user(request: Request):
    s = _session(request)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        sent = request.headers.get("x-csrf-token", "")
        if not hmac.compare_digest(sent.encode(), csrf_for(s["jti"]).encode()):
            raise HTTPException(403, "Security check failed. Reload the page and try again.")
        db.run("UPDATE sessions SET last_seen=? WHERE id=?", (time.time(), s["id"]))  # real activity keeps you signed in
    request.state.session = s
    return s


# Kept as an alias for older imports.
require_ceo = require_user


def logout(request: Request, response: Response):
    try:
        s = _session(request)
        db.run("UPDATE sessions SET revoked=1 WHERE id=?", (s["id"],))
        audit("logout", "", s["tenant_id"])
    except HTTPException:
        pass
    response.delete_cookie(COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


def list_sessions(user_id, current_id):
    out = db.rows("SELECT id,created_at,last_seen,expires_at,ip,ua FROM sessions WHERE user_id=? AND revoked=0 "
                  "AND expires_at>? ORDER BY last_seen DESC", (user_id, time.time()))
    return [dict(s, current=s["id"] == current_id) for s in out]


def revoke(sid, current_user_id, current_id=None, others=False):
    if others:
        db.run("UPDATE sessions SET revoked=1 WHERE user_id=? AND id!=? AND revoked=0", (current_user_id, current_id))
    else:
        db.run("UPDATE sessions SET revoked=1 WHERE id=? AND user_id=?", (sid, current_user_id))
    audit("sessions_revoked", "others" if others else f"id {sid}")


def confirm_password(request: Request, password):
    """Step-up check for sensitive actions (sending email). Failures count toward the same lockout."""
    s = getattr(request.state, "session", None)
    if not s:
        raise HTTPException(401, "Sign in required.")
    ip = client_ip(request)
    _check_lock(ip)
    user = db.row("SELECT * FROM users WHERE id=?", (s["user_id"],))
    if not user or not verify_password(password or "", user["password"]):
        _record(ip, "stepup", False)
        audit("stepup_failed", f"ip {ip}", s["tenant_id"])
        raise HTTPException(403, "That password is not right.")
