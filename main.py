"""Crewline: a multi-tenant SaaS where every workspace is an AI-agent software company with one human approver.
Run: uvicorn main:app"""
import asyncio
import io
import json
import logging
import os
import re
import time
from collections import defaultdict, deque
from urllib.parse import quote, urlencode, urlparse
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from crewline import agents as ag, auth, chatbot, config as C, db, engine, inbox, leads as leadsmod, llm, mailer, payments, plans, preview, worker

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("crewline")


async def scheduler():
    """Enqueue periodic jobs. The worker claims them, so several server instances stay safe."""
    while True:
        await asyncio.sleep(max(5, C.AUTOPILOT_INTERVAL))
        try:
            engine.enqueue(0, "autopilot", "", {})
            engine.enqueue(0, "followups", "", {})
        except Exception:
            log.exception("scheduler failed")


@asynccontextmanager
async def lifespan(app):
    db.init()
    auth.ensure_legacy_user()
    if C.JWT_SECRET_IS_RANDOM:
        log.warning("JWT_SECRET is not set: sessions end whenever the server restarts.")
    engine.recover()
    worker.start()
    task = asyncio.create_task(scheduler())
    yield
    task.cancel()
    worker.stop()


app = FastAPI(title="Crewline", lifespan=lifespan)
U = Depends(auth.require_user)


class SignupIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=500)
    company: str = Field(default="", max_length=80)
    name: str = Field(default="", max_length=80)


class LoginIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=500)
    code: str = Field(default="", max_length=12)


class ConfirmIn(BaseModel):
    password: str = Field(max_length=500)


class ProjectIn(BaseModel):
    client: str = Field(min_length=1, max_length=80)
    brief: str = Field(min_length=10, max_length=4000)
    lead_type: str = Field(default="", max_length=60)
    lead_area: str = Field(default="", max_length=80)
    services: Optional[list[str]] = Field(default=None, max_length=10)
    token_cap: Optional[int] = Field(default=None, ge=5000, le=1_500_000)


EMAIL_RE = re.compile(r"^[^@\s<>,;]{1,64}@[^@\s<>,;]{1,190}\.[A-Za-z]{2,}$")


class RejectIn(BaseModel):
    feedback: str = Field(min_length=3, max_length=2000)


class CapIn(BaseModel):
    token_cap: Optional[int] = Field(default=None, ge=5000, le=1_500_000)
    cost_cap: Optional[float] = Field(default=None, gt=0, le=1000)


class SettingsIn(BaseModel):
    enabled: bool
    daily_limit: int = Field(default=C.AUTOPILOT_DAILY_LIMIT, ge=1, le=100)


class BriefIn(BaseModel):
    brief: str = Field(min_length=10, max_length=4000)


class LeadSearchIn(BaseModel):
    kind: str = Field(min_length=2, max_length=60)
    area: str = Field(min_length=2, max_length=80)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1200)
    lang: str = Field(default="en", max_length=8)


class EmailToIn(BaseModel):
    to_addr: str = Field(min_length=3, max_length=200)


# ---------- public ----------
@app.get("/api/health")
def health():
    return {"ok": True, "signup": C.SIGNUP_ENABLED}


@app.get("/api/plans")
def plan_list():
    return {"plans": plans.public(), "contact": C.SALES_EMAIL}


@app.post("/api/signup")
def signup(body: SignupIn, request: Request, response: Response):
    return auth.signup(request, response, body.email, body.password, body.company, body.name)


@app.post("/api/login")
def login(body: LoginIn, request: Request, response: Response):
    return auth.login(request, response, body.email, body.password, body.code)


@app.post("/api/logout")
def logout(request: Request, response: Response):
    auth.logout(request, response)
    return {"ok": True}


@app.get("/api/session")
def session(u=U):
    ten = engine.tenant(u["tenant_id"]) or {"name": "", "plan": plans.DEFAULT_PLAN}
    lim = plans.limits(ten.get("plan"))
    return {"email": u["email"], "name": u["name"], "workspace": ten.get("name"),
            "plan": lim["key"], "plan_name": lim["name"], "limits": lim,
            "expires_at": u["expires_at"], "idle_minutes": C.IDLE_MINUTES, "totp": auth.totp_required(u)}


@app.post("/api/session/ping")
def ping(_=U):
    return {"ok": True}


@app.get("/api/sessions")
def sessions(u=U):
    return auth.list_sessions(u["user_id"], u["id"])


@app.post("/api/sessions/revoke-others")
def revoke_others(u=U):
    auth.revoke(None, u["user_id"], current_id=u["id"], others=True)
    return {"ok": True}


@app.post("/api/sessions/{sid}/revoke")
def revoke_one(sid: int, u=U):
    if sid == u["id"]:
        raise HTTPException(400, "Use Sign out to end this session.")
    auth.revoke(sid, u["user_id"])
    return {"ok": True}


# ---------- workspace owner routes ----------
@app.get("/api/state")
def state(u=U):
    tid = u["tenant_id"]
    ten = engine.tenant(tid) or {"name": "", "plan": plans.DEFAULT_PLAN}
    lim = plans.limits(ten.get("plan"))
    busy = set(engine.busy_agents())
    agents = [dict(a, busy=a["key"] in busy) for a in ag.roster()]
    projects = []
    for p in db.rows("SELECT * FROM projects WHERE tenant_id=? ORDER BY id DESC LIMIT 50", (tid,)):
        ts = db.rows("SELECT title,status FROM tasks WHERE project_id=? AND tenant_id=? ORDER BY idx", (p["id"], tid))
        cur = next((t["title"] for t in ts if t["status"] in ("working", "reviewing", "awaiting", "pending", "error")), None)
        projects.append({k: p[k] for k in ("id", "client", "brief", "status", "tokens_used", "token_cap", "cost_used", "cost_cap", "created_at",
                                           "payment_status", "payment_link", "payment_qr", "payment_ref", "payment_paid_at", "price_inr")} |
                        {"done": sum(t["status"] == "approved" for t in ts), "total": len(ts) or len(ag.PIPELINE), "current": cur})
    appr = []
    for t in db.rows("SELECT t.id,t.title,t.agent,t.idx,t.project_id,t.status,t.checks,t.review,t.attempts,t.rejections,t.finished_at,p.client "
                     "FROM tasks t JOIN projects p ON p.id=t.project_id WHERE p.tenant_id=? AND t.status IN ('awaiting','error') "
                     "ORDER BY t.finished_at", (tid,)):
        appr.append(dict(t, checks=db.jload(t["checks"], {}) or {}, review=db.jload(t["review"]),
                         agent_name=ag.AGENTS[t["agent"]]["name"]))
    emails = db.rows("SELECT e.id,e.project_id,e.task_id,e.lead,e.to_addr,e.subject,e.phone,e.website,e.call_script,e.whatsapp_msg,"
                     "e.status,e.error,e.created_at,e.sent_at,e.follow_up_of,"
                     "COALESCE(p.client,e.lead) AS client,"
                     "COALESCE(p.lead_type,(SELECT l.lead_type FROM leads l WHERE l.tenant_id=e.tenant_id "
                     "AND lower(l.name)=lower(e.lead) ORDER BY l.id DESC LIMIT 1),'') AS lead_type,"
                     "COALESCE(p.lead_area,(SELECT l.lead_area FROM leads l WHERE l.tenant_id=e.tenant_id "
                     "AND lower(l.name)=lower(e.lead) ORDER BY l.id DESC LIMIT 1),'') AS lead_area "
                     "FROM emails e LEFT JOIN projects p ON p.id=e.project_id "
                     "WHERE e.tenant_id=? AND e.status='draft' ORDER BY e.id", (tid,))
    ap = db.get_setting("autopilot", {"enabled": False, "daily_limit": C.AUTOPILOT_DAILY_LIMIT}, tid)
    replies = db.rows("SELECT r.*,"
                      "(SELECT e.lead FROM emails e WHERE e.tenant_id=r.tenant_id AND lower(e.to_addr)=lower(r.from_addr) "
                      "ORDER BY e.id DESC LIMIT 1) AS lead_name "
                      "FROM replies r WHERE r.tenant_id=? ORDER BY r.id DESC LIMIT 50", (tid,))
    return {"agents": agents, "projects": projects, "approvals": appr, "emails": emails,
            "leads": db.rows("SELECT * FROM leads WHERE tenant_id=? ORDER BY id DESC LIMIT 100", (tid,)),
            "replies": replies,
            "messages": db.rows("SELECT m.id,m.ts,m.sender,m.receiver,m.text,p.client FROM messages m "
                                "LEFT JOIN projects p ON p.id=m.project_id WHERE m.tenant_id=? ORDER BY m.id DESC LIMIT 80", (tid,)),
            "settings": {"autopilot": ap, "started_today": engine.started_today(tid), "llm_live": llm.is_live(),
                         "model": C.LLM_MODEL if llm.is_live() else None, "default_cap": lim["default_token_cap"],
                         "plan": lim["key"], "plan_name": lim["name"], "limits": lim, "workspace": ten.get("name"),
                         "max_token_cap": lim["max_token_cap"], "project_price_inr": C.PROJECT_PRICE_INR,
                         "upi_payment": bool(C.UPI_ID)}}


@app.post("/api/projects")
def create_project(b: ProjectIn, u=U):
    tid = u["tenant_id"]
    ten = engine.tenant(tid) or {"plan": plans.DEFAULT_PLAN}
    lim = plans.limits(ten.get("plan"))
    active = db.row("SELECT COUNT(*) c FROM projects WHERE tenant_id=? AND status NOT IN ('completed','error','awaiting_payment')", (tid,))["c"]
    if active >= lim["max_active_projects"]:
        raise HTTPException(400, f"Your {lim['name']} plan allows {lim['max_active_projects']} unfinished project(s). "
                                 "Finish or approve one first, or upgrade your plan.")
    b.client, b.brief = engine.clean(b.client), engine.clean(b.brief)
    if not b.client:
        raise HTTPException(400, "Enter a client name.")
    if len(b.brief) < 10:
        raise HTTPException(400, "Describe the project in at least one sentence.")
    cap = b.token_cap or lim["default_token_cap"]
    if cap > lim["max_token_cap"]:
        raise HTTPException(400, f"Your {lim['name']} plan allows at most {lim['max_token_cap']:,} tokens per project. "
                                 "Upgrade your plan to raise it.")
    ap = db.get_setting("autopilot", {}, tid).get("enabled")
    services = None
    if b.services is not None:
        services = [k for k in ag.SERVICES if k in set(b.services)]
    pid = db.run("INSERT INTO projects(tenant_id,client,brief,lead_type,lead_area,services,status,token_cap,cost_cap,created_at,updated_at,price_inr) "
                 "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                 (tid, b.client.strip(), b.brief.strip(), b.lead_type.strip(), b.lead_area.strip(),
                  json.dumps(services) if services is not None else None, "queued",
                  cap, C.DEFAULT_COST_CAP, db.now(), db.now(), C.PROJECT_PRICE_INR))
    engine.action(tid, pid, None, "ceo", "project_created", b.client)
    if not ap:
        engine.start_project(pid, tid)
    else:
        engine.msg(tid, pid, "ceo", "orchestrator", f"New client queued for autopilot: {b.client}")
    return {"id": pid, "queued_for_autopilot": bool(ap)}


@app.get("/api/projects/{pid}")
def project_detail(pid: int, u=U):
    tid = u["tenant_id"]
    p = engine.project(pid, tid)
    if not p:
        raise HTTPException(404, "Project not found.")
    ts = db.rows("SELECT id,idx,agent,title,status,attempts,rejections,checks FROM tasks WHERE project_id=? AND tenant_id=? ORDER BY idx", (pid, tid))
    for t in ts:
        t["agent_name"] = ag.AGENTS[t["agent"]]["name"]
        t["check_summary"] = (db.jload(t.pop("checks"), {}) or {}).get("summary")
    calls = db.row("SELECT COUNT(*) c, COALESCE(SUM(tokens),0) t FROM actions WHERE project_id=? AND tenant_id=? AND action LIKE 'llm:%'", (pid, tid))
    sent = db.row("SELECT COUNT(*) c FROM emails WHERE project_id=? AND tenant_id=? AND status='sent'", (pid, tid))["c"]
    return dict(p, briefs=db.jload(p["briefs"], {}), tasks=ts,
                emails=db.rows("SELECT id,lead,to_addr,subject,status FROM emails WHERE project_id=? AND tenant_id=?", (pid, tid)),
                stats={"llm_calls": calls["c"], "llm_tokens": calls["t"], "emails_sent": sent})


@app.get("/api/tasks/{tid}")
def task_detail(tid: int, u=U):
    t = db.row("SELECT t.* FROM tasks t JOIN projects p ON p.id=t.project_id WHERE t.id=? AND p.tenant_id=?", (tid, u["tenant_id"]))
    if not t:
        raise HTTPException(404, "Task not found.")
    return dict(t, checks=db.jload(t["checks"]), review=db.jload(t["review"]), files=list((db.jload(t["files"], {}) or {}).keys()))


def _wrap(fn, *a):
    try:
        return fn(*a)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/tasks/{tid}/approve")
def approve(tid: int, u=U):
    _wrap(engine.approve, tid, u["tenant_id"])
    return {"ok": True}


@app.post("/api/tasks/{tid}/reject")
def reject(tid: int, b: RejectIn, u=U):
    fb = engine.clean(b.feedback)
    if len(fb) < 3:
        raise HTTPException(400, "Say what should change so the agent can redo it.")
    _wrap(engine.reject, tid, fb, u["tenant_id"])
    return {"ok": True}


@app.post("/api/projects/{pid}/cap")
def cap(pid: int, b: CapIn, u=U):
    tid = u["tenant_id"]
    p = engine.project(pid, tid)
    if not p:
        raise HTTPException(404, "Project not found.")
    ten = engine.tenant(tid) or {"plan": plans.DEFAULT_PLAN}
    lim = plans.limits(ten.get("plan"))
    if b.token_cap and b.token_cap > lim["max_token_cap"]:
        raise HTTPException(400, f"Your {lim['name']} plan allows at most {lim['max_token_cap']:,} tokens per project. "
                                 "Upgrade your plan to raise it.")
    engine.resume(pid, tid, b.token_cap, b.cost_cap)
    return {"ok": True}


@app.get("/api/projects/{pid}/download")
def download(pid: int, u=U):
    p = engine.project(pid, u["tenant_id"])
    if not p:
        raise HTTPException(404, "Project not found.")
    if p.get("payment_status") != "paid":
        raise HTTPException(402, f"Payment of ₹{engine.payment_amount(p):,} has not been received yet.")
    data, name = engine.build_zip(pid, u["tenant_id"])
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}-website.zip"'})


@app.post("/api/projects/{pid}/brief")
def update_brief(pid: int, b: BriefIn, u=U):
    tid = u["tenant_id"]
    p = engine.project(pid, tid)
    if not p:
        raise HTTPException(404, "Project not found.")
    if p["status"] in ("planning", "active"):
        raise HTTPException(400, "Wait for this project to pause or finish before editing the brief.")
    brief = engine.clean(b.brief)
    if len(brief) < 10:
        raise HTTPException(400, "Describe the project in at least one sentence.")
    db.run("UPDATE projects SET brief=?, updated_at=? WHERE id=? AND tenant_id=?", (brief, db.now(), pid, tid))
    engine.action(tid, pid, None, "ceo", "brief_edited", brief[:300])
    return {"ok": True}


@app.post("/api/projects/{pid}/delete")
def delete_project(pid: int, u=U):
    tid = u["tenant_id"]
    p = engine.project(pid, tid)
    if not p:
        raise HTTPException(404, "Project not found.")
    if p["status"] in ("planning", "active"):
        raise HTTPException(400, "Finish, pause or wait for this project before deleting it.")
    engine.delete_project(pid, tid)
    return {"ok": True}


@app.get("/api/backup")
def backup(u=U):
    tid = u["tenant_id"]
    ten = engine.tenant(tid) or {"name": "workspace"}
    data, name = engine.build_backup(tid, ten.get("name") or "workspace")
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}.zip"'})


@app.get("/api/leads")
def list_leads(u=U):
    return db.rows("SELECT * FROM leads WHERE tenant_id=? ORDER BY id DESC LIMIT 100", (u["tenant_id"],))


@app.post("/api/leads/search")
def search_leads(b: LeadSearchIn, u=U):
    tid = u["tenant_id"]
    kind, area = engine.clean(b.kind)[:60], engine.clean(b.area)[:80]
    if len(kind) < 2 or len(area) < 2:
        raise HTTPException(400, "Enter a kind of business and a city or area.")
    found = leadsmod.find(kind, area)
    ids = []
    for l in found:
        row = db.row("SELECT id FROM leads WHERE tenant_id=? AND lower(name)=lower(?) AND lead_type=? AND lead_area=?", (tid, l["name"], kind, area))
        if row:
            db.run("UPDATE leads SET address=?, website=?, email=?, phone=?, source_url=? WHERE id=? AND tenant_id=?",
                   (l["address"], l["website"], l["email"], l["phone"], l.get("source_url", ""), row["id"], tid))
            ids.append(row["id"])
        else:
            ids.append(db.run("INSERT INTO leads(tenant_id,name,address,website,email,phone,source_url,lead_type,lead_area,created_at) "
                              "VALUES(?,?,?,?,?,?,?,?,?,?)",
                              (tid, l["name"], l["address"], l["website"], l["email"], l["phone"], l.get("source_url", ""), kind, area, db.now())))
    engine.action(tid, None, None, "sales_exec", "lead_search", f"{len(found)} public listing(s) for '{kind}' in '{area}'")
    detail = f"{len(found)} lead(s) found." if found else "No public listings found. Try a simpler business type or a bigger area."
    return {"ok": True, "found": len(found), "ids": ids, "detail": detail}


@app.post("/api/leads/{lid}/draft")
def draft_for_lead(lid: int, u=U):
    tid = u["tenant_id"]
    l = db.row("SELECT * FROM leads WHERE id=? AND tenant_id=?", (lid, tid))
    if not l:
        raise HTTPException(404, "Lead not found.")
    ten = engine.tenant(tid) or {"plan": plans.DEFAULT_PLAN}
    lim = plans.limits(ten.get("plan"))
    made_today = db.row("SELECT COUNT(*) c FROM emails WHERE tenant_id=? AND substr(created_at,1,10)=? AND status!='discarded'",
                        (tid, db.now()[:10]))["c"]
    if made_today >= lim["daily_emails"]:
        raise HTTPException(429, f"Your {lim['name']} plan allows {lim['daily_emails']} emails a day. Try again tomorrow or upgrade.")
    user = ("Write ONE outreach email draft and ONE WhatsApp message for this public business lead. Reply with JSON only, no markdown: "
            '{"subject":"...","body":"...","whatsapp_msg":"..."}. 120 words max for email, 80 words max for WhatsApp. Honest, short, with an opt-out line.\n\n'
            f"LEAD NAME: {l['name']}\nADDRESS: {l['address']}\nWEBSITE: {l['website'] or 'none'}\n"
            f"PHONE: {l['phone'] or 'none'}\nEMAIL: {l['email'] or 'none'}")
    ctx = {"client": l["name"], "leads": [l], "approved": []}
    subject = body = ""
    try:
        text, tokens, live = llm.chat(ag.AGENTS["sales_exec"]["prompt"], user, "sales_exec", "lead_draft", ctx)
        engine.action(tid, None, None, "sales_exec", "llm:lead_draft", "live model" if live else "placeholder", tokens)
        d = engine.parse_json(text)
        if isinstance(d, dict):
            subject = re.sub(r"[\r\n]+", " ", engine.clean(str(d.get("subject", ""))))[:200]
            body = engine.clean(str(d.get("body", "")))[:4000]
            whatsapp_msg = engine.clean(str(d.get("whatsapp_msg", "")))[:2000]
    except Exception as e:
        engine.action(tid, None, None, "sales_exec", "llm_error", str(e)[:300])
    if not subject:
        subject = f"A website for {l['name']}"
    if not body:
        body = (f"Hello {l['name']},\n\nCrewline builds modern websites for local businesses. "
                "Would a short call this week be useful? Reply STOP to opt out.")
    if not whatsapp_msg:
        whatsapp_msg = (f"Hi {l['name']}, Crewline builds modern websites for local businesses. "
                        "Would a short call be useful? Reply STOP to opt out.")
    to = l["email"] if EMAIL_RE.match(l["email"] or "") else ""
    eid = db.run("INSERT INTO emails(tenant_id,project_id,task_id,lead,to_addr,subject,body,phone,website,call_script,whatsapp_msg,status,created_at) "
                 "VALUES(?,NULL,NULL,?,?,?,?,?,?,?,'','draft',?)",
                 (tid, l["name"], to, subject, body, l["phone"] or "", l["website"] or "", whatsapp_msg, db.now()))
    engine.action(tid, None, None, "sales_exec", "lead_draft", f"{l['name']}: {subject[:100]}")
    return {"ok": True, "id": eid, "subject": subject}


@app.post("/api/emails/{eid}/to")
def set_email_to(eid: int, b: EmailToIn, u=U):
    tid = u["tenant_id"]
    to = engine.clean(b.to_addr).strip().lower()
    if not EMAIL_RE.match(to):
        raise HTTPException(400, "Enter a valid email address.")
    e = db.row("SELECT id,status FROM emails WHERE id=? AND tenant_id=?", (eid, tid))
    if not e:
        raise HTTPException(404, "Email not found.")
    if e["status"] != "draft":
        raise HTTPException(400, "This email is not a draft.")
    db.run("UPDATE emails SET to_addr=? WHERE id=? AND tenant_id=?", (to, eid, tid))
    engine.action(tid, None, None, "ceo", "email_recipient_set", to)
    return {"ok": True, "to_addr": to}


@app.post("/api/projects/{pid}/payment/link")
def payment_link(pid: int, u=U):
    tid = u["tenant_id"]
    p = engine.project(pid, tid)
    if not p:
        raise HTTPException(404, "Project not found.")
    if p.get("payment_status") == "paid":
        return {"ok": True, "paid": True, "payment_link": p.get("payment_link")}
    link = _wrap(engine.ensure_payment_link, pid, tid, True)
    return {"ok": True, "payment_link": link}


@app.get("/api/projects/{pid}/payment/qr.svg")
def payment_qr_svg(pid: int, u=U):
    """Paytm/UPI QR code for this project's one payment. Scannable by Paytm and other UPI apps."""
    if not C.UPI_ID:
        raise HTTPException(404, "UPI_ID is not set.")
    p = engine.project(pid, u["tenant_id"])
    if not p:
        raise HTTPException(404, "Project not found.")
    amount = engine.payment_amount(p)
    params = {"pa": C.UPI_ID, "pn": C.UPI_NAME, "am": f"{amount:.2f}", "cu": "INR",
              "tn": f"Project {pid} payment"}
    uri = "upi://pay?" + urlencode(params, quote_via=quote)
    import qrcode
    import qrcode.image.svg
    img = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)
    return Response(buf.getvalue(), media_type="image/svg+xml",
                    headers={"Cache-Control": "no-store"})


@app.post("/api/projects/{pid}/payment/mark-paid")
def payment_mark_paid(pid: int, u=U):
    _wrap(engine.mark_paid, pid, u["tenant_id"], None, "manual")
    return {"ok": True}


@app.post("/api/payments/webhook")
async def razorpay_webhook(request: Request):
    body = await request.body()
    if not C.RAZORPAY_WEBHOOK_SECRET:
        raise HTTPException(503, "Webhook secret is not set.")
    if not payments.verify_webhook(body, request.headers.get("x-razorpay-signature", "")):
        raise HTTPException(400, "Bad webhook signature.")
    try:
        data = json.loads(body)
    except ValueError:
        raise HTTPException(400, "Bad JSON.")
    if data.get("event") in ("payment_link.paid", "order.paid", "qr_code.credited"):
        payload = data.get("payload") or {}
        link = ((payload.get("payment_link") or {}).get("entity") or {})
        qr = ((payload.get("qr_code") or {}).get("entity") or {})
        pay = ((payload.get("payment") or {}).get("entity") or {})
        notes = qr.get("notes") or link.get("notes") or pay.get("notes") or {}
        try:
            pid, tid = int(notes.get("project_id") or 0), int(notes.get("tenant_id") or 0)
        except (TypeError, ValueError):
            pid = tid = 0
        if pid and tid:
            try:
                engine.mark_paid(pid, tid, pay.get("id") or link.get("id") or qr.get("id") or "", "razorpay")
            except ValueError:
                pass
    return {"ok": True}


@app.get("/api/emails/{eid}")
def email_detail(eid: int, u=U):
    e = db.row("SELECT id,project_id,task_id,lead,to_addr,subject,body,phone,website,call_script,whatsapp_msg,status,created_at,sent_at "
               "FROM emails WHERE id=? AND tenant_id=?", (eid, u["tenant_id"]))
    if not e:
        raise HTTPException(404, "Email not found.")
    return e


@app.get("/api/replies")
def replies(u=U):
    return db.rows("SELECT r.*, (SELECT e.lead FROM emails e WHERE e.tenant_id=r.tenant_id "
                   "AND lower(e.to_addr)=lower(r.from_addr) ORDER BY e.id DESC LIMIT 1) AS lead_name "
                   "FROM replies r WHERE r.tenant_id=? ORDER BY r.id DESC LIMIT 50", (u["tenant_id"],))


@app.post("/api/replies/check")
def check_replies(u=U):
    tid = u["tenant_id"]
    r = inbox.check(tid)
    engine.action(tid, None, None, "ceo", "replies_checked", r.get("detail", ""))
    return r


@app.get("/api/tasks/{tid}/screenshot")
def task_screenshot(tid: int, u=U):
    t = db.row("SELECT t.* FROM tasks t JOIN projects p ON p.id=t.project_id WHERE t.id=? AND p.tenant_id=?", (tid, u["tenant_id"]))
    if not t:
        raise HTTPException(404, "Task not found.")
    png = preview.screenshot(db.jload(t["files"], {}) or {})
    if png is None:
        raise HTTPException(404, "No website preview is available for this task.")
    return Response(png, media_type="image/png")


@app.post("/api/emails/{eid}/send")
def send_email(eid: int, u=U):
    tid = u["tenant_id"]
    e = db.row("SELECT * FROM emails WHERE id=? AND tenant_id=?", (eid, tid))
    if not e or e["status"] != "draft":
        raise HTTPException(400, "This email is not a draft.")
    if not e["to_addr"] or not EMAIL_RE.match(e["to_addr"]):
        raise HTTPException(400, "This lead has no valid public email address. Use the website contact form or the call script instead.")
    ten = engine.tenant(tid) or {"plan": plans.DEFAULT_PLAN}
    lim = plans.limits(ten.get("plan"))
    sent_today = db.row("SELECT COUNT(*) c FROM emails WHERE tenant_id=? AND status='sent' AND substr(sent_at,1,10)=?",
                        (tid, db.now()[:10]))["c"]
    if sent_today >= lim["daily_emails"]:
        raise HTTPException(429, f"Your {lim['name']} plan allows {lim['daily_emails']} emails a day. Try again tomorrow or upgrade.")
    # Claim the draft atomically so two concurrent requests can never send the same email twice.
    if not db.execute("UPDATE emails SET status='sending' WHERE id=? AND tenant_id=? AND status='draft'", (eid, tid)):
        raise HTTPException(400, "This email is not a draft.")
    try:
        ok, detail = mailer.send(e["to_addr"], e["subject"], e["body"])
    except Exception as ex:
        db.execute("UPDATE emails SET status='draft' WHERE id=? AND tenant_id=? AND status='sending'", (eid, tid))
        raise HTTPException(502, f"Could not send the email: {type(ex).__name__}")
    db.run("UPDATE emails SET status=?, error=?, sent_at=? WHERE id=? AND tenant_id=?",
           ("sent" if ok else "draft", None if ok else detail, db.now() if ok else None, eid, tid))
    engine.action(tid, e["project_id"], e["task_id"], "ceo", "email_approved_send" if ok else "email_send_failed",
                  f"{e['to_addr']}: {detail}")
    if not ok:
        raise HTTPException(502, detail)
    new_project = None
    if db.get_setting("autopilot", {}, tid).get("enabled"):
        pr = engine.project(e["project_id"], tid) or {}
        new_project = engine.project_from_lead(tid, e["lead"], pr.get("lead_type") or "", pr.get("lead_area") or "")
    return {"ok": True, "detail": detail, "new_project": new_project}


@app.post("/api/emails/{eid}/discard")
def discard_email(eid: int, u=U):
    db.run("UPDATE emails SET status='discarded' WHERE id=? AND tenant_id=? AND status='draft'", (eid, u["tenant_id"]))
    return {"ok": True}


@app.post("/api/settings")
def settings(b: SettingsIn, u=U):
    tid = u["tenant_id"]
    db.set_setting("autopilot", {"enabled": b.enabled, "daily_limit": b.daily_limit}, tid)
    engine.action(tid, None, None, "ceo", "autopilot", f"enabled={b.enabled} daily_limit={b.daily_limit}")
    return {"ok": True}


@app.post("/api/chatbot")
def chatbot_chat(b: ChatIn, u=U):
    msg = engine.clean(b.message).strip()
    if not msg:
        raise HTTPException(400, "Type a message first.")
    return chatbot.reply(u["tenant_id"], msg, b.lang)


@app.get("/api/log")
def action_log(u=U, project_id: Optional[int] = None):
    tid = u["tenant_id"]
    if project_id:
        return db.rows("SELECT * FROM actions WHERE tenant_id=? AND project_id=? ORDER BY id DESC LIMIT 300", (tid, project_id))
    return db.rows("SELECT * FROM actions WHERE tenant_id=? ORDER BY id DESC LIMIT 300", (tid,))


CSP = ("default-src 'self'; script-src 'self' https://cdnjs.cloudflare.com; style-src 'self' https://fonts.googleapis.com; "
       "style-src-attr 'unsafe-inline'; font-src https://fonts.gstatic.com; img-src 'self' data: blob:; connect-src 'self'; "
       "manifest-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
_hits = defaultdict(deque)


@app.middleware("http")
async def guard(request: Request, call_next):
    p = request.url.path
    if p.startswith("/api/"):
        ip = auth.client_ip(request)
        now = time.time()
        if len(_hits) > 2000:  # forget IPs that have been quiet for a minute
            for k in list(_hits):
                q = _hits[k]
                while q and now - q[0] > 60:
                    q.popleft()
                if not q:
                    _hits.pop(k, None)
        q = _hits[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= C.RATE_LIMIT_PER_MIN:
            return JSONResponse({"detail": "Too many requests. Slow down."}, 429, headers={"Retry-After": "30"})
        q.append(now)
        try:
            too_big = int(request.headers.get("content-length") or 0) > 200_000
        except ValueError:
            too_big = False
        if too_big:
            return JSONResponse({"detail": "Request too large."}, 413)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            host = request.headers.get("x-forwarded-host") or request.headers.get("host")
            if origin and urlparse(origin).netloc != host:
                return JSONResponse({"detail": "Cross-site request blocked."}, 403)
    r = await call_next(request)
    if p.startswith("/api/"):
        r.headers["Cache-Control"] = "no-store"
    elif p.endswith(("sw.js", ".html", ".webmanifest")) or p == "/":
        r.headers["Cache-Control"] = "no-cache"
    r.headers["Content-Security-Policy"] = CSP
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Permissions-Policy"] = "camera=(), microphone=(self), geolocation=(), payment=()"
    r.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
        r.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return r


app.mount("/", StaticFiles(directory=str(C.STATIC_DIR), html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
