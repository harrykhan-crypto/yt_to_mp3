"""Shared access-code login with a signed cookie."""
import hmac

from fastapi import HTTPException, Request
from itsdangerous import BadSignature, TimestampSigner

COOKIE = "tg_auth"
MAX_AGE = 30 * 24 * 3600


def _signer(settings) -> TimestampSigner:
    return TimestampSigner(settings.secret_key, salt="tunegrab-auth")


def check_code(code: str, settings) -> bool:
    return bool(settings.access_code) and hmac.compare_digest(
        (code or "").encode(), settings.access_code.encode())


def make_token(settings) -> str:
    return _signer(settings).sign(b"ok").decode()


def is_authed(request: Request) -> bool:
    token = request.cookies.get(COOKIE)
    if not token:
        return False
    try:
        _signer(request.app.state.settings).unsign(token, max_age=MAX_AGE)
        return True
    except BadSignature:
        return False


def require_auth(request: Request) -> None:
    if not is_authed(request):
        raise HTTPException(status_code=401, detail="Please enter the access code.")
