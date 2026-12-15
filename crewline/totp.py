"""RFC 6238 time-based one-time passwords with the standard library. Optional second factor for the CEO login.
Generate a secret:  python -m crewline.totp"""
import base64
import hashlib
import hmac
import secrets
import struct
import time


def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def code_at(secret, counter, digits=6):
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    h = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    o = h[-1] & 15
    return str((struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % 10 ** digits).zfill(digits)


def verify(secret, code, last_counter=0, now=None):
    """Returns the matched counter (so a code can't be replayed) or None."""
    code = (code or "").strip().replace(" ", "")
    if not (code.isdigit() and len(code) == 6):
        return None
    base = int((now or time.time()) // 30)
    for c in (base - 1, base, base + 1):
        if c > last_counter and hmac.compare_digest(code_at(secret, c), code):
            return c
    return None


if __name__ == "__main__":
    s = new_secret()
    print("Add to .env:  CEO_TOTP_SECRET=" + s)
    print("Authenticator URI (make a QR code of it, or type the secret in manually):")
    print(f"otpauth://totp/Crewline:CEO?secret={s}&issuer=Crewline")
