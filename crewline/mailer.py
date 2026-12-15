import smtplib
from email.message import EmailMessage

import httpx

from . import config as C


def smtp_configured():
    return bool(C.SMTP_HOST and C.SMTP_USER and C.SMTP_PASS)


def _send_smtp(to, subject, body):
    msg = EmailMessage()
    msg["From"] = C.SMTP_FROM or C.SMTP_USER
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        if C.SMTP_PORT == 465:
            with smtplib.SMTP_SSL(C.SMTP_HOST, C.SMTP_PORT, timeout=C.SMTP_TIMEOUT) as s:
                s.login(C.SMTP_USER, C.SMTP_PASS)
                s.send_message(msg)
        else:
            with smtplib.SMTP(C.SMTP_HOST, C.SMTP_PORT, timeout=C.SMTP_TIMEOUT) as s:
                s.ehlo()
                s.starttls()
                s.ehlo()
                s.login(C.SMTP_USER, C.SMTP_PASS)
                s.send_message(msg)
    except smtplib.SMTPAuthenticationError as e:
        return False, f"SMTP login failed ({e.smtp_code}): {e.smtp_error[:150] if isinstance(e.smtp_error, str) else 'check SMTP_USER and SMTP_PASS (use an App Password for Gmail)'}"
    except smtplib.SMTPException as e:
        return False, f"SMTP error: {type(e).__name__}: {str(e)[:200]}"
    except OSError as e:
        return False, f"SMTP connection error: {str(e)[:200]}"
    return True, "Sent via SMTP."


def _send_resend(to, subject, body):
    try:
        r = httpx.post("https://api.resend.com/emails", timeout=20,
                       headers={"Authorization": f"Bearer {C.RESEND_API_KEY}"},
                       json={"from": C.RESEND_FROM, "to": [to], "subject": subject, "text": body})
    except httpx.HTTPError as e:
        return False, f"Network error: {e}"
    if r.status_code >= 300:
        return False, f"Resend refused it ({r.status_code}): {r.text[:200]}"
    return True, "Sent via Resend."


def send(to, subject, body):
    """Returns (sent: bool, detail: str). Only called after the CEO approves that exact email.
    Uses SMTP when configured, otherwise Resend."""
    if smtp_configured():
        return _send_smtp(to, subject, body)
    if C.RESEND_API_KEY:
        return _send_resend(to, subject, body)
    return False, "SMTP and RESEND_API_KEY are not set, so nothing was sent."
