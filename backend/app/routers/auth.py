from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.auth import (
    AUTH_COOKIE_NAME,
    is_auth_enabled,
    is_request_authenticated,
    make_session_token,
    verify_access_key,
)
from app.models import AuthStatusOut, LoginRequest


router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/status", response_model=AuthStatusOut)
async def auth_status(request: Request) -> AuthStatusOut:
    return AuthStatusOut(
        auth_required=is_auth_enabled(),
        authenticated=is_request_authenticated(request),
    )


@router.post("/login")
async def login(payload: LoginRequest, response: Response) -> dict[str, object]:
    if not verify_access_key(payload.access_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access key",
        )
    token = make_session_token()
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 30,
    )
    return {"authenticated": True, "token": token}


@router.post("/logout")
async def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(AUTH_COOKIE_NAME)
    return {"authenticated": False}
