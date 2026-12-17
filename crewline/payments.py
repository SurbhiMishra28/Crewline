"""One payment per project through Razorpay: a single-use UPI QR code (plus its short link).
Creates the QR code and verifies Razorpay webhook signatures. No card data touches this app."""
import hashlib
import hmac

import httpx

from . import config as C

API = "https://api.razorpay.com/v1"


def configured():
    return bool(C.RAZORPAY_KEY_ID and C.RAZORPAY_KEY_SECRET)


def _post(path, payload, what):
    try:
        r = httpx.post(f"{API}{path}", json=payload,
                       auth=(C.RAZORPAY_KEY_ID, C.RAZORPAY_KEY_SECRET), timeout=20)
    except httpx.HTTPError as e:
        raise ValueError(f"Could not reach Razorpay: {type(e).__name__}")
    if r.status_code >= 300:
        try:
            detail = (r.json().get("error") or {}).get("description") or r.text
        except Exception:
            detail = r.text
        raise ValueError(f"Razorpay refused it ({r.status_code}): {str(detail)[:200]}")
    try:
        data = r.json()
    except ValueError:
        raise ValueError("Razorpay returned an invalid reply.")
    if not isinstance(data, dict) or not data.get(what):
        raise ValueError(f"Razorpay did not return a {what.replace('_', ' ')}.")
    return data


def create_qr(project_id, tenant_id, amount_inr, description):
    """Create a single-use UPI QR code for the project amount. Returns Razorpay's JSON."""
    if not configured():
        raise ValueError("Razorpay keys are not set. Add RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET to .env.")
    payload = {
        "type": "upi_qr",
        "name": (description or "Project payment")[:255],
        "usage": "single_use",
        "fixed_amount": True,
        "payment_amount": int(round(float(amount_inr) * 100)),  # paise
        "description": (description or "Project payment")[:255],
        "notes": {"project_id": str(project_id), "tenant_id": str(tenant_id)},
    }
    return _post("/payments/qr_codes", payload, "short_url")


def create_link(project_id, tenant_id, amount_inr, description):
    """Create a payment link and return the Razorpay JSON. Raises ValueError with a short reason on failure."""
    if not configured():
        raise ValueError("Razorpay keys are not set. Add RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET to .env.")
    payload = {
        "amount": int(round(float(amount_inr) * 100)),  # Razorpay takes paise
        "currency": "INR",
        "accept_partial": False,
        "description": (description or "Project payment")[:255],
        "reminder_enable": True,
        "notes": {"project_id": str(project_id), "tenant_id": str(tenant_id)},
    }
    return _post("/payment_links", payload, "short_url")


def verify_webhook(body: bytes, signature: str):
    """Check the X-Razorpay-Signature header against the raw request body."""
    if not C.RAZORPAY_WEBHOOK_SECRET:
        return False
    expected = hmac.new(C.RAZORPAY_WEBHOOK_SECRET.encode(), body or b"", hashlib.sha256).hexdigest()
    return hmac.compare_digest((signature or "").encode(), expected.encode())
