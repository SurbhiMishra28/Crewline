import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _s(k, d=""):
    return (os.getenv(k) or d).strip()


def _i(k, d):
    try:
        return int(float(_s(k, str(d))))
    except ValueError:
        return d


def _f(k, d):
    try:
        return float(_s(k, str(d)))
    except ValueError:
        return d


DATA_DIR = Path(_s("DATA_DIR")) if _s("DATA_DIR") else BASE_DIR / "data"
DB_PATH = DATA_DIR / "crewline.db"
STATIC_DIR = BASE_DIR / "static"

# Postgres when set (postgres:// or postgresql://); otherwise local SQLite.
DATABASE_URL = _s("DATABASE_URL")
RUN_WORKER = _s("RUN_WORKER", "true").lower() in ("1", "true", "yes")
SIGNUP_ENABLED = _s("SIGNUP_ENABLED", "true").lower() in ("1", "true", "yes")
SALES_EMAIL = _s("SALES_EMAIL", "sales@crewline.app")
SALES_PHONE = _s("SALES_PHONE")

# S3-compatible object storage for saved client files. Empty = local data folder.
S3_BUCKET = _s("S3_BUCKET")
S3_ENDPOINT = _s("S3_ENDPOINT")
S3_REGION = _s("S3_REGION", "auto")
S3_ACCESS_KEY = _s("S3_ACCESS_KEY")
S3_SECRET_KEY = _s("S3_SECRET_KEY")

CEO_EMAIL = _s("CEO_EMAIL").lower()
CEO_PASSWORD = os.getenv("CEO_PASSWORD", "")
CEO_PASSWORD_HASH = _s("CEO_PASSWORD_HASH")
JWT_SECRET = _s("JWT_SECRET") or secrets.token_urlsafe(48)
JWT_SECRET_IS_RANDOM = not _s("JWT_SECRET")
TOKEN_TTL_HOURS = _f("TOKEN_TTL_HOURS", 12)

LLM_API_KEY = _s("LLM_API_KEY")
LLM_BASE_URL = _s("LLM_BASE_URL", "https://api.groq.com/openai/v1")
LLM_MODEL = _s("LLM_MODEL", "llama-3.3-70b-versatile")
LLM_FALLBACK_API_KEY = _s("LLM_FALLBACK_API_KEY")
LLM_FALLBACK_BASE_URL = _s("LLM_FALLBACK_BASE_URL", "https://openrouter.ai/api/v1")
LLM_FALLBACK_MODEL = _s("LLM_FALLBACK_MODEL")
LLM_TEMPERATURE = _f("LLM_TEMPERATURE", 0.4)
LLM_TIMEOUT = _f("LLM_TIMEOUT", 120)
LLM_MIN_INTERVAL = _f("LLM_MIN_INTERVAL", 2.5)
MAX_OUTPUT_TOKENS = _i("MAX_OUTPUT_TOKENS", 8000)
MAX_OUTPUT_TOKENS_CODE = _i("MAX_OUTPUT_TOKENS_CODE", 8000)

DEFAULT_TOKEN_CAP = _i("DEFAULT_TOKEN_CAP", 150000)
DEFAULT_COST_CAP = _f("DEFAULT_COST_CAP_USD", 1.0)
COST_PER_1K = _f("COST_PER_1K_TOKENS_USD", 0.0)

AUTOFIX_ATTEMPTS = _i("AUTOFIX_ATTEMPTS", 2)
AUTOPILOT_DAILY_LIMIT = _i("AUTOPILOT_DAILY_LIMIT", 6)
AUTOPILOT_INTERVAL = _i("AUTOPILOT_INTERVAL_SECONDS", 300)

# One-time payment per delivered project (Razorpay Payment Links, INR)
PROJECT_PRICE_INR = _f("PROJECT_PRICE_INR", 5000)
# UPI ID for the Paytm/UPI QR code (for example: 9876543210@paytm). Empty = no local UPI QR.
UPI_ID = _s("UPI_ID")
UPI_NAME = _s("UPI_NAME", "Crewline")
RAZORPAY_KEY_ID = _s("RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET = _s("RAZORPAY_KEY_SECRET")
RAZORPAY_WEBHOOK_SECRET = _s("RAZORPAY_WEBHOOK_SECRET")

RESEND_API_KEY = _s("RESEND_API_KEY")
RESEND_FROM = _s("RESEND_FROM", "Crewline <onboarding@resend.dev>")

SMTP_HOST = _s("SMTP_HOST")
SMTP_PORT = _i("SMTP_PORT", 587)
SMTP_USER = _s("SMTP_USER")
SMTP_PASS = _s("SMTP_PASS")
SMTP_FROM = _s("SMTP_FROM") or SMTP_USER
SMTP_TIMEOUT = _i("SMTP_TIMEOUT", 20)

IMAP_HOST = _s("IMAP_HOST", "imap.gmail.com")
IMAP_PORT = _i("IMAP_PORT", 993)
IMAP_USER = _s("IMAP_USER") or SMTP_USER
IMAP_PASS = _s("IMAP_PASS") or SMTP_PASS
FOLLOWUP_DAYS = _i("FOLLOWUP_DAYS", 3)
CHROME_PATH = _s("CHROME_PATH")
LEADS_USER_AGENT = _s("LEADS_USER_AGENT", f"Crewline/1.0 (contact: {CEO_EMAIL or SMTP_FROM or 'crewline@example.com'})")

IDLE_MINUTES = _i("IDLE_TIMEOUT_MINUTES", 30)
CEO_TOTP_SECRET = _s("CEO_TOTP_SECRET").replace(" ", "").upper()
COOKIE_SECURE = _s("COOKIE_SECURE", "auto").lower()      # auto | true | false
TRUST_PROXY = _s("TRUST_PROXY", "false").lower() in ("1", "true", "yes")
MAX_ACTIVE_PROJECTS = _i("MAX_ACTIVE_PROJECTS", 5)
EMAIL_DAILY_LIMIT = _i("EMAIL_DAILY_LIMIT", 20)
RATE_LIMIT_PER_MIN = _i("RATE_LIMIT_PER_MIN", 300)
