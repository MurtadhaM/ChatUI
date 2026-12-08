"""Azure authentication (client credentials) for Microsoft Graph and Power BI.

Hardened for resilience:
- Tokens are cached in memory and refreshed proactively by a keeper thread,
  so request handlers almost never block on token acquisition.
- Instance discovery is skipped (well-known Azure cloud authority), removing
  one network round trip per token.
"""
from __future__ import annotations

import logging
import threading
import time

from azure.core.credentials import AccessToken
from azure.identity import ClientSecretCredential

from .config import settings

log = logging.getLogger("chatui.auth")

GRAPH_SCOPE = "https://graph.microsoft.com/.default"
POWERBI_SCOPE = "https://analysis.windows.net/powerbi/api/.default"

_refresh_lock = threading.Lock()
_token_cache: dict[str, AccessToken] = {}
_credential: ClientSecretCredential | None = None
_keeper_started = False
_GRACE_SECONDS = 180
_REFRESH_INTERVAL = 900  # refresh every 15 minutes (well inside token lifetime)


class AzureAuthError(RuntimeError):
    pass


# Azure AD error-code -> actionable hint for the user
_AADSTS_HINTS = {
    "AADSTS7000215": "Invalid client secret - it was rotated or revoked. Update "
    "AZURE_CLIENT_SECRET in backend/.env with a fresh secret from the Azure portal.",
    "AADSTS7000222": "The configured client secret has expired. Create a new secret in the "
    "Azure portal and update AZURE_CLIENT_SECRET in backend/.env.",
    "AADSTS700016": "Application (client) id not found in the tenant - check AZURE_CLIENT_ID "
    "in backend/.env.",
    "AADSTS900023": "Tenant not found - check AZURE_TENANT_ID in backend/.env.",
    "AADSTS7000112": "The application is disabled in the tenant - re-enable it in the Azure "
    "portal (App registrations).",
}


def _friendly_auth_error(exc: Exception) -> AzureAuthError:
    msg = str(exc)
    for code, hint in _AADSTS_HINTS.items():
        if code in msg:
            return AzureAuthError(hint)
    return AzureAuthError(f"Failed to acquire Azure AD token: {msg}")


def is_configured() -> bool:
    return bool(
        settings.azure_tenant_id
        and settings.azure_client_id
        and settings.azure_client_secret
    )


def _get_credential() -> ClientSecretCredential:
    global _credential
    if not is_configured():
        raise AzureAuthError(
            "Azure service principal is not configured. Set AZURE_TENANT_ID, "
            "AZURE_CLIENT_ID and AZURE_CLIENT_SECRET in backend/.env."
        )
    with _refresh_lock:
        if _credential is None:
            _credential = ClientSecretCredential(
                tenant_id=settings.azure_tenant_id,
                client_id=settings.azure_client_id,
                client_secret=settings.azure_client_secret,
                disable_instance_discovery=True,
            )
    return _credential


def _acquire_with_timeout(scope: str, seconds: float = 45.0) -> AccessToken:
    """Acquire a token with a hard deadline.

    On timeout the acquisition thread keeps running in the background and
    caches the token when it eventually completes, so a slow network
    degrades to a fast, clear error instead of a hung request.
    """
    result: dict = {}

    def run() -> None:
        try:
            result["tok"] = _get_credential().get_token(scope)
        except Exception as exc:  # noqa: BLE001
            result["err"] = exc

    worker = threading.Thread(target=run, daemon=True, name=f"token-acq-{scope[:20]}")
    worker.start()
    worker.join(seconds)
    if "tok" in result:
        with _refresh_lock:
            _token_cache[scope] = result["tok"]
        return result["tok"]
    if "err" in result:
        raise _friendly_auth_error(result["err"])
    raise AzureAuthError(
        f"Token acquisition timed out after {seconds:.0f}s - login.microsoftonline.com is "
        "unreachable or very slow from this machine."
    )


def _acquire(scope: str) -> AccessToken:
    try:
        return _acquire_with_timeout(scope)
    except AzureAuthError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise AzureAuthError(
            f"Failed to acquire Azure AD token for {scope}: {exc}"
        ) from exc


def get_token(scope: str) -> str:
    """Return a valid access token, using the cache when possible."""
    with _refresh_lock:
        tok = _token_cache.get(scope)
    if tok and tok.expires_on - time.time() > _GRACE_SECONDS:
        return tok.token
    return _acquire(scope).token


def start_token_keeper() -> None:
    """Pre-acquire tokens at startup and refresh them periodically in background."""
    global _keeper_started

    def loop() -> None:
        while True:
            if is_configured():
                for scope in (GRAPH_SCOPE, POWERBI_SCOPE):
                    try:
                        _acquire(scope)
                        log.info("token ready for %s", scope.split("/")[2])
                    except Exception as exc:  # noqa: BLE001
                        log.warning("token refresh for %s failed: %s", scope, exc)
                time.sleep(_REFRESH_INTERVAL)
            else:
                time.sleep(60)

    with _refresh_lock:
        if _keeper_started:
            return
        _keeper_started = True
    threading.Thread(target=loop, daemon=True, name="azure-token-keeper").start()


def reset() -> None:
    """Drop cached credential and tokens (e.g. after settings change)."""
    global _credential
    with _refresh_lock:
        _credential = None
        _token_cache.clear()
