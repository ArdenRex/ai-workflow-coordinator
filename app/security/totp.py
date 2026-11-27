"""C16: time-based one-time passwords (RFC 6238, HMAC-SHA1, 6 digits, 30-second steps) as authenticator apps expect. Standard library only.

verify() accepts the current step and one step either side (clock drift) and never a step at or below `last_step`, so a code cannot be used twice."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from typing import Optional
from urllib.parse import quote

STEP_SECONDS = 30
DIGITS = 6
BACKUP_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"            # no 0/O/1/I: easy to read off paper
BACKUP_COUNT = 10


def new_secret() -> str:
    """160 random bits as base32 (no padding): what authenticator apps take for manual entry."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _key(secret: str) -> bytes:
    s = secret.strip().replace(" ", "").upper()
    return base64.b32decode(s + "=" * (-len(s) % 8))


def code_at(secret: str, step: int) -> str:
    h = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    o = h[-1] & 0x0F
    return f"{(struct.unpack('>I', h[o:o + 4])[0] & 0x7FFFFFFF) % 10 ** DIGITS:0{DIGITS}d}"


def step_for(now: Optional[float] = None) -> int:
    return int((time.time() if now is None else now) // STEP_SECONDS)


def verify(secret: str, code: str, now: Optional[float] = None, last_step: Optional[int] = None) -> Optional[int]:
    """The matching step number, or None. Checks all three candidate steps so timing does not reveal which one matched."""
    code = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(code) != DIGITS:
        return None
    current, hit = step_for(now), None
    for step in (current - 1, current, current + 1):
        if hmac.compare_digest(code_at(secret, step), code) and (last_step is None or step > last_step) and hit is None:
            hit = step
    return hit


def otpauth_uri(issuer: str, account: str, secret: str) -> str:
    return (f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}&issuer={quote(issuer)}"
            f"&algorithm=SHA1&digits={DIGITS}&period={STEP_SECONDS}")


def new_backup_codes() -> list:
    """Ten codes shown once as ABCDE-FGHJK (50 random bits each)."""
    return ["".join(secrets.choice(BACKUP_ALPHABET) for _ in range(10)) for _ in range(BACKUP_COUNT)]


def normalize_backup(code: str) -> str:
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())


def format_backup(code: str) -> str:
    return f"{code[:5]}-{code[5:]}"


def looks_like_totp(code: str) -> bool:
    digits = "".join(ch for ch in (code or "") if ch.isdigit())
    return len(digits) == DIGITS and all(ch.isdigit() or ch in " -" for ch in code)
