"""Single sign-on: OIDC authorization-code flow against Microsoft Entra ID.

The browser is redirected to Azure AD, signs in with the work account
(true SSO - existing M365 sessions are reused), and returns to
/auth/callback with an authorization code. The backend exchanges it
(with PKCE + client secret), verifies the ID token signature via
Microsoft's JWKS and issues a signed HttpOnly session cookie that
protects the /api endpoints and the chat WebSocket.

Configuration (backend/.env):
    AZURE_TENANT_ID / AZURE_CLIENT_ID / AZURE_CLIENT_SECRET  (already used
        for the Graph/Power BI connectors)
    AUTH_REQUIRED=true   -> enforce sign-in for /api and /ws
    SESSION_MAX_HOURS=12 -> session cookie lifetime
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from urllib.parse import urlencode, urlparse

import httpx
import jwt
from fastapi import APIRouter, HTTPException, Request, WebSocket
from fastapi.responses import RedirectResponse
from jwt import PyJWKClient

from .config import settings

log = logging.getLogger("chatui.sso")

router = APIRouter(prefix="/auth")

COOKIE_SESSION = "chatui_session"
COOKIE_OAUTH = "chatui_oauth"
STATE_MAX_AGE = 600
_scope = "openid profile email User.Read"

_error_redirects = {
    "invalid_state": "The sign-in attempt expired or could not be verified. Please try again.",
    "token_exchange": "Microsoft did not accept the sign-in. Check the backend log and the app registration.",
}


# ------------------------------------------------------------- signing ----
_secret_cache: bytes | None = None


def _session_secret() -> bytes:
    """Persisted HMAC secret for cookie signing (auto-generated on first use)."""
    global _secret_cache
    if _secret_cache is None:
        path = settings.data_dir / "session_secret.key"
        if path.exists():
            _secret_cache = path.read_bytes().strip()
        else:
            _secret_cache = secrets.token_hex(32).encode()
            path.write_bytes(_secret_cache)
            try:
                path.chmod(0o600)
            except OSError:
                pass
    return _secret_cache


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _sign(value: str) -> str:
    sig = hmac.new(_session_secret(), value.encode(), hashlib.sha256).digest()
    return f"{value}.{_b64url(sig)}"


def _unsign(signed: str) -> str | None:
    value, _, sig = signed.partition(".")
    if not value or not sig:
        return None
    expected = _b64url(hmac.new(_session_secret(), value.encode(), hashlib.sha256).digest())
    return value if hmac.compare_digest(sig, expected) else None


# ------------------------------------------------------------- session ----
def make_session_cookie(user: dict) -> str:
    payload = {
        "sub": user["sub"],
        "name": user.get("name", ""),
        "email": user.get("email", ""),
        "exp": int(time.time()) + settings.session_max_hours * 3600,
    }
    return _sign(_b64url(json.dumps(payload).encode()))


def read_session(request: Request | WebSocket) -> dict | None:
    signed = request.cookies.get(COOKIE_SESSION)
    if not signed:
        return None
    value = _unsign(signed)
    if not value:
        return None
    try:
        payload = json.loads(_b64url_decode(value))
        if int(payload.get("exp", 0)) < time.time():
            return None
        return payload
    except (ValueError, TypeError):
        return None


# ------------------------------------------------------------ endpoints ---
_jwks: PyJWKClient | None = None


def _jwk_client() -> PyJWKClient:
    global _jwks
    if _jwks is None:
        _jwks = PyJWKClient(f"{settings.authority}/discovery/v2.0/keys", cache_keys=True)
    return _jwks


def decode_id_token(id_token: str) -> dict:
    key = _jwk_client().get_signing_key_from_jwt(id_token)
    return jwt.decode(
        id_token,
        key.key,
        algorithms=["RS256"],
        audience=settings.azure_client_id,
        issuer=settings.issuer,
    )


def sso_configured() -> bool:
    return bool(settings.azure_tenant_id and settings.azure_client_id and settings.azure_client_secret)


def _redirect_uri(request: Request) -> str:
    return f"{str(request.base_url).rstrip('/')}/auth/callback"


def _safe_next(url: str) -> bool:
    # only local hosts (any port) are allowed post-login targets
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and (parsed.hostname or "").lower() in ("localhost", "127.0.0.1")


def _oauth_cookie(state: str, verifier: str, next_url: str) -> str:
    payload = json.dumps(
        {"state": state, "verifier": verifier, "next": next_url, "exp": int(time.time()) + STATE_MAX_AGE}
    )
    return _sign(_b64url(payload.encode()))


@router.get("/login")
def login(request: Request, next: str = "/"):
    if not sso_configured():
        raise HTTPException(
            503,
            "SSO is not configured - set AZURE_TENANT_ID, AZURE_CLIENT_ID and "
            "AZURE_CLIENT_SECRET in backend/.env.",
        )
    if not _safe_next(next):
        next = "/"
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    params = {
        "client_id": settings.azure_client_id,
        "response_type": "code",
        "redirect_uri": _redirect_uri(request),
        "response_mode": "query",
        "scope": _scope,
        "state": state,
        "code_challenge": _b64url(hashlib.sha256(verifier.encode()).digest()),
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    resp = RedirectResponse(f"{settings.authority}/oauth2/v2.0/authorize?{urlencode(params)}", status_code=302)
    resp.set_cookie(COOKIE_OAUTH, _oauth_cookie(state, verifier, next), max_age=STATE_MAX_AGE,
                    httponly=True, secure=request.url.scheme == "https", samesite="lax")
    return resp


@router.get("/callback")
def callback(request: Request, code: str = "", state: str = "", error: str = ""):
    if error:
        return RedirectResponse(f"/?auth_error={error}", status_code=302)
    value = _unsign(request.cookies.get(COOKIE_OAUTH, "")) if request.cookies.get(COOKIE_OAUTH) else None
    try:
        oauth = json.loads(_b64url_decode(value)) if value else {}
    except ValueError:
        oauth = {}
    if not code or oauth.get("state") != state or int(oauth.get("exp", 0)) < time.time():
        return RedirectResponse("/?auth_error=invalid_state", status_code=302)
    try:
        token_resp = httpx.post(
            f"{settings.authority}/oauth2/v2.0/token",
            data={
                "grant_type": "authorization_code",
                "client_id": settings.azure_client_id,
                "client_secret": settings.azure_client_secret,
                "code": code,
                "redirect_uri": _redirect_uri(request),
                "code_verifier": oauth["verifier"],
            },
            timeout=30,
        )
        token_resp.raise_for_status()
        claims = decode_id_token(token_resp.json()["id_token"])
    except Exception as exc:  # noqa: BLE001
        log.warning("SSO token exchange failed: %s", exc)
        return RedirectResponse("/?auth_error=token_exchange", status_code=302)

    user = {
        "sub": claims.get("oid") or claims.get("sub", ""),
        "name": claims.get("name") or claims.get("preferred_username", ""),
        "email": claims.get("email") or claims.get("preferred_username", ""),
    }
    next_url = oauth.get("next") or "/"
    if not _safe_next(next_url):
        next_url = "/"
    resp = RedirectResponse(next_url, status_code=302)
    resp.set_cookie(
        COOKIE_SESSION,
        make_session_cookie(user),
        max_age=settings.session_max_hours * 3600,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
    )
    resp.delete_cookie(COOKIE_OAUTH)
    log.info("SSO sign-in: %s <%s>", user["name"], user["email"])
    return resp


@router.get("/me")
def me(request: Request):
    user = read_session(request)
    if not user:
        return {"authenticated": False, "required": settings.auth_required, "sso_configured": sso_configured()}
    return {"authenticated": True, "name": user.get("name"), "email": user.get("email")}


@router.get("/logout")
def logout():
    resp = RedirectResponse("/", status_code=302)
    resp.delete_cookie(COOKIE_SESSION)
    return resp


@router.get("/errors")
def auth_errors():
    return _error_redirects


# ------------------------------------------------------------- guards -----
def require_user(request: Request) -> dict | None:
    """FastAPI dependency - enforces the session when AUTH_REQUIRED is on."""
    if not settings.auth_required:
        return None
    user = read_session(request)
    if not user:
        raise HTTPException(status_code=401, detail="Sign in required")
    return user


def ws_authorized(websocket: WebSocket) -> bool:
    return not settings.auth_required or read_session(websocket) is not None
