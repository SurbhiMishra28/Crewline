"""Authentication and authorization.
- Password: scrypt-hashed, never compared in plain text. Optional TOTP second factor.
- Session: signed JWT in an HttpOnly, SameSite=Strict cookie, backed by a server-side session row so it can be revoked.
- Absolute expiry plus an idle timeout. Background polling does not keep a session alive; real activity does.
- CSRF: every non-GET request needs an X-CSRF-Token derived from the session (plus an Origin check in main.py).
- Brute force: failed attempts are counted in the database; per-IP and global lockouts apply to login and step-up."""
import base64
import hashlib
import hmac
import os
import secrets
import time

import jwt
from fastapi import HTTPException, Request, Response

from . import config as C, db, totp

COOKIE, CSRF_COOKIE = "crewline_session", "crewline_csrf"
WEAK = {"password", "password123", "changeme", "admin", "administrator", "letmein", "qwerty123456", "123456789012"}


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


def password_problem():
    if C.CEO_PASSWORD_HASH:
        return None
    pw = C.CEO_PASSWORD
    if not pw:
        return "CEO_PASSWORD is not set."
    if len(pw) < 12 or pw.lower() in WEAK or "change-me" in pw.lower():
        return "CEO_PASSWORD must be at least 12 characters and not a placeholder."
    return None


_STORED = C.CEO_PASSWORD_HASH or (hash_password(C.CEO_PASSWORD) if C.CEO_PASSWORD else "")


def login_configured():
    return bool(C.CEO_EMAIL and _STORED and not password_problem())


def login_problem():
    if not C.CEO_EMAIL:
        return "CEO_EMAIL is not set."
    return password_problem()


def totp_required():
    return bool(C.CEO_TOTP_SECRET)


def client_ip(request):
    if C.TRUST_PROXY:
        fwd = request.headers.get("x-forwarded-for", "")
        if fwd:
            return fwd.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "?")[:64]


def audit(what, detail=""):
    db.run("INSERT INTO actions(ts,project_id,task_id,agent,action,detail,tokens) VALUES(?,?,?,?,?,?,0)",
           (db.now(), None, None, "ceo", what, detail[:300]))


# ---------- brute-force lockout ----------
WINDOW = 900


def _record(ip, kind, ok):
    db.run("INSERT INTO login_attempts(ts,ip,kind,ok) VALUES(?,?,?,?)", (time.time(), ip, kind, int(ok)))


def _check_lock(ip):
    since = time.time() - WINDOW
    mine = db.rows("SELECT ts FROM login_attempts WHERE ok=0 AND ip=? AND ts>? ORDER BY ts DESC", (ip, since))
    glob = db.row("SELECT COUNT(*) c, MAX(ts) t FROM login_attempts WHERE ok=0 AND ts>?", (since,))
    if len(mine) >= 5:
        wait = int(WINDOW - (time.time() - mine[0]["ts"])) + 1
    elif glob["c"] >= 40:
        wait = int(WINDOW - (time.time() - glob["t"])) + 1
    else:
        return
    raise HTTPException(429, f"Too many failed attempts. Try again in {max(1, wait // 60 + 1)} minutes.", headers={"Retry-After": str(wait)})


# ---------- cookies and sessions ----------
def _secure(request):
    if C.COOKIE_SECURE in ("true", "1"):
        return True
    if C.COOKIE_SECURE in ("false", "0"):
        return False
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "") == "https"


def csrf_for(jti):
    return hmac.new(C.JWT_SECRET.encode(), jti.encode(), hashlib.sha256).hexdigest()[:40]


def login(request: Request, response: Response, email, password, code):
    if not login_configured():
        raise HTTPException(503, "Login is not set up. " + (login_problem() or "") + " Fix .env and restart.")
    ip = client_ip(request)
    _check_lock(ip)
    ok = verify_password(password, _STORED)
    ok &= hmac.compare_digest(email.strip().lower().encode(), C.CEO_EMAIL.encode())
    if totp_required():
        last = int(db.get_setting("totp_last", 0) or 0)
        counter = totp.verify(C.CEO_TOTP_SECRET, code, last)
        ok &= counter is not None
        if ok:
            db.set_setting("totp_last", counter)  # a code works once
    if not ok:
        _record(ip, "login", False)
        audit("login_failed", f"ip {ip}")
        time.sleep(0.4)
        raise HTTPException(401, "Email, password or code is wrong.")
    jti = secrets.token_urlsafe(24)
    now = time.time()
    exp = int(now + C.TOKEN_TTL_HOURS * 3600)
    db.run("DELETE FROM sessions WHERE expires_at<?", (now - 7 * 86400,))
    db.run("INSERT INTO sessions(jti,created_at,last_seen,expires_at,ip,ua) VALUES(?,?,?,?,?,?)",
           (jti, now, now, exp, ip, (request.headers.get("user-agent") or "")[:200]))
    token = jwt.encode({"sub": C.CEO_EMAIL, "jti": jti, "iat": int(now), "exp": exp}, C.JWT_SECRET, algorithm="HS256")
    sec, age = _secure(request), int(C.TOKEN_TTL_HOURS * 3600)
    response.set_cookie(COOKIE, token, max_age=age, httponly=True, samesite="strict", secure=sec, path="/")
    response.set_cookie(CSRF_COOKIE, csrf_for(jti), max_age=age, httponly=False, samesite="strict", secure=sec, path="/")
    _record(ip, "login", True)
    audit("login_ok", f"ip {ip}")
    return {"ok": True, "expires_at": exp}


def _session(request: Request):
    tok = request.cookies.get(COOKIE)
    if not tok:
        raise HTTPException(401, "Sign in required.")
    try:
        data = jwt.decode(tok, C.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired. Sign in again.")
    s = db.row("SELECT * FROM sessions WHERE jti=?", (data.get("jti"),))
    if not s or s["revoked"] or data.get("sub") != C.CEO_EMAIL:
        raise HTTPException(401, "Session ended. Sign in again.")
    if time.time() - s["last_seen"] > C.IDLE_MINUTES * 60:
        db.run("UPDATE sessions SET revoked=1 WHERE id=?", (s["id"],))
        raise HTTPException(401, f"Signed out after {C.IDLE_MINUTES} minutes of inactivity.")
    return s


def require_ceo(request: Request):
    s = _session(request)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        sent = request.headers.get("x-csrf-token", "")
        if not hmac.compare_digest(sent.encode(), csrf_for(s["jti"]).encode()):
            raise HTTPException(403, "Security check failed. Reload the page and try again.")
        db.run("UPDATE sessions SET last_seen=? WHERE id=?", (time.time(), s["id"]))  # real activity keeps you signed in
    request.state.session = s
    return s


def logout(request: Request, response: Response):
    try:
        s = _session(request)
        db.run("UPDATE sessions SET revoked=1 WHERE id=?", (s["id"],))
        audit("logout", "")
    except HTTPException:
        pass
    response.delete_cookie(COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


def list_sessions(current_id):
    out = db.rows("SELECT id,created_at,last_seen,expires_at,ip,ua FROM sessions WHERE revoked=0 AND expires_at>? ORDER BY last_seen DESC", (time.time(),))
    return [dict(s, current=s["id"] == current_id) for s in out]


def revoke(sid, current_id, others=False):
    if others:
        db.run("UPDATE sessions SET revoked=1 WHERE id!=? AND revoked=0", (current_id,))
    else:
        db.run("UPDATE sessions SET revoked=1 WHERE id=?", (sid,))
    audit("sessions_revoked", "others" if others else f"id {sid}")


def confirm_password(request: Request, password):
    """Step-up check for sensitive actions (sending email). Failures count toward the same lockout."""
    ip = client_ip(request)
    _check_lock(ip)
    if not verify_password(password or "", _STORED):
        _record(ip, "stepup", False)
        audit("stepup_failed", f"ip {ip}")
        raise HTTPException(403, "That password is not right.")
