"""Thin REST helper shared by the Microsoft Graph and Power BI connectors."""
from __future__ import annotations

from typing import Any, Union

import httpx

from ..azauth import GRAPH_SCOPE, get_token

GRAPH_BASE = "https://graph.microsoft.com/v1.0"

JsonOrBytes = Union[dict, bytes]


class ConnectorError(RuntimeError):
    """Raised when a remote API call fails; the message is user-facing."""

    def __init__(self, status: int | None, detail: str):
        self.status = status
        self.detail = detail
        super().__init__(detail)


def _error_message(status: int, body: Any, hints: dict[int, str]) -> str:
    code, msg = "", ""
    if isinstance(body, dict):
        err = body.get("error", body)
        if isinstance(err, dict):
            code = str(err.get("code", ""))
            msg = str(err.get("message", ""))
        else:
            msg = str(err)
    else:
        msg = str(body)[:300]
    base = (
        f"API error {status} ({code}): {msg}"
        if code
        else f"API error {status}: {msg}"
    )
    hint = hints.get(status)
    return f"{base} {hint}" if hint else base


GRAPH_HINTS = {
    401: "Verify the configured tenant and admin consent for the app's Microsoft Graph permissions.",
    403: "Check admin consent for Sites.Read.All (application) and access to the requested resource.",
    404: "Not found — check the site / drive / item identifier.",
}


class GraphClient:
    """Synchronous REST client with app-only (client credentials) auth."""

    def __init__(self, timeout: float = 90.0):
        # Generous read timeout, but a tight connect timeout so a flaky network
        # surfaces as a fast error instead of a long hang.
        self._client = httpx.Client(
            timeout=httpx.Timeout(timeout, connect=10.0),
            follow_redirects=True,
        )

    def request(
        self,
        method: str,
        url: str,
        *,
        scope: str = GRAPH_SCOPE,
        hints: dict[int, str] | None = None,
        raw: bool = False,
        **kwargs: Any,
    ) -> JsonOrBytes:
        headers = dict(kwargs.pop("headers", None) or {})
        headers["Authorization"] = f"Bearer {get_token(scope)}"
        resp = self._client.request(method, url, headers=headers, **kwargs)
        if resp.status_code >= 400:
            try:
                body = resp.json()
            except Exception:  # noqa: BLE001
                body = resp.text
            raise ConnectorError(
                resp.status_code, _error_message(resp.status_code, body, hints or GRAPH_HINTS)
            )
        if raw:
            return resp.content
        if resp.status_code == 204 or not resp.content:
            return {}
        ctype = resp.headers.get("content-type", "")
        if "json" in ctype:
            return resp.json()
        return resp.content

    def get(self, url: str, **kwargs: Any) -> JsonOrBytes:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> JsonOrBytes:
        return self.request("POST", url, **kwargs)


_client: GraphClient | None = None


def shared_client() -> GraphClient:
    global _client
    if _client is None:
        _client = GraphClient()
    return _client
