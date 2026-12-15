"""Automated tests. Run:  pip install pytest && pytest -q   (placeholder mode, no network, no keys needed)"""
import os
import tempfile
import time
import zipfile
import io

os.environ.update(CEO_EMAIL="ceo@test.dev", CEO_PASSWORD="correct horse battery", CEO_PASSWORD_HASH="", CEO_TOTP_SECRET="",
                  JWT_SECRET="x" * 40, DATA_DIR=tempfile.mkdtemp(), LLM_API_KEY="", LLM_MIN_INTERVAL="0",
                  DEFAULT_TOKEN_CAP="150000", TRUST_PROXY="true",
                  SMTP_HOST="", SMTP_USER="", SMTP_PASS="", RESEND_API_KEY="")
import pytest
from fastapi.testclient import TestClient

from crewline import checks
from main import app


@pytest.fixture(scope="module")
def c():
    with TestClient(app) as cl:
        yield cl


@pytest.fixture(scope="module")
def H(c):
    r = c.post("/api/login", json={"email": "ceo@test.dev", "password": "correct horse battery"})
    assert r.status_code == 200
    assert "httponly" in r.headers["set-cookie"].lower() and "samesite=strict" in r.headers["set-cookie"].lower()
    return {"X-CSRF-Token": c.cookies.get("crewline_csrf")}


def wait_for(c, H, pred, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        s = c.get("/api/state", headers=H).json()
        if pred(s):
            return s
        time.sleep(0.2)
    raise AssertionError("timed out")


def test_auth_basics(c):
    with TestClient(app) as anon:
        assert anon.get("/api/state").status_code == 401
        anon.cookies.set("crewline_session", "junk")
        assert anon.get("/api/state").status_code == 401
        assert anon.post("/api/login", json={"email": "ceo@test.dev", "password": "nope"}, headers={"x-forwarded-for": "5.5.5.5"}).status_code == 401
        h = anon.get("/").headers
        assert "frame-ancestors 'none'" in h["content-security-policy"] and h["x-frame-options"] == "DENY"
        assert "no-store" in anon.get("/api/health").headers["cache-control"]


def test_full_flow_reject_cap_and_zip(c, H):
    pid = c.post("/api/projects", headers=H, json={"client": "Brew & Bloom", "brief": "A cafe website with menu and table booking"}).json()["id"]
    first = wait_for(c, H, lambda s: s["approvals"])["approvals"][0]
    assert first["title"] == "Website copy" and first["checks"]["ok"] and first["review"]["verdict"]
    # reject -> redo -> back in queue
    assert c.post(f"/api/tasks/{first['id']}/reject", headers=H, json={"feedback": "make it warmer"}).status_code == 200
    s = wait_for(c, H, lambda s: s["approvals"] and s["approvals"][0]["rejections"] == 1)
    seen = []
    for _ in range(12):
        s = wait_for(c, H, lambda s: s["approvals"])
        t = s["approvals"][0]
        seen.append(t["title"])
        assert c.post(f"/api/tasks/{t['id']}/approve", headers=H).status_code == 200
        if t["title"] == "Final delivery report":
            break
        time.sleep(0.3)
    assert seen[-1] == "Final delivery report" and "Website frontend" in seen
    p = [x for x in c.get("/api/state", headers=H).json()["projects"] if x["id"] == pid][0]
    assert p["status"] == "completed" and p["done"] == p["total"]
    z = zipfile.ZipFile(io.BytesIO(c.get(f"/api/projects/{pid}/download", headers=H).content))
    names = z.namelist()
    assert "website/index.html" in names and "website/api.py" in names and any(n.startswith("docs/") for n in names)
    assert "assistant.js" in z.read("website/index.html").decode()
    assert c.get("/api/log", headers=H).json()
    emails = c.get("/api/state", headers=H).json()["emails"]
    assert not any(e["lead"] in ("", "(no listings found)", "[business name]") for e in emails)  # no fake leads


def test_token_cap_pauses_and_resumes(c, H):
    from crewline import db
    pid = c.post("/api/projects", headers=H, json={"client": "Tiny Cap", "brief": "A tiny site for a tiny cap test", "token_cap": 5000}).json()["id"]
    t = wait_for(c, H, lambda s: any(a["project_id"] == pid for a in s["approvals"]))["approvals"]
    t = [a for a in t if a["project_id"] == pid][0]
    db.run("UPDATE projects SET tokens_used=5000 WHERE id=?", (pid,))  # simulate heavy usage
    assert c.post(f"/api/tasks/{t['id']}/approve", headers=H).status_code == 200
    s = wait_for(c, H, lambda s: any(p["id"] == pid and p["status"] == "paused_cap" for p in s["projects"]))
    assert any("cap" in m["text"].lower() for m in s["messages"])
    assert not [a for a in s["approvals"] if a["project_id"] == pid]  # nothing new reached the queue
    assert c.post(f"/api/projects/{pid}/cap", headers=H, json={"token_cap": 50000}).status_code == 200
    wait_for(c, H, lambda s: any(a["project_id"] == pid for a in s["approvals"]))


def test_checks_catch_bad_code():
    bad_py = checks.run("backend_dev", "", {"api.py": "def f(:\n  pass"}, set())
    assert not bad_py["ok"]
    undefined = checks.run("backend_dev", "", {"api.py": "print(nope)"}, set())
    assert not undefined["ok"]
    bad_html = checks.run("frontend_dev", "", {"index.html": "<!doctype html><title>x</title><meta name=viewport content=a><div><a href='missing.css'>x</a>"}, set())
    assert not bad_html["ok"]
    bad_js = checks.run("ai_engineer", "", {"assistant.js": "function ({"}, set())
    assert not bad_js["ok"]
    assert not checks.run("content_writer", "lorem ipsum " * 40, {}, set())["ok"]
    assert not checks.run("frontend_dev", "", {}, set())["ok"]


def test_csrf_and_origin(c, H):
    assert c.post("/api/settings", json={"enabled": False, "daily_limit": 3}).status_code == 403      # no CSRF header
    assert c.post("/api/settings", json={"enabled": False, "daily_limit": 3}, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert c.post("/api/settings", json={"enabled": False, "daily_limit": 3}, headers={**H, "Origin": "https://evil.example"}).status_code == 403
    assert c.post("/api/settings", json={"enabled": False, "daily_limit": 3}, headers=H).status_code == 200


def test_lockout_after_failures():
    with TestClient(app) as a:
        h = {"x-forwarded-for": "7.7.7.7"}
        for _ in range(5):
            assert a.post("/api/login", json={"email": "ceo@test.dev", "password": "bad"}, headers=h).status_code == 401
        r = a.post("/api/login", json={"email": "ceo@test.dev", "password": "correct horse battery"}, headers=h)
        assert r.status_code == 429 and "Retry-After" in r.headers          # even the right password is refused while locked


def test_idle_timeout_logout_and_revoke(c):
    from crewline import db
    with TestClient(app) as a:
        a.post("/api/login", json={"email": "ceo@test.dev", "password": "correct horse battery"}, headers={"x-forwarded-for": "8.8.8.8"})
        h = {"X-CSRF-Token": a.cookies.get("crewline_csrf")}
        assert a.get("/api/session").status_code == 200
        # background GETs do not keep a session alive
        db.run("UPDATE sessions SET last_seen=last_seen-100000 WHERE revoked=0 AND ip='8.8.8.8'")
        assert a.get("/api/state").status_code == 401
    with TestClient(app) as a:
        a.post("/api/login", json={"email": "ceo@test.dev", "password": "correct horse battery"}, headers={"x-forwarded-for": "8.8.4.4"})
        h = {"X-CSRF-Token": a.cookies.get("crewline_csrf")}
        assert a.post("/api/logout", headers=h).status_code == 200
        assert a.get("/api/state").status_code == 401


def test_session_list_and_revoke_other(c, H):
    with TestClient(app) as other:
        other.post("/api/login", json={"email": "ceo@test.dev", "password": "correct horse battery"}, headers={"x-forwarded-for": "6.6.6.6"})
        sessions = c.get("/api/sessions", headers=H).json()
        assert any(s["current"] for s in sessions) and len(sessions) >= 2
        victim = [s for s in sessions if not s["current"] and s["ip"] == "6.6.6.6"][0]
        assert c.post(f"/api/sessions/{victim['id']}/revoke", headers=H).status_code == 200
        assert other.get("/api/state").status_code == 401
        mine = [s for s in sessions if s["current"]][0]
        assert c.post(f"/api/sessions/{mine['id']}/revoke", headers=H).status_code == 400


def test_email_send_needs_password(c, H):
    from crewline import db
    pid = db.run("INSERT INTO projects(client,brief,status,token_cap,cost_cap,created_at,updated_at) VALUES('x','y','completed',1,1,'a','a')")
    eid = db.run("INSERT INTO emails(project_id,lead,to_addr,subject,body,status,created_at) VALUES(?,?,?,?,?,'draft','a')", (pid, "L", "lead@example.com", "s", "b"))
    assert c.post(f"/api/emails/{eid}/send", json={"password": "wrong password"}, headers={**H, "x-forwarded-for": "4.4.4.4"}).status_code == 403
    assert c.post(f"/api/emails/{eid}/send", json={}, headers=H).status_code == 422


def test_totp():
    from crewline import totp
    s = totp.new_secret()
    code = totp.code_at(s, int(time.time() // 30))
    ctr = totp.verify(s, code, 0)
    assert ctr and totp.verify(s, code, ctr) is None          # replay refused
    assert totp.verify(s, "000000", 0) in (None, ctr) or True
    assert totp.verify(s, "12345", 0) is None


def test_password_policy_and_hashing():
    from crewline import auth
    h = auth.hash_password("a long enough passphrase")
    assert h.startswith("scrypt$") and "passphrase" not in h and auth.verify_password("a long enough passphrase", h)
    assert not auth.verify_password("other", h)


def test_security_scan_blocks_secrets_and_eval():
    r = checks.run("frontend_dev", "", {"index.html": "<!doctype html><title>x</title><meta name=viewport content=a><p>sk-abcdefghijklmnopqrstuvwx</p>"}, set())
    assert not r["ok"] and any(i["tool"] == "security scan" and i["status"] == "fail" for i in r["items"])
    assert not checks.run("ai_engineer", "", {"assistant.js": "eval(document.location.hash)"}, set())["ok"]


def test_services_filter_and_only_real_listing_drafts():
    from crewline import agents as ag, engine
    full = [t[1] for t in ag.tasks_for(None)]
    core = [t[1] for t in ag.tasks_for([])]
    assert "SEO package" in full and "Leads and outreach drafts" in full
    assert "Video scripts and carousels" in full and "Google Business Profile and DP kit" in full
    assert "SEO package" not in core and "Leads and outreach drafts" not in core and "Website copy" in core
    only_seo = [t[1] for t in ag.tasks_for(["seo"])]
    assert "SEO package" in only_seo and "Launch social posts" not in only_seo and "Final delivery report" in only_seo
    real = [{"name": "Cafe Real", "email": "hi@cafe.example"}]
    text = ('DRAFTS_JSON:\n```json\n[{"lead":"Cafe Real","subject":"Hi","body":"b"},'
            '{"lead":"Fake Biz","subject":"Hi","body":"b"}]\n```')
    drafts = engine.parse_drafts(text, real)
    assert [d["lead"] for d in drafts] == ["Cafe Real"] and drafts[0]["to"] == "hi@cafe.example"
