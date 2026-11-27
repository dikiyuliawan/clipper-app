from __future__ import annotations

import hashlib
import hmac
from fastapi import HTTPException, Request, status

from app.config import settings


AUTH_COOKIE_NAME = "clipper_session"


def is_auth_enabled() -> bool:
    return bool(settings.app_access_key.strip())


def make_session_token() -> str:
    msg = f"clipper-personal:{settings.app_access_key.strip()}".encode("utf-8")
    key = settings.signing_secret.encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def verify_access_key(candidate: str) -> bool:
    if not is_auth_enabled():
        return True
    return hmac.compare_digest(candidate.strip(), settings.app_access_key.strip())


def is_request_authenticated(request: Request) -> bool:
    if not is_auth_enabled():
        return True

    expected = make_session_token()
    cookie_token = request.cookies.get(AUTH_COOKIE_NAME)
    if cookie_token and hmac.compare_digest(cookie_token, expected):
        return True

    header_key = request.headers.get("X-Access-Key", "")
    if header_key and verify_access_key(header_key):
        return True

    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if hmac.compare_digest(token, expected) or verify_access_key(token):
            return True

    query_token = request.query_params.get("token", "")
    if query_token and (hmac.compare_digest(query_token, expected) or verify_access_key(query_token)):
        return True

    return False


async def require_auth(request: Request) -> None:
    if not is_request_authenticated(request):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide your personal access key.",
        )
