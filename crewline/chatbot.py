"""Crew, the in-app assistant. Answers workspace questions in English or Hindi.
Uses the configured LLM when it is live. Otherwise it answers from workspace data with simple rules.
It only reads data. It cannot approve, send or change anything."""
import re

from . import agents as ag, config as C, db, engine, llm, plans

MAX_MESSAGE = 1200

STATUS_EN = {"queued": "queued", "planning": "planning", "active": "in progress", "completed": "delivered",
             "paused_cap": "paused at token cap", "error": "error"}
STATUS_HI = {"queued": "कतार में", "planning": "योजना बन रही है", "active": "चल रहा है", "completed": "पूरा हुआ",
             "paused_cap": "टोकन सीमा पर रुका", "error": "त्रुटि"}


def snapshot(tenant_id):
    ten = engine.tenant(tenant_id) or {"name": "My company", "plan": plans.DEFAULT_PLAN}
    lim = plans.limits(ten.get("plan"))
    projects = db.rows("SELECT id,client,status,tokens_used,token_cap FROM projects WHERE tenant_id=? ORDER BY id DESC LIMIT 10",
                       (tenant_id,))
    for p in projects:
        c = db.row("SELECT COUNT(*) total, SUM(CASE WHEN status='approved' THEN 1 ELSE 0 END) done FROM tasks "
                   "WHERE project_id=? AND tenant_id=?", (p["id"], tenant_id))
        p["total"] = c["total"] or 0
        p["done"] = c["done"] or 0
        cur = db.row("SELECT title FROM tasks WHERE project_id=? AND tenant_id=? AND status IN "
                     "('working','reviewing','awaiting','pending','error') ORDER BY idx LIMIT 1", (p["id"], tenant_id))
        p["current"] = cur["title"] if cur else None
    approvals = db.rows("SELECT t.title,t.status,p.client FROM tasks t JOIN projects p ON p.id=t.project_id "
                        "WHERE p.tenant_id=? AND t.status IN ('awaiting','error') ORDER BY t.finished_at", (tenant_id,))
    drafts = db.row("SELECT COUNT(*) c FROM emails WHERE tenant_id=? AND status='draft'", (tenant_id,))["c"]
    sent_today = db.row("SELECT COUNT(*) c FROM emails WHERE tenant_id=? AND status='sent' AND substr(sent_at,1,10)=?",
                        (tenant_id, db.now()[:10]))["c"]
    leads = db.row("SELECT COUNT(*) c FROM leads WHERE tenant_id=?", (tenant_id,))["c"]
    ap = db.get_setting("autopilot", {"enabled": False, "daily_limit": C.AUTOPILOT_DAILY_LIMIT}, tenant_id)
    active = db.row("SELECT COUNT(*) c FROM projects WHERE tenant_id=? AND status NOT IN ('completed','error')",
                    (tenant_id,))["c"]
    return {"workspace": ten.get("name") or "", "plan_key": lim["key"], "plan_name": lim["name"], "limits": lim,
            "projects": projects, "approvals": approvals, "drafts": drafts, "sent_today": sent_today,
            "leads": leads, "autopilot": ap, "started_today": engine.started_today(tenant_id),
            "llm_live": llm.is_live(), "model": C.LLM_MODEL if llm.is_live() else None,
            "active": active}


def _context_text(snap):
    lines = [
        f"Workspace: {snap['workspace']}",
        f"Plan: {snap['plan_name']} ({snap['plan_key']})",
        f"Plan limits: active projects {snap['limits']['max_active_projects']}, default tokens per project "
        f"{snap['limits']['default_token_cap']}, max tokens per project {snap['limits']['max_token_cap']}, "
        f"emails per day {snap['limits']['daily_emails']}",
        f"Model mode: {'live (' + str(snap['model']) + ')' if snap['llm_live'] else 'placeholder (no LLM_API_KEY)'}",
        f"Autopilot: {'on' if snap['autopilot'].get('enabled') else 'off'}, started today "
        f"{snap['started_today']} of {snap['autopilot'].get('daily_limit')}",
        f"Leads saved: {snap['leads']}, outreach drafts waiting: {snap['drafts']}, emails sent today: {snap['sent_today']}",
        f"Approvals waiting: {len(snap['approvals'])}",
    ]
    for a in snap["approvals"][:8]:
        lines.append(f"  - {a['title']} for {a['client']} ({a['status']})")
    lines.append(f"Latest projects: {len(snap['projects'])}")
    for p in snap["projects"]:
        step = f", current: {p['current']}" if p["current"] else ""
        lines.append(f"  - {p['client']}: {p['status']}, {p['done']}/{p['total']} approved, "
                     f"{p['tokens_used']}/{p['token_cap']} tokens{step}")
    return "\n".join(lines)


def _local_reply(snap, msg, lang):
    hi = lang == "hi"
    m = (msg or "").lower()

    def has(*words):
        for w in words:
            w = w.strip()
            if not w:
                continue
            if re.search(r"[\u0900-\u097f]", w):
                if w in m:
                    return True
            elif re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?:s|es|ing|ed)?(?![a-z0-9])", m):
                return True
        return False

    projects = snap["projects"]
    approvals = snap["approvals"]
    lim = snap["limits"]
    st = STATUS_HI if hi else STATUS_EN

    if has("hello", "hi ", "hi!", "hey", "namaste", "नमस्ते", "हैलो", "हाय") or m.strip() in ("hi", "hello", "hey"):
        if hi:
            return (f"नमस्ते! मैं Crew हूँ, आपका सहायक। वर्कस्पेस: {snap['workspace'] or 'आपका वर्कस्पेस'}. "
                    "आप मुझसे प्रोजेक्ट, मंजूरी, लीड, ईमेल या प्लान के बारे में पूछ सकते हैं।")
        return (f"Hello! I am Crew, your assistant. Workspace: {snap['workspace'] or 'your workspace'}. "
                "Ask me about projects, approvals, leads, emails or your plan.")

    if has("thank", "thanks", "धन्यवाद", "शुक्रिया"):
        return "आपका स्वागत है!" if hi else "You are welcome!"

    if has("help", "what can you do", "commands", "madad", "मदद", "क्या कर"):
        if hi:
            return ("मैं इन सवालों के जवाब दे सकता हूँ:\n"
                    "• \"प्रोजेक्ट कैसे चल रहे हैं?\"\n• \"कौन सी मंजूरी बाकी है?\"\n"
                    "• \"मेरे प्लान और टोकन कितने हैं?\"\n• \"लीड कितने हैं?\"\n"
                    "• \"ईमेल ड्राफ्ट कितने हैं?\"\n"
                    "मैं सिर्फ जानकारी देता हूँ। मंजूरी, ईमेल भेजना या बदलाव आप खुद डैशबोर्ड में करें।")
        return ("I can answer questions like:\n"
                "• \"How are my projects doing?\"\n• \"What is waiting for approval?\"\n"
                "• \"What is my plan and token usage?\"\n• \"How many leads do I have?\"\n"
                "• \"How many email drafts are waiting?\"\n"
                "I only give information. Approve, send or change things yourself in the dashboard.")

    if has("project", "प्रोजेक्ट", "progress", "status", "काम", "कैसे चल"):
        if not projects:
            return ("अभी कोई प्रोजेक्ट नहीं है। Projects टैब में नया प्रोजेक्ट शुरू करें।" if hi else
                    "There are no projects yet. Start one in the Projects tab.")
        head = f"आपके {len(projects)} प्रोजेक्ट:" if hi else f"Your {len(projects)} project(s):"
        rows = []
        for p in projects[:5]:
            name = p["client"]
            state = st.get(p["status"], p["status"])
            if hi:
                extra = f", अभी: {p['current']}" if p["current"] else ""
                rows.append(f"• {name}: {state}, {p['done']}/{p['total']} स्वीकृत{extra}")
            else:
                extra = f", now: {p['current']}" if p["current"] else ""
                rows.append(f"• {name}: {state}, {p['done']}/{p['total']} approved{extra}")
        return head + "\n" + "\n".join(rows)

    if has("approval", "approve", "pending", "waiting", "queue", "review", "मंजूरी", "स्वीकृति", "अप्रूवल", "बाकी"):
        if not approvals:
            return ("अभी कुछ भी मंजूरी के लिए नहीं रुका है।" if hi else
                    "Nothing is waiting for approval right now.")
        head = (f"{len(approvals)} काम आपकी मंजूरी के लिए रुके हैं:" if hi else
                f"{len(approvals)} item(s) are waiting for your approval:")
        rows = [f"• {a['title']} ({a['client']})" for a in approvals[:5]]
        return head + "\n" + "\n".join(rows)

    if has("lead", "prospect", "लीड", "ग्राहक"):
        if hi:
            return (f"आपके पास {snap['leads']} लीड सेव हैं। नई लीड Leads टैब में खोजें। "
                    "कोई भी संदेश अपने आप नहीं भेजा जाता।")
        return (f"You have {snap['leads']} saved lead(s). Find new leads in the Leads tab. "
                "Nothing is sent automatically.")

    if has("email", "mail", "draft", "ईमेल", "मेल", "ड्राफ्ट"):
        if hi:
            return (f"{snap['drafts']} ईमेल ड्राफ्ट आपकी मंजूरी के लिए रुके हैं। आज {snap['sent_today']} ईमेल भेजे गए। "
                    f"{snap['plan_name']} प्लान में रोज़ {lim['daily_emails']} ईमेल भेज सकते हैं।")
        return (f"{snap['drafts']} email draft(s) are waiting for your approval. {snap['sent_today']} sent today. "
                f"Your {snap['plan_name']} plan allows {lim['daily_emails']} emails a day.")

    if has("plan", "price", "usage", "token", "upgrade", "limit", "प्लान", "टोकन", "योजना", "सीमा", "कीमत"):
        active = snap["active"]
        used = sum(p["tokens_used"] for p in projects)
        if hi:
            return (f"आपका प्लान: {snap['plan_name']}. सक्रिय प्रोजेक्ट: {active} / {lim['max_active_projects']}. "
                    f"टोकन: हर प्रोजेक्ट में डिफ़ॉल्ट {lim['default_token_cap']:,}, अधिकतम {lim['max_token_cap']:,}. "
                    f"इस वर्कस्पेस में अब तक {used:,} टोकन इस्तेमाल हुए। "
                    "प्लान बदलने के लिए Plan and usage खोलें।")
        return (f"Your plan: {snap['plan_name']}. Active projects: {active} / {lim['max_active_projects']}. "
                f"Tokens per project: default {lim['default_token_cap']:,}, max {lim['max_token_cap']:,}. "
                f"Used in this workspace so far: {used:,}. "
                "Open Plan and usage to request a plan change.")

    if has("autopilot", "auto", "ऑटोपायलट"):
        on = bool(snap["autopilot"].get("enabled"))
        if hi:
            return (f"ऑटोपायलट {'चालू' if on else 'बंद'} है। आज {snap['started_today']} में से "
                    f"{snap['autopilot'].get('daily_limit')} काम शुरू हुए।")
        return (f"Autopilot is {'on' if on else 'off'}. Started today: {snap['started_today']} "
                f"of {snap['autopilot'].get('daily_limit')}.")

    if has("team", "agent", "employee", "crew", "टीम", "एजेंट", "कर्मचारी"):
        n = len(ag.roster())
        if hi:
            return f"आपकी कंपनी में {n} AI कर्मचारी हैं। वे मिलकर काम करते हैं और हर काम आपकी मंजूरी का इंतज़ार करता है।"
        return (f"Your company has {n} AI employees. They work as a team, and every deliverable waits for "
                "your approval.")

    if not snap["llm_live"]:
        if hi:
            return ("मुझे इसका सीधा जवाब नहीं आता। \"मदद\" लिखें और देखें कि मैं क्या बता सकता हूँ। "
                    "बेहतर बातचीत के लिए LLM_API_KEY सेट करें।")
        return ("I do not have a direct answer for that. Type \"help\" to see what I can tell you. "
                "Set LLM_API_KEY for free-form conversation.")
    return None


def reply(tenant_id, message, lang="en"):
    """Return {"reply": str, "live": bool}. `live` is true when an LLM wrote the reply."""
    lang = "hi" if str(lang or "").lower().startswith("hi") else "en"
    message = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", message or "").strip()[:MAX_MESSAGE]
    snap = snapshot(tenant_id)
    local = _local_reply(snap, message, lang)
    if snap["llm_live"]:
        try:
            if lang == "hi":
                rule = ("हमेशा आसान हिंदी (देवनागरी) में छोटे वाक्यों में जवाब दो। ज़्यादा से ज़्यादा 120 शब्द। "
                        "नीचे दिए वर्कस्पेस डेटा का ही उपयोग करो। अगर जानकारी नहीं है तो साफ कहो। "
                        "तुम सिर्फ जानकारी देते हो; तुम कुछ भी मंजूर, भेज या बदल नहीं सकते। मार्कडाउन न लगाओ।")
            else:
                rule = ("Always reply in simple English with short sentences. Maximum 120 words. "
                        "Use only the workspace data below. If the data does not answer it, say so clearly. "
                        "You only give information; you cannot approve, send or change anything. No markdown.")
            text, _tokens, live = llm.chat(rule + "\n\nWORKSPACE DATA:\n" + _context_text(snap), message,
                                           "orchestrator", "assistant", {"client": "workspace"})
            if text:
                return {"reply": text.strip()[:4000], "live": bool(live)}
        except Exception:
            pass
    if local is None:
        local = _local_reply(snap, "help", lang)
    return {"reply": local, "live": False}
