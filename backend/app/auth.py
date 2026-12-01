import hashlib
import hmac
from fastapi import Depends, HTTPException, Request, status

from app.config import Settings, get_settings

AUTH_COOKIE_NAME = "aqe_auth"


def make_auth_token(settings: Settings) -> str:
    """Create a deterministic HMAC-SHA256 cookie token bound to the configured password."""
    msg = f"aqe-session:{settings.access_password}".encode("utf-8")
    key = settings.effective_cookie_secret.encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def is_authenticated(request: Request, settings: Settings) -> bool:
    if not settings.access_password:
        return True
    cookie_val = request.cookies.get(AUTH_COOKIE_NAME, "")
    if not cookie_val:
        return False
    expected = make_auth_token(settings)
    return hmac.compare_digest(cookie_val, expected)


def require_auth(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    if not is_authenticated(request, settings):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未授权，请先输入访问密码",
        )
