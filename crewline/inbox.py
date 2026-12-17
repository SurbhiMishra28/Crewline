"""Read replies from leads in the owner's IMAP inbox (Gmail by default). Scoped to one workspace."""
import email
import email.utils
import imaplib

from . import config as C, db


def configured():
    return bool(C.IMAP_HOST and C.IMAP_USER and C.IMAP_PASS)


def _decode(v):
    return str(v or "")


def _text(msg):
    try:
        if hasattr(msg, "get_body"):
            part = msg.get_body(preferencelist=("plain",))
            if part is not None:
                body = part.get_content()
                if isinstance(body, bytes):
                    body = body.decode(part.get_content_charset() or "utf-8", "replace")
                return body[:4000]
    except Exception:
        pass
    try:
        parts = msg.walk() if msg.is_multipart() else [msg]
        for p in parts:
            if p.get_content_type() == "text/plain":
                payload = p.get_payload(decode=True) or b""
                return payload.decode(p.get_content_charset() or "utf-8", "replace")[:4000]
    except Exception:
        pass
    return ""


def check(tenant_id, limit=40):
    """Fetch recent messages, keep only replies from addresses this workspace emailed. Returns a result dict."""
    if not configured():
        return {"ok": False, "new": 0, "detail": "IMAP is not set up. Set IMAP_USER / IMAP_PASS (or SMTP_USER / SMTP_PASS)."}
    sent = {r["to_addr"].lower() for r in db.rows(
        "SELECT DISTINCT to_addr FROM emails WHERE tenant_id=? AND status='sent' AND to_addr IS NOT NULL AND to_addr!=''", (tenant_id,))}
    if not sent:
        return {"ok": True, "new": 0, "detail": "No sent emails yet, so there are no replies to look for."}
    count, skipped = 0, 0
    try:
        with imaplib.IMAP4_SSL(C.IMAP_HOST, C.IMAP_PORT, timeout=25) as m:
            m.login(C.IMAP_USER, C.IMAP_PASS)
            m.select("INBOX", readonly=True)
            ok, data = m.search(None, "ALL")
            ids = (data[0] or b"").split()[-limit:] if ok == "OK" else []
            for num in reversed(ids):
                ok, raw = m.fetch(num, "(RFC822)")
                if ok != "OK" or not raw:
                    continue
                blob = next((p[1] for p in raw if isinstance(p, tuple) and len(p) > 1 and isinstance(p[1], (bytes, bytearray))), None)
                if not blob:
                    continue
                msg = email.message_from_bytes(blob)
                from_addr = email.utils.parseaddr(_decode(msg.get("From", "")))[1].lower()
                if from_addr not in sent:
                    continue
                msg_id = (msg.get("Message-ID") or f"{from_addr}-{msg.get('Date', '')}").strip()[:250]
                if db.row("SELECT id FROM replies WHERE msg_id=? AND tenant_id=?", (msg_id, tenant_id)):
                    skipped += 1
                    continue
                subj = _decode(msg.get("Subject", ""))[:200]
                body = _text(msg)
                received = db.now()
                try:
                    dt = email.utils.parsedate_to_datetime(msg.get("Date", ""))
                    if dt:
                        received = dt.astimezone(__import__("datetime").timezone.utc).isoformat(timespec="seconds")
                except Exception:
                    pass
                db.insert_ignore("INSERT INTO replies(tenant_id,msg_id,from_addr,subject,body,received_at) VALUES(?,?,?,?,?,?)",
                                 (tenant_id, msg_id, from_addr, subj, body, received))
                count += 1
    except Exception as e:
        return {"ok": False, "new": count, "detail": f"IMAP error: {type(e).__name__}: {str(e)[:200]}"}
    return {"ok": True, "new": count, "detail": f"{count} new repl{'y' if count == 1 else 'ies'} found."}
