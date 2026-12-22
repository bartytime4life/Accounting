"""Authenticator app codes (RFC 6238) and one-time recovery codes."""
import base64
import hashlib
import hmac
import re
import secrets
import struct
from urllib.parse import quote

STEP = 30


def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret, step):
    mac = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    at = mac[-1] & 15
    return f"{(struct.unpack('>I', mac[at:at + 4])[0] & 0x7fffffff) % 1_000_000:06}"


def matching_step(secret, code, now, used):
    """The time step this code belongs to, or None. Each step works once, so a seen code can't be reused."""
    current = int(now) // STEP
    for step in (current - 1, current, current + 1):
        if step > used and hmac.compare_digest(code_at(secret, step), code):
            return step
    return None


def clean(code):
    """Codes as people type them, with spaces or dashes."""
    return re.sub(r"[\s-]", "", code).upper()[:40] if isinstance(code, str) and code.isascii() else ""


def recovery_codes():
    raw = [base64.b32encode(secrets.token_bytes(10)).decode() for _ in range(10)]
    return ["-".join(r[i:i + 4] for i in range(0, 16, 4)) for r in raw]


def setup_link(secret, email):
    return f"otpauth://totp/Ledger:{quote(email)}?secret={secret}&issuer=Ledger"


def squares(text):
    """A QR code as rows of 0 and 1. ReportLab, already used for PDFs, does the encoding."""
    from reportlab.graphics.barcode.qr import QrCodeWidget
    code = QrCodeWidget(text, barLevel="M").qr
    code.make()
    size = code.getModuleCount()
    return ["".join("1" if code.isDark(r, c) else "0" for c in range(size)) for r in range(size)]
